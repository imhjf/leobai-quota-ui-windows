# PORTING.md — Windows port: what changed, line by line

Source: `Leobai03/t3code-quota-ui`, v1.4.3, HEAD `2eaab54` (2026-11-23).
Base file for the port: `scripts/patch-asar.mjs` (2,794 lines upstream).
All other patch logic is byte-identical to upstream unless listed here.

Reproduce: `python3 tools/port_patch.py` applies every edit below to a
pristine upstream `patch-asar.mjs` (it asserts each anchor occurs exactly
once, so it fails loudly instead of silently half-applying). One fix was
applied by hand after that script ran and is folded back into it:
the `cacheCleanerAvailable` interpolation (see §4).

Upstream moved on the same day: v1.4.4 (`39e587b`, compact 26px V18
slider + smaller model-picker popover) changed only the V18 slider
block in `patch-asar.mjs`. It is **not** pulled in — the port stays on
v1.4.3, which is what the tests verify.

## 1. `parseArgs()` — new `--platform auto|win32|darwin`

- Added `platform: "auto"` to opts, `--platform` / `--platform=` parsing,
  and validation. Error message for missing `--app` changed from
  `<path-to-T3-Code.app>` to `<T3 Code app dir, resources dir, or app.asar file>`.
- `auto` (default) decides from the layout found on disk and from
  `process.platform`; `win32` forces Windows mode; `darwin`
  requests upstream macOS behaviour (a warning is printed if the layout
  found is actually Windows-style).

## 2. New `resolveAppPaths(appInput)` — replaces the hardcoded mac paths

Upstream `main()` hardcoded:

```js
path.join(appPath, "Contents/Resources/app.asar")
path.join(appPath, "Contents/Info.plist")   // throws if missing
```

The port accepts, in order:

1. a file ending in `.asar` (used directly; treated as Windows layout),
2. `<dir>/Contents/Resources/app.asar` + `Info.plist` (macOS `.app`),
3. `<dir>/resources/app.asar` (Windows install dir),
4. `<dir>/app.asar`,
5. if the input dir itself is named `resources`, `<dir>/app.asar`.

Returns `{ appPath, asarPath, plistPath|null, isWindows, label }`.
`plistPath` is `null` unless a real `Info.plist` exists next to the asar.

## 3. `main()` — `windowsUiOnly` flag, plist optional

```js
const windowsUiOnly =
  opts.platform === "win32" || resolved.isWindows || process.platform === "win32";
```

Windows is now a full port, not UI-only: the flag survives only for
the layout log line. The calls it used to gate are now unconditional:

- `buildInjectedHeadBlock(opts.lang, { cacheCleanerAvailable: true })`
- `patchChatUsageBundle(updated, true)`
- `patchServerBundle(updated)` (no opts — the early return is gone)
- `patchRuntimeLayerBundle` is called whenever the bundle contains
  `"antigravity-acp", "acp_token.json"`, on both platforms.
- ASAR rebuild (`rebuildTree` / `computeIntegrity`) is unchanged — the
  per-file SHA-256 records in the ASAR header are platform-agnostic.
- The `ElectronAsarIntegrity` plist update now runs only `if (plistPath)`.
  On Windows it prints the new header hash and a warning that a failed
  launch should be rolled back with `uninstall.ps1`.
- `isDirectRun` now uses `fileURLToPath(import.meta.url)` instead of
  `path.resolve(new URL(import.meta.url).pathname)` — the latter yields
  `/C:/...` on Windows and would never match `process.argv[1]`.

## 4. `buildInjectedHeadBlock(defaultLang, opts = {})` — cache flag

Added to the injected `window.__t3QuotaUi` API:

```js
cacheCleanerAvailable: ${opts.cacheCleanerAvailable !== false},
```

The `${...}` interpolation is load-bearing: this line sits inside the
runtime template literal, so the boolean is baked in at patch time.
The first version of this port wrote a bare `opts.cacheCleanerAvailable`
here; in the browser `opts` is undefined, which would have thrown while
building the API object and broken the entire injected runtime. The
fake-ASAR test caught it (see `tests/fake-asar-test.mjs`).

The flag defaults to `true` on both platforms now, because the
cache-cleaner server routes (§3) exist on Windows too. The toolbar
button still checks it (`cacheCleanerAvailable === false ? null : …`)
as a safety net, so a future build without the routes hides the button
instead of calling a dead route.

