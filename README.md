# DNS Changer

[![GitHub release](https://img.shields.io/github/v/release/gulp79/DNSChanger?include_prereleases)](https://github.com/gulp79/DNSChanger/releases/latest)
![Total Downloads](https://img.shields.io/github/downloads/gulp79/DNSChanger/total)
![Platform](https://img.shields.io/badge/Platform-Windows-blue)
![Python](https://img.shields.io/badge/Python-3.12+-green)
![License](https://img.shields.io/badge/License-MIT-orange)

---

☕ **Enjoying my work?**

<a href="https://ko-fi.com/gulp79"><img src="ui/kofi-support.webp" alt="Support me on Ko-fi" height="128" style="vertical-align: middle;" /></a>

---

A Windows desktop application for configuring DNS servers and native DNS over HTTPS (DoH), with automatic verification and rollback.

![DNS Changer interface](https://github.com/user-attachments/assets/a62b6941-547a-4707-a0f5-26dab398702d)

## Features

- Detects active physical network adapters and applies settings to one or more at once.
- Loads DNS providers from YAML or JSON, validated with Pydantic.
- Registers native DoH servers on Windows 11 / Server 2022+ and supports encrypted-only mode.
- Verifies DNS resolution after applying and automatically rolls back on failure.
- Resets DNS to DHCP and optionally flushes the DNS cache.
- Migrates the legacy `dns_list.txt` format to YAML.
- Requests UAC elevation automatically and logs to `dnschanger.log`.

## Requirements

- Windows 10 20H2+ / Windows 11 / Windows Server 2019+.
- DoH and encrypted-only mode require Windows 11 or Windows Server 2022+.
- Python 3.12+ when running from source.
- Administrator privileges to change network settings.

## Installation

### Run from source

```powershell
git clone https://github.com/gulp79/DNSChanger.git
cd DNSChanger
python -m pip install -r requirements.txt
python dns_changer.py
```

### Standalone executable

Download the latest release from the [Releases](https://github.com/gulp79/DNSChanger/releases) page, extract it, and run `DNSChanger.exe`.

## Usage

1. Launch the application and accept the UAC prompt.
2. Select one or more network interfaces.
3. Use the search box to filter by name, IP, or `#tag`, then choose a DNS provider.
4. Enable **Use DoH** if the provider supports it and Windows is compatible.
5. Click **Apply DNS Settings**. The application applies the configuration, verifies resolution, and rolls back automatically after 30 seconds if verification fails (unless you click **Keep New DNS (Cancel Auto-Rollback)**).
6. Click **Reset to DHCP** to restore automatic DNS.

## Configuration

Providers are defined in `dns_providers.yaml`:

```yaml
version: 1
providers:
  - name: "Cloudflare"
    ipv4: ["1.1.1.1", "1.0.0.1"]
    ipv6: ["2606:4700:4700::1111"]
    doh_template: "https://cloudflare-dns.com/dns-query"
    tags: ["privacy", "fast", "public"]
    policy:
      encrypted_only: true
      autoupgrade: true
      allow_udp_fallback: false
```

| Field | Description |
| --- | --- |
| `name` | Unique display name (required). |
| `ipv4` | IPv4 DNS addresses applied by the UI (required). |
| `ipv6` | IPv6 addresses; currently schema-only. |
| `doh_template` | DoH endpoint URL. |
| `tags` | Free-form categories used for filtering. |
| `policy.encrypted_only` | Require encrypted DNS; needs `doh_template` and Windows 11+. |
| `policy.autoupgrade` | Upgrade to DoH automatically when possible. |
| `policy.allow_udp_fallback` | Allow unencrypted fallback. |

An enterprise example is available in `dns_providers_enterprise_example.yaml`.

### Helper scripts

```powershell
# Validate a configuration file
python scripts/validate_config.py dns_providers.yaml

# Create a provider interactively
python scripts/create_config.py
```

### Legacy migration

If `dns_list.txt` exists and `dns_providers.yaml` does not, the application offers to migrate it. The legacy format is:

```text
# Name,PrimaryDNS,SecondaryDNS
Google,8.8.8.8,8.8.4.4
Cloudflare,1.1.1.1,1.0.0.1
```

## Build

```powershell
# PyInstaller (fast)
python build.py pyinstaller

# Nuitka (optimized, slower)
python build.py nuitka
```

Both produce `DNSChanger.exe` and a release folder. The GitHub Actions workflows in `.github/workflows/` can also be triggered manually.

## Troubleshooting

| Problem | Solution |
| --- | --- |
| DoH not supported | Requires Windows 11 or Server 2022+. Plain DNS still works on Windows 10. |
| Access denied | Run as administrator; the app should request elevation automatically. |
| No active adapters | Verify the adapter is connected and enabled, then refresh the interface list. |
| Verification failed | The app rolls back after 30 seconds. Check provider reachability and firewall rules. |
| DoH blocked by policy | Check the `EnableAutoDoh` value under `HKLM\SOFTWARE\Policies\Microsoft\Windows NT\DNSClient`. |

Detailed diagnostics are written to `dnschanger.log` in the working directory.

## Project structure

```text
dns_changer.py     Entry point, logging, UAC elevation
core/              Provider loading, verification, legacy migration
ps/                PowerShell adapter and DoH manager
models/            Pydantic provider schema
ui/                CustomTkinter interface
scripts/           Standalone validate/create configuration tools
tests/             Pytest unit tests
```

## Development

```powershell
python -m pip install -e ".[dev]"
python -m pytest
```

Repository conventions and agent instructions are in `AGENTS.md`. Release history is available on the [Releases](https://github.com/gulp79/DNSChanger/releases) page.

## License

MIT — see [LICENSE](LICENSE).
