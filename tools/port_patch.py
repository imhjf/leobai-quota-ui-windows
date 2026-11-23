#!/usr/bin/env python3
"""Apply the Windows UI-only port edits to scripts/patch-asar.mjs.

Source: Leobai03/t3code-quota-ui v1.4.3 (HEAD 2eaab54, 2026-11-23).
Scope (UI only):
  KEEP  - Limits grid + multi-account split, currency/i18n, topbar pills,
          model-picker badges, burn forecast, V18 starship slider + V9
          composer, preview-pin annotations, custom_api visibility.
  DROP  - Antigravity OAuth isolation (macOS Keychain, §2 of
          patchServerBundle + all of patchRuntimeLayerBundle),
          macOS disk-cache scan/clean routes (§3) + its toolbar button.
  MAC   - macOS behaviour is preserved: pass --platform darwin (or give a
          .app bundle) and everything runs exactly as upstream.
Run from the project root:  python3 /tmp/port_patch.py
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

assert s != orig
P.write_text(s, encoding="utf-8")
print("patched OK, bytes:", len(s))
