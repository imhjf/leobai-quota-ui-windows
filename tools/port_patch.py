#!/usr/bin/env python3
"""Apply the Windows port edits to scripts/patch-asar.mjs.

Source: Leobai03/t3code-quota-ui v1.4.3 (HEAD 2eaab54, 2026-11-23).
Stage 1 (UI only) then stage 2 (the two dropped features, ported):
  KEEP  - Limits grid + multi-account split, currency/i18n, topbar pills,
          model-picker badges, burn forecast, V18 starship slider + V9
          composer, preview-pin annotations, custom_api visibility.
  STAGE 2 - Antigravity OAuth isolation on Windows (Credential Manager
          "gemini:antigravity" via ffi-rs CredReadW, PowerShell P/Invoke
          fallback, cmdkey delete; §2 + patchRuntimeLayerBundle) and the
          disk-cache scan/clean routes on Windows (%LOCALAPPDATA% /
          %APPDATA% instead of ~/Library; §3 + toolbar button).
  DROP  - --build-full (full rebuild from the nanami fork; macOS-only).
  MAC   - macOS behaviour is preserved: pass --platform darwin (or give a
          .app bundle) and everything runs exactly as upstream.
Run from the project root:  python3 /tmp/port_patch.py
Verified reproducible from the v1.4.3 pristine (HEAD 2eaab54): running
this script on that file yields the shipped patch-asar.mjs byte-for-byte.
Upstream v1.4.4 (39e587b, 2026-11-23) changed only the V18 slider block
(compact 26px track); it is NOT pulled in — the port stays on v1.4.3.
"""
import pathlib, sys

P = pathlib.Path.home() / "workspace/leobai-quota-ui-windows/scripts/patch-asar.mjs"
s = P.read_text(encoding="utf-8")
orig = s

def rep(old, new, count=1):
    global s
    n = s.count(old)
    assert n == count, f"expected {count}x, found {n}x: {old[:120]!r}"
    s = s.replace(old, new)

# 1. Header: mark this as the Windows UI-only port.
rep(
    " * T3 Code Quota & Compact UI Patcher v1.2.0 (macOS app.asar in-place enhancer)",
    " * T3 Code Quota & Compact UI Patcher — Windows UI-only port\n"
    " * (based on Leobai03/t3code-quota-ui v1.4.3, HEAD 2eaab54, 2026-11-23;\n"
    " *  upstream file was macOS-only: install.sh, .app bundle, Info.plist,\n"
    " *  codesign, macOS Keychain Antigravity isolation, macOS cache cleaner.\n"
    " *  This port keeps the UI patches only — see PORTING.md for the full list\n"
    " *  of what is kept / dropped / changed. macOS behaviour is preserved\n"
    " *  when --platform darwin is passed or a .app bundle is given.)\n"
    " *\n"
    " * T3 Code Quota & Compact UI Patcher v1.2.0 (macOS app.asar in-place enhancer)",
)

# 2. parseArgs: add --platform auto|win32|darwin.
rep(
    """  const opts = {
    app: "",
    lang: "zh",
    dryRun: false,
  };""",
    """  const opts = {
    app: "",
    lang: "zh",
    dryRun: false,
    platform: "auto",
  };""",
)
rep(
    """    } else if (arg === "--dry-run") {
      opts.dryRun = true;
    }
  }""",
    """    } else if (arg === "--dry-run") {
      opts.dryRun = true;
    } else if (arg === "--platform" && argv[i + 1]) {
      opts.platform = argv[++i].toLowerCase();
    } else if (arg.startsWith("--platform=")) {
      opts.platform = arg.slice("--platform=".length).toLowerCase();
    }
  }""",
)
rep(
    'throw new Error("Missing required --app <path-to-T3-Code.app>");',
    'throw new Error("Missing required --app <T3 Code app dir, resources dir, or app.asar file>");',
)
rep(
    """  if (opts.lang !== "zh" && opts.lang !== "en") {
    throw new Error(`Unsupported --lang "${opts.lang}". Expected "zh" or "en".`);
  }
  return opts;""",
    """  if (opts.lang !== "zh" && opts.lang !== "en") {
    throw new Error(`Unsupported --lang "${opts.lang}". Expected "zh" or "en".`);
  }
  if (opts.platform !== "auto" && opts.platform !== "win32" && opts.platform !== "darwin") {
    throw new Error(`Unsupported --platform "${opts.platform}". Expected "auto", "win32" or "darwin".`);
  }
  return opts;""",
)

