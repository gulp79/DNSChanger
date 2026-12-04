"""Unit tests for DNSVerifier, PowerShellAdapter, and DoHManager (no admin required)."""

import json
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

import pytest

from core.dns_verifier import DNSVerifier, VerificationStatus
from ps.doh_manager import DoHManager, DoHServer
from ps.ps_adapter import PowerShellAdapter


class TestPowerShellAdapter:
    """Tests for PowerShellAdapter validation, batching, and JSON parsing."""

    def test_validate_interface_index_rejects_injection(self):
        adapter = PowerShellAdapter()
        assert adapter._validate_interface_index("12") == 12
        with pytest.raises(ValueError):
            adapter._validate_interface_index("12; Remove-Item C:\\")
        with pytest.raises(ValueError):
            adapter._validate_interface_index("-1")

    def test_validate_domain_rejects_injection(self):
        assert PowerShellAdapter._validate_domain("example.com") == "example.com"
        with pytest.raises(ValueError):
            PowerShellAdapter._validate_domain("example.com; whoami")
        with pytest.raises(ValueError):
            PowerShellAdapter._validate_domain("")

    def test_get_all_dns_servers_parses_single_and_list(self):
        adapter = PowerShellAdapter()
        payload = json.dumps([
            {"InterfaceIndex": 5, "ServerAddresses": ["1.1.1.1", "1.0.0.1"]},
            {"InterfaceIndex": 8, "ServerAddresses": []},
        ])
        with patch.object(adapter, "execute", return_value=(True, payload)):
            result = adapter.get_all_dns_servers()

        assert result == {"5": ["1.1.1.1", "1.0.0.1"], "8": []}

    def test_resolve_dns_batch_parses_mixed_results(self):
        adapter = PowerShellAdapter()
        payload = json.dumps([
            {"Domain": "example.com", "Success": True, "Error": ""},
            {"Domain": "bad.invalid", "Success": False, "Error": "DNS name does not exist"},
        ])
        with patch.object(adapter, "execute", return_value=(True, payload)) as mock_exec:
            result = adapter.resolve_dns_batch(["example.com", "bad.invalid"], timeout=5)

        mock_exec.assert_called_once()
        assert result["example.com"] == (True, "")
        assert result["bad.invalid"][0] is False
        assert "not found" in result["bad.invalid"][1].lower() or "does not exist" in result["bad.invalid"][1].lower()


