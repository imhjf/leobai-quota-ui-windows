# PORTING.md — Windows UI-only port: what changed, line by line

Source: `Leobai03/t3code-quota-ui`, v1.4.3, HEAD `2eaab54` (2026-11-23).
Base file for the port: `scripts/patch-asar.mjs` (2,794 lines upstream).
All other patch logic is byte-identical to upstream unless listed here.

Reproduce: `python3 tools/port_patch.py` applies every edit below to a
pristine upstream `patch-asar.mjs` (it asserts each anchor occurs exactly
once, so it fails loudly instead of silently half-applying). One fix was
applied by hand after that script ran and is folded back into it:
the `cacheCleanerAvailable` interpolation (see §4).

## 1. `parseArgs()` — new `--platform auto|win32|darwin`

- Added `platform: "auto"` to opts, `--platform` / `--platform=` parsing,
  and validation. Error message for missing `--app` changed from
  `<path-to-T3-Code.app>` to `<T3 Code app dir, resources dir, or app.asar file>`.
- `auto` (default) decides from the layout found on disk and from
  `process.platform`; `win32` forces Windows UI-only mode; `darwin`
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

- `buildInjectedHeadBlock(opts.lang, { cacheCleanerAvailable: !windowsUiOnly })`
- `patchChatUsageBundle(updated, !windowsUiOnly)`
- `patchServerBundle(updated, { uiOnlyWindows: windowsUiOnly })`
- `patchRuntimeLayerBundle` is only called when `!windowsUiOnly`.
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

## 5. `patchChatUsageBundle(src, includeCacheButton = true)` — no cache button on Windows

- Early auto-heal path (already-patched bundles): `if (!includeCacheButton) return src;`
  — the heal would otherwise re-add a button whose server routes don't exist.
  (install.ps1 always restores the clean backup first, so a mac-patched
  asar should never reach this path on Windows.)
- Main toolbar (`__t3RenderToolbarToggles`, inside the injected template):
  the button is now `globalThis.__t3QuotaUi?.cacheCleanerAvailable === false ? null : (button…)`
  and the children array is filtered with `.filter(Boolean)`, so on Windows
  the toolbar is `[currency, language]` with no cache button.

## 6. `patchServerBundle(src, opts = {})` — §1 only on Windows

After §1 (custom API endpoint visibility, platform-agnostic):

```js
if (opts.uiOnlyWindows === true) return out;
```

§2 (per-instance Antigravity OAuth isolation: `SSH_CONNECTION` trick,
`__t3SnapshotAgyOAuth`, `__t3PrepareAgySignIn`, macOS Keychain via the
`security` CLI) and §3 (macOS disk-cache `__t3_cache_scan` /
`__t3_cache_clean` routes, `~/Library/Caches`, `~/Library/Application Support`)
are skipped entirely. Their code is still present in the file and still
runs in macOS mode.

## 7. `patchRuntimeLayerBundle` — skipped on Windows

Not called from `main()` when `windowsUiOnly`. It exists to scan the local
Antigravity binary for a 35-char `GOCSPX-` client secret, verify it with a
live `oauth2.googleapis.com/token` call, and write `acp_token.json` —
macOS Keychain fallback included, no Windows equivalent in this port,
and out of the UI-only scope.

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
  T3 runs).

## 9. Verification

`node tests/fake-asar-test.mjs` — 19 checks, all passing at delivery
(2026-11-23). It builds minimal fake asars containing only the exact
anchor strings the real bundles have, in both a Windows layout
(`resources/app.asar`) and a macOS layout (`.app` + `Info.plist`), and
asserts the Windows/macOS gating both ways, `--dry-run` purity, and
second-run idempotency. It does **not** verify a real Windows T3 launch,
real bundle anchors in the current T3 release, or the PowerShell scripts
(no PowerShell on the Linux build machine) — see README-WINDOWS.md.