# 3. resolveAppPaths(): accept a .app bundle, a Windows install dir
#    (<dir>/resources/app.asar), a dir holding app.asar, or app.asar itself.
rep(
    "const BLOCK_SIZE = 4 * 1024 * 1024;",
    """// Resolve the app.asar location from whatever the user points at:
//   - /Applications/T3 Code.app            -> Contents/Resources/app.asar (+ Info.plist, macOS)
//   - C:\\\\Users\\\\<you>\\\\AppData\\\\Local\\\\Programs\\\\T3 Code
//                                          -> resources/app.asar (Windows, no plist)
//   - <dir>/app.asar  or  <dir>/resources  -> that app.asar
//   - <path>/app.asar (a file)             -> itself
// Returns { appPath, asarPath, plistPath|null, isWindows, label }.
function resolveAppPaths(appInput) {
  const input = path.resolve(appInput);
  if (fs.existsSync(input) && fs.statSync(input).isFile() && input.toLowerCase().endsWith(".asar")) {
    return { appPath: path.dirname(path.dirname(input)), asarPath: input, plistPath: null, isWindows: true, label: "app.asar file" };
  }
  const candidates = [
    { asarPath: path.join(input, "Contents", "Resources", "app.asar"), plistPath: path.join(input, "Contents", "Info.plist"), label: "macOS .app bundle" },
    { asarPath: path.join(input, "resources", "app.asar"), plistPath: null, label: "Windows install dir (resources/app.asar)" },
    { asarPath: path.join(input, "app.asar"), plistPath: null, label: "app.asar in dir" },
  ];
  if (path.basename(input).toLowerCase() === "resources") {
    candidates.unshift({ asarPath: path.join(input, "app.asar"), plistPath: null, label: "resources dir" });
  }
  for (const c of candidates) {
    if (fs.existsSync(c.asarPath)) {
      const isMac = c.plistPath !== null && fs.existsSync(c.plistPath);
      return { appPath: input, asarPath: c.asarPath, plistPath: isMac ? c.plistPath : null, isWindows: !isMac, label: c.label };
    }
  }
  throw new Error(
    `app.asar not found under: ${input} (tried ${candidates.map((c) => c.asarPath).join(", ")}). ` +
      `On Windows pass the install dir, e.g. --app "%LOCALAPPDATA%\\\\Programs\\\\T3 Code".`,
  );
}

const BLOCK_SIZE = 4 * 1024 * 1024;""",
)

# 4. buildInjectedHeadBlock: runtime flag so the toolbar can hide the
#    cache-cleaner button when its server routes were not patched.
rep(
    "export function buildInjectedHeadBlock(defaultLang = \"zh\") {",
    "export function buildInjectedHeadBlock(defaultLang = \"zh\", opts = {}) {",
)
rep(
    """    computeBurnForecast,
    getProviderQuota,
    buildTopbarPills,
    openCacheCleaner,""",
    """    computeBurnForecast,
    getProviderQuota,
    buildTopbarPills,
    // Windows UI-only port: false when the macOS cache-cleaner server routes
    // were skipped, so the toolbar hides its button instead of calling a
    // route that does not exist. macOS default stays true.
    // NOTE: the interpolation on the next line is deliberate — this code
    // lives inside the runtime template literal, so the boolean must be
    // baked in at patch time; a bare opts ref here would be undefined
    // in the browser and break the whole injected runtime.
    cacheCleanerAvailable: ${opts.cacheCleanerAvailable !== false},
    openCacheCleaner,""",
)

# 5. patchChatUsageBundle: (a) early auto-heal path — skip on Windows;
#    (b) main toolbar — render the cache button only when available.
rep(
    "function patchChatUsageBundle(src) {",
    "function patchChatUsageBundle(src, includeCacheButton = true) {",
)
rep(
    """  // Auto-heal v1.1-v1.3 already-patched _chat.usage bundle to add macOS Cache Cleaner button
  if (src.includes("__T3UsageRootWrapper")) {
    if (!src.includes("openCacheCleaner")) {""",
    """  // Auto-heal v1.1-v1.3 already-patched _chat.usage bundle to add macOS Cache Cleaner button
  // Windows UI-only port: skip the heal — the cache-cleaner server routes are
  // not patched on Windows, so a button calling them must not be added.
  // (Always patch from a clean base: install.ps1 restores the backup first.)
  if (src.includes("__T3UsageRootWrapper")) {
    if (!includeCacheButton) return src;
    if (!src.includes("openCacheCleaner")) {""",
)
rep(
    """  const __cacheBtn=(0,${jsxNs}.jsx)("button",{
    type:"button",
    className:"t3-pin-bar-btn",
    title:isZh?"预览并清理 macOS 磁盘缓存":"Preview & clean macOS disk cache",
    onClick:()=>globalThis.__t3QuotaUi?.openCacheCleaner?.(),
    children:isZh?"🧹 缓存":"🧹 Cache"
  });
  return (0,${jsxNs}.jsxs)(${jsxNs}.Fragment,{children:[${currButtonExpr},__langSeg,__cacheBtn]});""",
    """  const __cacheBtn=globalThis.__t3QuotaUi?.cacheCleanerAvailable===false?null:(0,${jsxNs}.jsx)("button",{
    type:"button",
    className:"t3-pin-bar-btn",
    title:isZh?"预览并清理 macOS 磁盘缓存":"Preview & clean macOS disk cache",
    onClick:()=>globalThis.__t3QuotaUi?.openCacheCleaner?.(),
    children:isZh?"🧹 缓存":"🧹 Cache"
  });
  return (0,${jsxNs}.jsxs)(${jsxNs}.Fragment,{children:[${currButtonExpr},__langSeg,__cacheBtn].filter(Boolean)});""",
)