## 5. `patchChatUsageBundle(src, includeCacheButton = true)` — cache button always on

- Early auto-heal path (already-patched bundles): `if (!includeCacheButton) return src;`
  — kept as a guard for direct callers; `main()` always passes `true` now.
  (install.ps1 always restores the clean backup first, so a mac-patched
  asar should never reach this path on Windows.)
- Main toolbar (`__t3RenderToolbarToggles`, inside the injected template):
  the button is `globalThis.__t3QuotaUi?.cacheCleanerAvailable === false ? null : (button…)`
  and the children array is filtered with `.filter(Boolean)`.
- The button/modal wording dropped the OS name ("macOS 磁盘缓存清理中心"
  → "磁盘缓存清理中心", "Preview & clean macOS disk cache" →
  "Preview & clean disk cache") because the same UI now runs on both.

## 6. `patchServerBundle(src)` — §2 and §3 with Windows branches

### §2 — Antigravity OAuth file isolation (Credential Manager on Windows)

Upstream's macOS code reads the one shared Google sign-in from the
Keychain with the `security` CLI. On Windows the same sign-in lives in
Credential Manager as generic credential `gemini:antigravity`
(go-keyring's `service:username` target). The port keeps one code path
with platform branches:

- `__t3SnapshotAgyOAuth` (runs right after `onAuthenticated`): guard is
  now `process.platform !== "darwin" && process.platform !== "win32"`;
  on Windows it reads the token via `__t3ReadWinCred()` (see §10) instead
  of `security find-generic-password`, then writes the per-profile
  `antigravity-oauth-token` (0600) and drops stale `acp_token.json`.
- `__t3PrepareAgySignIn` (runs before a new sign-in): same guard; when
  another profile already has its own oauth file, it clears the shared
  store — `__t3DeleteWinCred()` (`cmdkey /delete:gemini:antigravity`) on
  Windows, `security delete-generic-password` on macOS.
- `__t3ClearAgyOAuth` (sign-out) is platform-agnostic file deletion,
  unchanged.
- The `SSH_CONNECTION` gating (`safeSshExpr`, only when the profile
  already has its oauth file) is unchanged — it is just an environment
  variable in the spawned ACP process, and upstream T3 itself passes it
  on all platforms for `oauth-personal`.

### §3 — disk-cache `__t3_cache_scan` / `__t3_cache_clean` routes

`__collectDirs()` mirrors the two macOS Library roots with their
Windows counterparts:

| macOS | Windows |
| --- | --- |
| `~/Library/Caches` | `%LOCALAPPDATA%` (falls back to `%USERPROFILE%\AppData\Local`) |
| `~/Library/Application Support` | `%APPDATA%` (falls back to `%USERPROFILE%\AppData\Roaming`) |
| `~/.t3/userdata/...` | `%USERPROFILE%\.t3\userdata\...` (same `~/.t3` tree) |

- The `t3*` / `com.t3tools` / `t3code` directory filters also accept
  `T3 Code` (the likely Electron userData dir name on Windows — **not
  verified against a real install**; the scan tolerates a miss by
  simply finding no dirs).
- Group labels dropped the OS name ("macOS 应用系统缓存" → "应用系统缓存");
  `displayPath` strings are platform ternaries (`%LOCALAPPDATA%\t3*`,
  `%APPDATA%\t3*\…`, `%USERPROFILE%\.t3\…` on Windows).
- The scan/clean logic itself (`__statDir`, `__cleanDir`, the
  `confirm=1` + `ids=` allow-list, the `text$4` JSON response) is
  byte-identical to upstream. Cleanup still only deletes the contents
  of the listed dirs, never the dirs' parents, and never touches
  session databases or auth tokens.

## 7. `patchRuntimeLayerBundle` — runs on Windows too

- The binary scan now matches `antigravity.exe` as well as
  `antigravity` (the Windows download name).
- `__t3SyncAgyQuotaAuthV2` gained a `win32` branch next to the darwin
  one: when neither the per-profile oauth file nor `acp_token.json`
  has a refresh token, it reads the shared sign-in with
  `__t3ReadWinCred()` (see §10) and writes a verified `acp_token.json`.
- `curl` is used for the live OAuth verification on both platforms
  (Windows 10+ ships `curl.exe` in System32).
- The `__t3ReadWinCred` / `__t3DeleteWinCred` helpers are injected into
  this bundle as well as the server bundle (one shared constant, §10).

## 8. What was NOT changed

- Every other patch function is byte-identical: `patchUsageFormatBundle`,
  `patchUsageShortcutsBundle`, `patchUsageLimitsShared`, `patchUsageLimitsView`,
  `patchModelPickerBundle`, `patchChatTopbarBundle`, `patchPreviewPanelBundle`,
  the `ZH_PAIRS_*` string tables, `computeIntegrity` / ASAR rebuild.
- `scripts/stardust/v18-starship-scenes.js` and `v9-stardust.css`: copied
  verbatim (platform-agnostic JS/CSS).
- `scripts/apply-source-patches.mjs`: copied verbatim, unused by
  `install.ps1` (upstream v1.1.0 snapshot; no `--build-full` in this port).
- `install.sh` / `uninstall.sh`: upstream macOS originals, kept for
  reference; `install.ps1` / `uninstall.ps1` are the Windows equivalents,
  written from scratch (not a translation — different backup layout,
  no plist/codesign/xattr, version read from the exe, process stop via
  `Get-Process`/`Stop-Process` because Windows locks `app.asar` while
  T3 runs). `install.ps1` also includes the `fix_antigravity_install_metadata`
  step from `install.sh` (adds `"harness": null` to
  `%USERPROFILE%\.t3\tools\antigravity-acp\*\*.install-complete.json`),
  implemented with `ConvertFrom-Json`/`ConvertTo-Json`.

## 9. Verification

`node tests/fake-asar-test.mjs` — 28 checks, all passing
(2026-11-23). It builds minimal fake asars containing only the exact
anchor strings the real bundles have, in both a Windows layout
(`resources/app.asar`) and a macOS layout (`.app` + `Info.plist`), and
asserts the Windows/macOS behaviour both ways, `--dry-run` purity,
second-run idempotency, and — new in this version — that the injected
Windows credential helper and the cache-routes block parse cleanly
(`node --check` on the extracted regions), which is what guards the
template-escaping in §10 and the `\\` display paths in §6.

It does **not** verify a real Windows T3 launch, real bundle anchors
in the current T3 release, the PowerShell scripts (no PowerShell on
the Linux build machine), or the actual Credential Manager round-trip
(no Windows Antigravity install here) — see README-WINDOWS.md.

## 10. New `WIN_CRED_HELPERS` — reading Credential Manager from Node

One shared string constant, injected into the server bundle (§2) and
the runtime layer bundle (§7). Three functions:

- `__t3DecodeWinCred(t)` — strips go-keyring's `go-keyring-base64:` /
  `go-keyring-encoded:` prefixes (same decoding upstream T3 applies in
  `decodeGoKeyringSecret`).
- `__t3ReadWinCred()` — reads generic credential `gemini:antigravity`
  and returns the decoded token JSON string, or `""` on any failure
  (never throws — callers fall back to upstream behaviour).
  1. **ffi-rs first**, mirroring upstream T3's own `readWindowsCliCredential`
     (`apps/server/src/provider/antigravityUsageLimits.ts`):
     `CredReadW("gemini:antigravity", 1 /* GENERIC */, 0)`, then
     `RtlMoveMemory` reads `CredentialBlobSize` (offset 32) and the
     `CredentialBlob` pointer (offset 40); `CredFree` after. `ffi-rs`
     is a real dependency of the T3 server, so it resolves from the
     bundle via `createRequire(import.meta.url)`. `ERROR_NOT_FOUND`
     (1168) returns `""`; any other failure falls through.
  2. **PowerShell P/Invoke fallback** — `powershell -NoProfile
     -NonInteractive -Command` with an `Add-Type` C# shim calling the
     same `CredReadW`/`CredFree`, same struct offsets, output as
     base64. No extra modules (the PSGallery `CredentialManager`
     module is deliberately not required).
- `__t3DeleteWinCred()` — `cmdkey /delete:gemini:antigravity`
  (cmdkey can delete but cannot read passwords, which is why the read
  path needs the two methods above).

Why not `PasswordVault`? The WinRT `PasswordVault` API only sees
"Web Credentials", not the generic wincred entries go-keyring writes,
so it would silently find nothing. `CredReadW` is the API upstream
uses, and the PowerShell fallback uses the same call.
