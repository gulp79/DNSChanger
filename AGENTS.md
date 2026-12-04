# AGENTS.md

Agent instructions for this repository. User-facing documentation lives in `README.md`; version history is tracked through Git commits and GitHub Releases.

## Project

DNSChanger is a Windows desktop application (CustomTkinter) that configures DNS servers and native DNS over HTTPS (DoH) on network adapters. It changes live system network settings, so every operation must remain reversible.

- Python >= 3.12; runtime dependencies: `customtkinter`, `pydantic>=2.14`, `pyyaml` (`requirements.txt`).
- Windows only: PowerShell, `*-DnsClient*` cmdlets, registry, UAC.
- Entry point: `dns_changer.py` → `ui/main_window.py` (`DNSChangerApp`).
- Provider catalog: `dns_providers.yaml`, validated by `models/dns_provider.py`.
- DoH requires Windows 11 or Server 2022+; encrypted-only mode requires Windows 11+.

## Commands

Run from the repository root.

```powershell
python -m pip install -r requirements.txt
python -m pip install -e ".[dev]"          # pytest, black, flake8, mypy
python -m pytest                            # unit tests; no admin required
python scripts/validate_config.py dns_providers.yaml
python scripts/create_config.py
python dns_changer.py                       # GUI; requests UAC elevation
python build.py pyinstaller                 # also: nuitka, clean, all
```

`pytest.ini` sets `testpaths = tests`, verbose output and strict markers. No lint/format configuration is committed: match the existing style instead of reformatting unrelated code.

## Architecture

| Path | Responsibility |
| --- | --- |
| `dns_changer.py` | Logging, admin check/elevation, GUI bootstrap |
| `ui/main_window.py` | CustomTkinter UI; apply/verify/rollback orchestration |
| `core/dns_loader.py` | YAML/JSON loading and validation |
| `core/dns_verifier.py` | Snapshots, resolution checks, rollback |
| `core/migration.py` | Legacy `dns_list.txt` → YAML migration |
| `ps/ps_adapter.py` | PowerShell wrapper: adapters, DNS, resolution, cache flush |
| `ps/doh_manager.py` | DoH registration, encryption mode, per-interface state |
| `models/dns_provider.py` | Pydantic models and schema constraints |
| `scripts/` | Standalone config validate/create CLIs |
| `tests/` | Pytest unit tests |

Apply flow: `_apply_dns_thread` creates a snapshot, calls `set_dns_servers` or `configure_provider_doh`, and runs `verify_dns` in the background thread; on failure `_verify_dns_and_rollback` schedules an auto-rollback after 30 seconds (cancellable via **Keep New DNS**).

## Invariants

- Keep Windows 10 compatibility: DoH is optional and must degrade cleanly when unsupported.
- Do not require administrator rights for unit tests.
- Never bypass validation: new providers and fields go through `DNSProvider` / `DNSPolicy`.
- The UI currently applies `provider.ipv4`; `ipv6` is schema-only until the apply path supports it.
- Prefer `winreg` for read-only registry checks and batch PowerShell calls (`get_all_dns_servers`, `resolve_dns_batch`) over repeated `powershell.exe` invocations; `PowerShellAdapter.execute` applies `-NoProfile`, timeout, and hidden-window flags.
- Never interpolate unvalidated input into PowerShell command strings (`_validate_interface_index`, `_validate_domain`).
- DoH registration is system-wide. `DNSVerifier.rollback` restores DNS servers or DHCP only; it does not remove `Add-DnsClientDohServerAddress` entries or reset `EnableDohEbpf`.
- Keep changes reversible: snapshot before changes, preserve DHCP reset, never disable Defender, firewall, or UAC.
- Do not commit build output or runtime artifacts (`build/`, `dist/`, `release/`, `__pycache__/`, `dnschanger.log`).

## Code conventions

- PEP 8, four spaces, `snake_case` for functions and variables, `PascalCase` for classes.
- Add type hints and short Google-style docstrings to public functions and methods.
- Core and PowerShell layers return `(bool, message)`; log details with `logging` and surface concise messages to the UI.
- All blocking PowerShell and network work runs off the Tk main thread (`_refresh_interfaces`, `_update_current_status`, `_apply_dns_thread`, `_reset_dns`); update widgets on the main thread via `after` and guard async status updates with `_status_request_id`.
- Add dependencies to `requirements.txt` and, when relevant, to `setup.py` extras.

## Tests and done criteria

- Add or update tests in `tests/` for loader, model, migration, verifier, and mocked PowerShell/DoH changes.
- Run `python -m pytest` and report the exact result.
- Changes in `ps/` or `ui/` require manual Windows verification with admin rights: apply, verify, rollback, reset to DHCP. State clearly what was not verified.
- Update `README.md` for user-visible behavior.
- Do not add summary, report, or walkthrough files to the repository.

## Safety

- This tool modifies live network configuration. Do not run apply or reset operations against real adapters without explicit user approval.
- Do not log or commit secrets, tokens, or personal data.
- Prefer read-only inspection; ask before destructive or privileged actions.