# 6. patchServerBundle: Windows UI-only keeps §1 (custom_api visibility) only;
#    §2 (macOS Keychain Antigravity isolation) and §3 (macOS cache routes)
#    are skipped by an early return right after §1.
rep(
    "function patchServerBundle(src) {\n  let out = src;",
    """function patchServerBundle(src, opts = {}) {
  let out = src;
  // Windows UI-only port: only §1 (custom_api visibility) applies here.
  // §2 (macOS Keychain Antigravity isolation) and §3 (macOS disk-cache
  // routes) are skipped entirely — see the early return after §1 below.""",
)
rep(
    """    );
  }

  // 2. Per-instance Antigravity OAuth file isolation on macOS:""",
    """    );
  }

  if (opts.uiOnlyWindows === true) return out;

  // 2. Per-instance Antigravity OAuth file isolation on macOS:""",
)

# 7. main(): resolve paths (plist optional), compute windowsUiOnly, pass the
#    flags through, skip the runtime-layer (Antigravity secret) patch on
#    Windows, and only update ElectronAsarIntegrity when a plist exists.
rep(
    """function main() {
  const opts = parseArgs(process.argv.slice(2));
  const appPath = path.resolve(opts.app);
  const asarPath = path.join(appPath, "Contents/Resources/app.asar");
  const plistPath = path.join(appPath, "Contents/Info.plist");

  if (!fs.existsSync(asarPath)) {
    throw new Error(`app.asar not found at: ${asarPath}`);
  }
  if (!fs.existsSync(plistPath)) {
    throw new Error(`Info.plist not found at: ${plistPath}`);
  }
""",
    """function main() {
  const opts = parseArgs(process.argv.slice(2));
  const resolved = resolveAppPaths(opts.app);
  const appPath = resolved.appPath;
  const asarPath = resolved.asarPath;
  const plistPath = resolved.plistPath;
  // Windows UI-only mode: forced by --platform win32, by a Windows-style
  // layout (resources/app.asar, no Info.plist), or by running on Windows.
  // In this mode the macOS-only server patches are skipped (see §6 above
  // and the runtime-layer skip below); macOS keeps the upstream behaviour.
  const windowsUiOnly =
    opts.platform === "win32" || resolved.isWindows || process.platform === "win32";
  if (opts.platform === "darwin" && resolved.isWindows) {
    console.log("[t3code-quota-ui] Warning: --platform darwin with a Windows layout; treating as Windows UI-only.");
  }
  console.log(`[t3code-quota-ui] Layout: ${resolved.label}${windowsUiOnly ? " (Windows UI-only mode)" : ""}`);
""",
)
rep(
    "    const block = buildInjectedHeadBlock(opts.lang);",
    "    const block = buildInjectedHeadBlock(opts.lang, { cacheCleanerAvailable: !windowsUiOnly });",
)
rep(
    "      updated = patchChatUsageBundle(updated);",
    "      updated = patchChatUsageBundle(updated, !windowsUiOnly);",
)
rep(
    """    if (updated.includes("AGY_ACP_FORCE_FILE_STORAGE") || updated.includes("customApiEndpoint")) {
      updated = patchServerBundle(updated);
    }
    if (updated.includes('"antigravity-acp", "acp_token.json"')) {
      updated = patchRuntimeLayerBundle(updated);
    }""",
    """    if (updated.includes("AGY_ACP_FORCE_FILE_STORAGE") || updated.includes("customApiEndpoint")) {
      updated = patchServerBundle(updated, { uiOnlyWindows: windowsUiOnly });
    }
    // Windows UI-only port: skip patchRuntimeLayerBundle entirely. It exists
    // to discover & OAuth-verify a 35-char GOCSPX client secret from the local
    // Antigravity binary and sync acp_token.json — macOS Keychain code with no
    // Windows equivalent in this port, and out of the UI-only scope.
    if (!windowsUiOnly && updated.includes('"antigravity-acp", "acp_token.json"')) {
      updated = patchRuntimeLayerBundle(updated);
    }""",
)
rep(
    """  // Update ElectronAsarIntegrity SHA-256 header digest in Contents/Info.plist
  const newHeaderHash = crypto.createHash("sha256").update(newHeaderBuf).digest("hex");
  let plist = fs.readFileSync(plistPath, "utf8");
  plist = plist.replace(
    /(<key>ElectronAsarIntegrity<\\/key>[\\s\\S]*?<key>Resources\\/app\\.asar<\\/key>\\s*<dict>[\\s\\S]*?<key>hash<\\/key>\\s*<string>)[0-9a-fA-F]{64}(<\\/string>)/,
    `$1${newHeaderHash}$2`,
  );
  fs.writeFileSync(plistPath, plist, "utf8");
  console.log(`[t3code-quota-ui] Updated ElectronAsarIntegrity: ${newHeaderHash}`);""",
    """  // Update ElectronAsarIntegrity SHA-256 header digest in Contents/Info.plist
  // (macOS only — Windows has no Info.plist. The per-file SHA-256 integrity
  // records inside the ASAR header itself were already recalculated above
  // by rebuildTree/computeIntegrity, which is platform-agnostic.
  // UNVERIFIED on real Windows T3: if the Windows build enables Electron's
  // embedded ASAR-integrity fuse, a modified asar may still refuse to start.
  // If T3 fails to launch after patching, run uninstall.ps1 to restore.)
  const newHeaderHash = crypto.createHash("sha256").update(newHeaderBuf).digest("hex");
  if (plistPath) {
    let plist = fs.readFileSync(plistPath, "utf8");
    plist = plist.replace(
      /(<key>ElectronAsarIntegrity<\\/key>[\\s\\S]*?<key>Resources\\/app\\.asar<\\/key>\\s*<dict>[\\s\\S]*?<key>hash<\\/key>\\s*<string>)[0-9a-fA-F]{64}(<\\/string>)/,
      `$1${newHeaderHash}$2`,
    );
    fs.writeFileSync(plistPath, plist, "utf8");
    console.log(`[t3code-quota-ui] Updated ElectronAsarIntegrity: ${newHeaderHash}`);
  } else {
    console.log(`[t3code-quota-ui] No Info.plist (Windows layout); ASAR header hash is ${newHeaderHash}. If T3 refuses to start, restore the backup with uninstall.ps1.`);
  }""",
)