class TestDoHManager:
    """Tests for DoHManager registry checks, batch state, and configuration."""

    def _make_manager(self):
        ps_adapter = MagicMock()
        with patch("ps.doh_manager.platform.version", return_value="10.0.22631"):
            manager = DoHManager(ps_adapter)
        return manager, ps_adapter

    def test_check_policy_uses_winreg_when_blocked(self):
        manager, ps_adapter = self._make_manager()
        fake_key = MagicMock()
        fake_key.__enter__ = MagicMock(return_value=fake_key)
        fake_key.__exit__ = MagicMock(return_value=False)

        with patch("ps.doh_manager.winreg") as mock_winreg:
            mock_winreg.HKEY_LOCAL_MACHINE = 1
            mock_winreg.OpenKey.return_value = fake_key
            mock_winreg.QueryValueEx.return_value = (0, 4)

            blocked, msg = manager._check_policy()

        assert blocked is True
        assert "Group Policy" in msg
        ps_adapter.execute.assert_not_called()

    def test_get_encryption_info_uses_winreg(self):
        manager, ps_adapter = self._make_manager()
        fake_key = MagicMock()
        fake_key.__enter__ = MagicMock(return_value=fake_key)
        fake_key.__exit__ = MagicMock(return_value=False)

        with patch("ps.doh_manager.winreg") as mock_winreg:
            mock_winreg.HKEY_LOCAL_MACHINE = 1
            mock_winreg.OpenKey.return_value = fake_key
            mock_winreg.QueryValueEx.return_value = (1, 4)

            enabled, mode = manager._get_encryption_info("12")

        assert enabled is True
        assert mode == "Encrypted only (DoH)"
        ps_adapter.execute.assert_not_called()

    def test_get_interface_doh_state_uses_prefetched_data(self):
        manager, ps_adapter = self._make_manager()
        prefetched_doh = [
            DoHServer(server_address="1.1.1.1", doh_template="https://cloudflare-dns.com/dns-query"),
            DoHServer(server_address="8.8.8.8", doh_template="https://dns.google/dns-query"),
        ]
        with patch.object(manager, "_get_encryption_info", return_value=(True, "Encrypted only (DoH)")):
            state = manager.get_interface_doh_state(
                "5",
                "Ethernet",
                dns_servers=["1.1.1.1"],
                all_doh_servers=prefetched_doh,
            )

        assert len(state.doh_servers) == 1
        assert state.doh_servers[0].server_address == "1.1.1.1"
        assert state.encryption_enabled is True
        ps_adapter.get_dns_servers.assert_not_called()

    def test_configure_provider_doh_without_template_skips_doh(self):
        manager, ps_adapter = self._make_manager()
        ps_adapter.execute.return_value = (True, "DNS servers applied successfully")

        ok, _msg = manager.configure_provider_doh(
            interface_index="5",
            dns_servers=["8.8.8.8"],
            doh_template=None,
            policy_encrypted_only=False,
        )

        assert ok is True
        sent_script = ps_adapter.execute.call_args[0][0]
        assert "Add-DnsClientDohServerAddress" not in sent_script

    def test_configure_provider_doh_resets_ebpf_when_not_encrypted_only(self):
        manager, ps_adapter = self._make_manager()
        ps_adapter.execute.return_value = (True, "OK")

        ok, _msg = manager.configure_provider_doh(
            interface_index="5",
            dns_servers=["1.1.1.1"],
            doh_template="https://cloudflare-dns.com/dns-query",
            policy_encrypted_only=False,
        )

        assert ok is True
        sent_script = ps_adapter.execute.call_args[0][0]
        assert "-Value 0" in sent_script


class TestDNSVerifier:
    """Tests for DNSVerifier snapshot, batch verification, and rollback."""

    def test_verify_dns_uses_batch_when_available(self):
        ps_adapter = MagicMock()
        ps_adapter.resolve_dns_batch.return_value = {
            "example.com": (True, ""),
            "google.com": (True, ""),
        }
        verifier = DNSVerifier(ps_adapter)

        result = verifier.verify_dns(test_domains=["example.com", "google.com"])

        assert result.status == VerificationStatus.SUCCESS
        assert result.is_successful is True
        ps_adapter.resolve_dns_batch.assert_called_once_with(["example.com", "google.com"], timeout=5)

    def test_verify_dns_falls_back_to_single_resolve(self):
        ps_adapter = SimpleNamespace(
            resolve_dns=lambda domain, timeout=5: (domain == "example.com", "failed" if domain != "example.com" else "")
        )
        verifier = DNSVerifier(ps_adapter)

        result = verifier.verify_dns(test_domains=["example.com", "broken.example"])

        assert result.status == VerificationStatus.PARTIAL
        assert result.success_rate == 0.5

    def test_verify_and_rollback_on_failure_restores_dhcp(self):
        ps_adapter = MagicMock()
        ps_adapter.get_dns_servers.return_value = []
        ps_adapter.resolve_dns_batch.return_value = {
            "example.com": (False, "Command timed out after 5 seconds"),
            "google.com": (False, "Command timed out after 5 seconds"),
        }
        ps_adapter.reset_dns.return_value = (True, "DNS reset to automatic (DHCP)")

        verifier = DNSVerifier(ps_adapter)
        assert verifier.create_snapshot("5", "Ethernet") is True

        passed, result, rollback_msg = verifier.verify_and_rollback_on_failure(
            "5",
            test_domains=["example.com", "google.com"],
        )

        assert passed is False
        assert result.status == VerificationStatus.TIMEOUT
        assert "DHCP" in rollback_msg
        ps_adapter.reset_dns.assert_called_once_with("5")
