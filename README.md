# t3code-quota-ui-windows

Windows port of [Leobai03/t3code-quota-ui](https://github.com/Leobai03/t3code-quota-ui) v1.4.3 — the T3 Code quota UI patch, made to run on Windows.

Upstream is macOS-only. This port keeps everything, including the two
features first dropped for being macOS-only: Antigravity dual-account
isolation (now via the Windows Credential Manager) and the disk-cache
cleaner (now via Windows `%LOCALAPPDATA%` / `%APPDATA%` paths). Details
in [PORTING.md](PORTING.md).

## Install (Windows)

```powershell
winget install T3Tools.T3Code
powershell -ExecutionPolicy Bypass -File .\install.ps1
```

Full instructions, scope, and what is still unverified: [README-WINDOWS.md](README-WINDOWS.md).

## What you get

- Compact 2-column Limits grid, multi-account side-by-side
- ¥/$ and 中/EN live toggles in Usage
- Topbar quota pills, model-picker quota badges, burn-rate forecast
- Stardust V18 starship effort slider + Composer V9 styling
- Preview-pin annotations, custom API endpoint visibility
- Magpie API wallet balances in Usage → Limits (reads the local Magpie snapshot; no API keys copied)
- Antigravity dual-account OAuth isolation (Windows Credential Manager)
- Disk-cache scan/clean with a toolbar button (Windows cache paths)

## Rollback

```powershell
powershell -ExecutionPolicy Bypass -File .\uninstall.ps1
```

## Credits

- T3 Code: [pingdotgg/t3code](https://github.com/pingdotgg/t3code) (MIT)
- Original patch: [Leobai03/t3code-quota-ui](https://github.com/Leobai03/t3code-quota-ui) (MIT) — upstream README kept as [README-UPSTREAM.md](README-UPSTREAM.md)
- Stardust: [zds-xiaoxin/xiaoxin-t3code](https://github.com/zds-xiaoxin/xiaoxin-t3code) (MIT)