# 8. isDirectRun: fileURLToPath works on Windows drive-letter paths;
#    new URL(...).pathname does not ("/C:/...").
rep(
    """const isDirectRun =
  process.argv[1] &&
  path.resolve(process.argv[1]) === path.resolve(new URL(import.meta.url).pathname);""",
    """const isDirectRun =
  process.argv[1] &&
  path.resolve(process.argv[1]) === path.resolve(fileURLToPath(import.meta.url));""",
)

# ============================ STAGE 2 ============================
# Port the two features stage 1 dropped: Antigravity OAuth isolation
# (Windows Credential Manager) and the disk-cache cleaner (Windows
# paths). Applied on top of the stage-1 output above.

# S2-1. Header: UI-only -> full Windows port.
rep(
    """ * T3 Code Quota & Compact UI Patcher — Windows UI-only port
 * (based on Leobai03/t3code-quota-ui v1.4.3, HEAD 2eaab54, 2026-11-23;
 *  upstream file was macOS-only: install.sh, .app bundle, Info.plist,
 *  codesign, macOS Keychain Antigravity isolation, macOS cache cleaner.
 *  This port keeps the UI patches only — see PORTING.md for the full list
 *  of what is kept / dropped / changed. macOS behaviour is preserved
 *  when --platform darwin is passed or a .app bundle is given.)""",
    """ * T3 Code Quota & Compact UI Patcher — Windows port
 * (based on Leobai03/t3code-quota-ui v1.4.3, HEAD 2eaab54, 2026-11-23;
 *  upstream file was macOS-only: install.sh, .app bundle, Info.plist,
 *  codesign. This port runs on Windows (resources/app.asar, no plist)
 *  and now includes the two features first dropped for being macOS-only:
 *  Antigravity dual-account isolation (Windows Credential Manager
 *  "gemini:antigravity" instead of the macOS Keychain) and the disk
 *  cache cleaner (Windows %LOCALAPPDATA% / %APPDATA% paths instead of
 *  ~/Library). See PORTING.md for the full list of what is kept /
 *  dropped / changed. macOS behaviour is preserved when
 *  --platform darwin is passed or a .app bundle is given.)""",
)

# S2-2. Shared Windows credential helpers (ffi-rs CredReadW first,
# PowerShell P/Invoke fallback, cmdkey delete). Raw string: the file
# bytes contain \\" escapes that must survive verbatim.
rep(
    """const __STARDUST_V9_CSS = fs.existsSync(path.join(__SCRIPT_DIR, "stardust/v9-stardust.css"))
  ? fs.readFileSync(path.join(__SCRIPT_DIR, "stardust/v9-stardust.css"), "utf8")
  : "";""",
    r"""const __STARDUST_V9_CSS = fs.existsSync(path.join(__SCRIPT_DIR, "stardust/v9-stardust.css"))
  ? fs.readFileSync(path.join(__SCRIPT_DIR, "stardust/v9-stardust.css"), "utf8")
  : "";

// Windows Credential Manager read for the shared Antigravity sign-in.
// go-keyring stores it as generic credential "gemini:antigravity" on
// Windows (service:username target); upstream T3 reads it the same way
// with ffi-rs CredReadW (apps/server/src/provider/antigravityUsageLimits.ts).
// Try ffi-rs first (bundled with the T3 server), fall back to a
// PowerShell P/Invoke CredReadW — no extra modules. Injected into both
// the server bundle (§2 snapshot) and the runtime layer bundle (quota
// sync), so it is one shared string constant.
const WIN_CRED_HELPERS = `
const __t3DecodeWinCred = (t) => {
	if (typeof t !== "string" || t.length === 0) return "";
	if (t.indexOf("go-keyring-base64:") === 0) { try { return Buffer.from(t.slice(18), "base64").toString("utf8"); } catch {} return ""; }
	if (t.indexOf("go-keyring-encoded:") === 0) { try { return Buffer.from(t.slice(20), "hex").toString("utf8"); } catch {} return ""; }
	return t;
};
const __t3ReadWinCred = () => {
	try {
		const __req = process.getBuiltinModule("node:module").createRequire(import.meta.url);
		const __ffi = __req("ffi-rs");
		__ffi.open({ library: "t3-advapi32", path: "advapi32.dll" });
		__ffi.open({ library: "t3-kernel32", path: "kernel32.dll" });
		const __copy = (into, from) => __ffi.load({ library: "t3-kernel32", funcName: "RtlMoveMemory", retType: __ffi.DataType.Void, paramsType: [__ffi.DataType.U8Array, __ffi.DataType.BigInt, __ffi.DataType.BigInt], paramsValue: [into, from, BigInt(into.length)] });
		const __out = Buffer.alloc(8);
		const __read = __ffi.load({ library: "t3-advapi32", funcName: "CredReadW", retType: __ffi.DataType.I32, paramsType: [__ffi.DataType.WString, __ffi.DataType.U32, __ffi.DataType.U32, __ffi.DataType.U8Array], paramsValue: ["gemini:antigravity", 1, 0, __out], errno: true });
		if (__read.value === 0) { if (__read.errnoCode === 1168) return ""; throw new Error("CredReadW failed"); }
		const __cred = __out.readBigUInt64LE();
		try {
			const __header = Buffer.alloc(48);
			__copy(__header, __cred);
			const __size = __header.readUInt32LE(32);
			if (__size === 0) return "";
			const __blob = Buffer.alloc(__size);
			__copy(__blob, __header.readBigUInt64LE(40));
			return __t3DecodeWinCred(__blob.toString("utf8"));
		} finally {
			__ffi.load({ library: "t3-advapi32", funcName: "CredFree", retType: __ffi.DataType.Void, paramsType: [__ffi.DataType.BigInt], paramsValue: [__cred] });
		}
	} catch {}
	try {
		const __cp2 = process.getBuiltinModule("node:child_process");
		const __ps = "Add-Type -TypeDefinition 'using System; using System.Runtime.InteropServices; public static class T3Cred { [DllImport(\\"advapi32.dll\\", CharSet=CharSet.Unicode, SetLastError=true)] public static extern bool CredRead(string t, int y, int f, out IntPtr c); [DllImport(\\"advapi32.dll\\")] public static extern void CredFree(IntPtr c); }' -Language CSharp; $p=[IntPtr]::Zero; if (-not [T3Cred]::CredRead('gemini:antigravity',1,0,[ref]$p)) { exit 0 }; $z=[Runtime.InteropServices.Marshal]::ReadInt32($p,32); $b=[Runtime.InteropServices.Marshal]::ReadIntPtr($p,40); $a=New-Object byte[] $z; [Runtime.InteropServices.Marshal]::Copy($b,$a,0,$z); [T3Cred]::CredFree($p); [Convert]::ToBase64String($a)";
		const __b64 = __cp2.execFileSync("powershell", ["-NoProfile", "-NonInteractive", "-Command", __ps], { encoding: "utf8", stdio: ["ignore", "pipe", "ignore"], timeout: 20000 }).trim();
		if (__b64) return __t3DecodeWinCred(Buffer.from(__b64, "base64").toString("utf8"));
	} catch {}
	return "";
};
const __t3DeleteWinCred = () => {
	try { process.getBuiltinModule("node:child_process").execFileSync("cmdkey", ["/delete:gemini:antigravity"], { stdio: "ignore" }); } catch {}
};
`;""",
)

# S2-3. patchServerBundle: drop the stage-1 early return; §2/§3 now run
# on Windows too, with platform branches inside the injected code.
rep(
    """function patchServerBundle(src, opts = {}) {
  let out = src;
  // Windows UI-only port: only §1 (custom_api visibility) applies here.
  // §2 (macOS Keychain Antigravity isolation) and §3 (macOS disk-cache
  // routes) are skipped entirely — see the early return after §1 below.""",
    """function patchServerBundle(src, opts = {}) {
  let out = src;
  // §2 (Antigravity OAuth file isolation) and §3 (disk-cache routes) now
  // run on Windows too, with platform branches inside the injected code
  // (Windows Credential Manager instead of the macOS Keychain;
  // %LOCALAPPDATA% / %APPDATA% instead of ~/Library). See PORTING.md.""",
)
rep(
    """  if (opts.uiOnlyWindows === true) return out;

  // 2. Per-instance Antigravity OAuth file isolation on macOS:""",
    """  // 2. Per-instance Antigravity OAuth file isolation (macOS Keychain /
  // Windows Credential Manager — same logic, different system store):""",
)
rep(
    """  //    - Before starting a new sign-in on a profile without antigravity-oauth-token, if another profile already has its own file, clear shared macOS Keychain so Google browser OAuth opens cleanly for a second account.
  //    - Right after onAuthenticated succeeds, snapshot the newly authorized macOS Keychain token into this profile's own antigravity-oauth-token file (0600) and drop stale acp_token.json so quota probe syncs immediately.""",
    """  //    - Before starting a new sign-in on a profile without antigravity-oauth-token, if another profile already has its own file, clear the shared system credential store (macOS Keychain / Windows Credential Manager) so Google browser OAuth opens cleanly for a second account.
  //    - Right after onAuthenticated succeeds, snapshot the newly authorized system-store token into this profile's own antigravity-oauth-token file (0600) and drop stale acp_token.json so quota probe syncs immediately.""",
)

# S2-4. §2 snapshot: inject the wincred helpers, allow win32, read the
# shared sign-in from Credential Manager on Windows.
rep(
    """      `const __t3SnapshotAgyOAuth = () => {
			try {
				if (process.platform !== "darwin") return;
				const __fs = process.getBuiltinModule("node:fs");
				const __p = process.getBuiltinModule("node:path");
				const __cp = process.getBuiltinModule("node:child_process");
				const __oauthPath = __p.join(profileDirectory, "antigravity-acp", "antigravity-oauth-token");
				const __acpPath = __p.join(profileDirectory, "antigravity-acp", "acp_token.json");
				if (!__fs.existsSync(__oauthPath)) {
					const __kc = __cp.execFileSync("security", ["find-generic-password", "-s", "gemini", "-a", "antigravity", "-w"], { encoding: "utf8", stdio: ["ignore", "pipe", "ignore"] }).trim();""",
    """      `${WIN_CRED_HELPERS}
		const __t3SnapshotAgyOAuth = () => {
			try {
				if (process.platform !== "darwin" && process.platform !== "win32") return;
				const __fs = process.getBuiltinModule("node:fs");
				const __p = process.getBuiltinModule("node:path");
				const __cp = process.getBuiltinModule("node:child_process");
				const __oauthPath = __p.join(profileDirectory, "antigravity-acp", "antigravity-oauth-token");
				const __acpPath = __p.join(profileDirectory, "antigravity-acp", "acp_token.json");
				if (!__fs.existsSync(__oauthPath)) {
					const __kc = process.platform === "win32" ? __t3ReadWinCred() : __cp.execFileSync("security", ["find-generic-password", "-s", "gemini", "-a", "antigravity", "-w"], { encoding: "utf8", stdio: ["ignore", "pipe", "ignore"] }).trim();""",
)

# S2-5. §2 prepare: allow win32, delete the shared credential with
# cmdkey on Windows instead of the security CLI.
rep(
    """		const __t3PrepareAgySignIn = () => {
			try {
				if (process.platform !== "darwin") return;""",
    """		const __t3PrepareAgySignIn = () => {
			try {
				if (process.platform !== "darwin" && process.platform !== "win32") return;""",
)
rep(
    """				if (__siblings.some((d) => __fs.existsSync(__p.join(__parent, d, "antigravity-acp", "antigravity-oauth-token")))) {
					try { __cp.execFileSync("security", ["delete-generic-password", "-s", "gemini", "-a", "antigravity"], { stdio: "ignore" }); } catch {}
				}""",
    """				if (__siblings.some((d) => __fs.existsSync(__p.join(__parent, d, "antigravity-acp", "antigravity-oauth-token")))) {
					try { if (process.platform === "win32") __t3DeleteWinCred(); else __cp.execFileSync("security", ["delete-generic-password", "-s", "gemini", "-a", "antigravity"], { stdio: "ignore" }); } catch {}
				}""",
)

# S2-6. §3 comment + Windows cache roots (%LOCALAPPDATA% / %APPDATA%).
rep(
    "  // 3. v1.4.0 Local macOS Disk Cache Preview & Safe Cleanup API inside layerAssetRoute",
    "  // 3. v1.4.0 Local Disk Cache Preview & Safe Cleanup API inside layerAssetRoute\n  // (macOS ~/Library, Windows %LOCALAPPDATA% / %APPDATA% — see PORTING.md)",
)
rep(
    r"""			const libCaches = [];
			try {
				const lc = __p.join(__home, "Library", "Caches");
				for (const d of __fs.readdirSync(lc)) {
					if (/^(t3|com\\.t3tools|t3code)/i.test(d)) libCaches.push(__p.join(lc, d));
				}
			} catch {}
			const gpuCaches = [];
			try {
				const asDir = __p.join(__home, "Library", "Application Support");
				for (const d of __fs.readdirSync(asDir)) {
					if (/^t3/i.test(d)) {""",
    r"""			const libCaches = [];
			try {
				const lc = process.platform === "win32" ? (process.env.LOCALAPPDATA || __p.join(__home, "AppData", "Local")) : __p.join(__home, "Library", "Caches");
				for (const d of __fs.readdirSync(lc)) {
					if (/^(t3|com\\.t3tools|t3code|T3 Code)/i.test(d)) libCaches.push(__p.join(lc, d));
				}
			} catch {}
			const gpuCaches = [];
			try {
				const asDir = process.platform === "win32" ? (process.env.APPDATA || __p.join(__home, "AppData", "Roaming")) : __p.join(__home, "Library", "Application Support");
				for (const d of __fs.readdirSync(asDir)) {
					if (/^(t3|T3 Code)/i.test(d)) {""",
)
rep(
    r"""				{ id: "t3-logs", labelZh: "T3 运行日志", labelEn: "T3 Runtime Logs", descZh: "客户端与服务端历史日志文件", descEn: "Client & server historical log files", displayPath: "~/.t3/userdata/logs", dirs: [__p.join(__home, ".t3", "userdata", "logs")] },
				{ id: "agy-logs", labelZh: "Antigravity 进程日志", labelEn: "Antigravity ACP Logs", descZh: "多实例 ACP 历史调试日志", descEn: "Historical ACP server debug logs", displayPath: "~/.t3/userdata/providers/antigravity/*/antigravity-acp/log", dirs: agyLogs },
				{ id: "agy-cache", labelZh: "Antigravity 临时缓存", labelEn: "Antigravity Temp Cache", descZh: "可安全重建的临时运行缓存（不动登录凭证）", descEn: "Rebuildable runtime cache (keeps auth tokens)", displayPath: "~/.t3/userdata/providers/antigravity/*/antigravity-acp/cache", dirs: agyCaches },
				{ id: "app-caches", labelZh: "macOS 应用系统缓存", labelEn: "macOS App Caches", descZh: "系统级缓存与更新残留包", descEn: "System-level caches & updater artifacts", displayPath: "~/Library/Caches/t3*", dirs: libCaches },
				{ id: "electron-gpu", labelZh: "Electron GPU / 编译缓存", labelEn: "Electron GPU & Code Cache", descZh: "Chromium 渲染与 JS 字节码缓存", descEn: "Chromium GPU & JS bytecode cache", displayPath: "~/Library/Application Support/t3*/{GPUCache,Code Cache,Cache}", dirs: gpuCaches }""",
    r"""				{ id: "t3-logs", labelZh: "T3 运行日志", labelEn: "T3 Runtime Logs", descZh: "客户端与服务端历史日志文件", descEn: "Client & server historical log files", displayPath: process.platform === "win32" ? "%USERPROFILE%\\\\.t3\\\\userdata\\\\logs" : "~/.t3/userdata/logs", dirs: [__p.join(__home, ".t3", "userdata", "logs")] },
				{ id: "agy-logs", labelZh: "Antigravity 进程日志", labelEn: "Antigravity ACP Logs", descZh: "多实例 ACP 历史调试日志", descEn: "Historical ACP server debug logs", displayPath: process.platform === "win32" ? "%USERPROFILE%\\\\.t3\\\\userdata\\\\providers\\\\antigravity\\\\*\\\\antigravity-acp\\\\log" : "~/.t3/userdata/providers/antigravity/*/antigravity-acp/log", dirs: agyLogs },
				{ id: "agy-cache", labelZh: "Antigravity 临时缓存", labelEn: "Antigravity Temp Cache", descZh: "可安全重建的临时运行缓存（不动登录凭证）", descEn: "Rebuildable runtime cache (keeps auth tokens)", displayPath: process.platform === "win32" ? "%USERPROFILE%\\\\.t3\\\\userdata\\\\providers\\\\antigravity\\\\*\\\\antigravity-acp\\\\cache" : "~/.t3/userdata/providers/antigravity/*/antigravity-acp/cache", dirs: agyCaches },
				{ id: "app-caches", labelZh: "应用系统缓存", labelEn: "App Caches", descZh: "系统级缓存与更新残留包", descEn: "System-level caches & updater artifacts", displayPath: process.platform === "win32" ? "%LOCALAPPDATA%\\\\t3*" : "~/Library/Caches/t3*", dirs: libCaches },
				{ id: "electron-gpu", labelZh: "Electron GPU / 编译缓存", labelEn: "Electron GPU & Code Cache", descZh: "Chromium 渲染与 JS 字节码缓存", descEn: "Chromium GPU & JS bytecode cache", displayPath: process.platform === "win32" ? "%APPDATA%\\\\t3*\\\\{GPUCache,Code Cache,Cache}" : "~/Library/Application Support/t3*/{GPUCache,Code Cache,Cache}", dirs: gpuCaches }""",
)

# S2-7. Runtime layer: inject the wincred helpers, match antigravity.exe,
# and add the win32 system-store fallback in the quota sync.
rep(
    """  // Dynamically discovers & OAuth-verifies the exact 35-char GOCSPX client secret from local antigravity binary
  const helperBlock = `${anchor}
	let __agyClientMetaCache = null;""",
    """  // Dynamically discovers & OAuth-verifies the exact 35-char GOCSPX client secret from local antigravity binary
  const helperBlock = `${anchor}
	${WIN_CRED_HELPERS}
	let __agyClientMetaCache = null;""",
)
rep(
    '} else if (entry.name === "antigravity") {',
    '} else if (entry.name === "antigravity" || entry.name === "antigravity.exe") {',
)
rep(
    """			} else if (process.platform === "darwin") {
				try {
					const kc = nodeCp.execFileSync("security", ["find-generic-password", "-s", "gemini", "-a", "antigravity", "-w"], { encoding: "utf8", stdio: ["ignore", "pipe", "ignore"] }).trim();
					const jsonStr = kc.startsWith("go-keyring-base64:") ? Buffer.from(kc.slice(18), "base64").toString("utf8") : kc;
					const parsed = JSON.parse(jsonStr);
					refresh = parsed?.token?.refresh_token || parsed?.refresh_token || null;
				} catch {}
			}""",
    """			} else if (process.platform === "darwin") {
				try {
					const kc = nodeCp.execFileSync("security", ["find-generic-password", "-s", "gemini", "-a", "antigravity", "-w"], { encoding: "utf8", stdio: ["ignore", "pipe", "ignore"] }).trim();
					const jsonStr = kc.startsWith("go-keyring-base64:") ? Buffer.from(kc.slice(18), "base64").toString("utf8") : kc;
					const parsed = JSON.parse(jsonStr);
					refresh = parsed?.token?.refresh_token || parsed?.refresh_token || null;
				} catch {}
			} else if (process.platform === "win32") {
				try {
					const wkc = __t3ReadWinCred();
					if (wkc) {
						const parsed = JSON.parse(wkc);
						refresh = parsed?.token?.refresh_token || parsed?.refresh_token || null;
					}
				} catch {}
			}""",
)

# S2-8. Neutralise the "macOS" wording in the cache-cleaner UI (the
# routes now exist on Windows too, so the button/modal are OS-neutral).
rep('"🧹 macOS 磁盘缓存清理中心" : "🧹 macOS Disk Cache Cleaner"',
    '"🧹 磁盘缓存清理中心" : "🧹 Disk Cache Cleaner"')
rep('预览并清理 macOS 磁盘缓存', '预览并清理磁盘缓存', count=2)
rep('Preview & clean macOS disk cache', 'Preview & clean disk cache', count=2)
rep(
    """    // Windows UI-only port: false when the macOS cache-cleaner server routes
    // were skipped, so the toolbar hides its button instead of calling a
    // route that does not exist. macOS default stays true.""",
    """    // Windows port: the cache-cleaner server routes now exist on Windows
    // too (§3), so the toolbar button is always available. macOS default
    // stays true.""",
)

# S2-9. main(): Windows is now a full port, not UI-only — the cache
# button, server §2/§3 and the runtime-layer sync all run on Windows.
rep(
    """  // Windows UI-only mode: forced by --platform win32, by a Windows-style
  // layout (resources/app.asar, no Info.plist), or by running on Windows.
  // In this mode the macOS-only server patches are skipped (see §6 above
  // and the runtime-layer skip below); macOS keeps the upstream behaviour.""",
    """  // Windows mode: forced by --platform win32, by a Windows-style
  // layout (resources/app.asar, no Info.plist), or by running on Windows.
  // The server patches (§2 Antigravity isolation, §3 cache routes) now
  // have Windows variants (Credential Manager / %LOCALAPPDATA%); macOS
  // keeps the upstream behaviour.""",
)
rep(
    'console.log("[t3code-quota-ui] Warning: --platform darwin with a Windows layout; treating as Windows UI-only.");',
    'console.log("[t3code-quota-ui] Warning: --platform darwin with a Windows layout; treating as Windows.");',
)
rep(
    'console.log(`[t3code-quota-ui] Layout: ${resolved.label}${windowsUiOnly ? " (Windows UI-only mode)" : ""}`);',
    'console.log(`[t3code-quota-ui] Layout: ${resolved.label}${windowsUiOnly ? " (Windows mode)" : ""}`);',
)
rep(
    "    const block = buildInjectedHeadBlock(opts.lang, { cacheCleanerAvailable: !windowsUiOnly });",
    "    const block = buildInjectedHeadBlock(opts.lang, { cacheCleanerAvailable: true });",
)
rep(
    "      updated = patchChatUsageBundle(updated, !windowsUiOnly);",
    "      updated = patchChatUsageBundle(updated, true);",
)
rep(
    """    if (updated.includes("AGY_ACP_FORCE_FILE_STORAGE") || updated.includes("customApiEndpoint")) {
      updated = patchServerBundle(updated, { uiOnlyWindows: windowsUiOnly });
    }
    // Windows UI-only port: skip patchRuntimeLayerBundle entirely. It exists
    // to discover & OAuth-verify a 35-char GOCSPX client secret from the local
    // Antigravity binary and sync acp_token.json — macOS Keychain code with no
    // Windows equivalent in this port, and out of the UI-only scope.
    if (!windowsUiOnly && updated.includes('"antigravity-acp", "acp_token.json"')) {
      updated = patchRuntimeLayerBundle(updated);
    }""",
    """    if (updated.includes("AGY_ACP_FORCE_FILE_STORAGE") || updated.includes("customApiEndpoint")) {
      updated = patchServerBundle(updated);
    }
    // Runtime-layer sync also runs on Windows now: it discovers &
    // OAuth-verifies the 35-char GOCSPX client secret from the local
    // Antigravity binary (antigravity.exe on Windows) and syncs
    // acp_token.json; the system-store fallback reads the Windows
    // Credential Manager instead of the macOS Keychain.
    if (updated.includes('"antigravity-acp", "acp_token.json"')) {
      updated = patchRuntimeLayerBundle(updated);
    }""",
)

assert s != orig
P.write_text(s, encoding="utf-8")
print("patched OK, bytes:", len(s))
