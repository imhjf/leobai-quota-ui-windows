#!/usr/bin/env node
/**
 * Fake-ASAR verification for the Windows port.
 *
 * Builds two minimal fake T3 installs in /tmp (never touches a real T3):
 *   /tmp/fake-t3-win/T3 Code/resources/app.asar   (Windows layout)
 *   /tmp/fake-t3-mac/T3 Code.app/Contents/{Resources/app.asar, Info.plist}
 * Each asar holds only the files the patcher looks for, with the exact
 * anchor strings the real bundles contain, so the patch functions run
 * their real code paths.
 *
 * Asserts (Windows run):
 *   - index.html gets the T3_QUOTA_UI_START block, exactly once, with
 *     cacheCleanerAvailable:true (routes now exist on Windows)
 *   - Limits bundle: 11rem grid -> 8.5rem, text-3xl -> text-xl
 *   - server bundle: custom_api IS injected, AND §2 (§2 snapshot +
 *     Windows Credential Manager read via CredReadW / cmdkey) and §3
 *     (cache routes with %LOCALAPPDATA% / %APPDATA% paths) ARE present
 *   - runtime bundle: __t3SyncAgyQuotaAuthV2 IS present, with the
 *     antigravity.exe binary match and the win32 credential branch
 *   - the injected Windows credential helper and the §3 block are
 *     syntactically valid (node --check on the extracted regions)
 *   - --dry-run writes nothing; a second run is idempotent
 * Asserts (macOS run, same fake files):
 *   - server bundle DOES get __t3SnapshotAgyOAuth + __t3_cache_scan,
 *     runtime bundle DOES get __t3SyncAgyQuotaAuthV2, and the plist
 *     ElectronAsarIntegrity hash is updated to sha256(new header).
 *
 * Usage: node tests/fake-asar-test.mjs
 * Exit code 0 = all checks passed.
 */
import * as fs from "node:fs";
import * as path from "node:path";
import * as crypto from "node:crypto";
import { execFileSync } from "node:child_process";
import { fileURLToPath } from "node:url";

const ROOT = path.resolve(path.dirname(fileURLToPath(import.meta.url)), "..");
const PATCHER = path.join(ROOT, "scripts", "patch-asar.mjs");
const TMP = "/tmp/fake-t3-test";

let failures = 0;
function check(name, cond, extra = "") {
  console.log(`${cond ? "  PASS" : "  FAIL"} ${name}${cond ? "" : "  " + extra}`);
  if (!cond) failures += 1;
}

// ---- minimal ASAR builder (same pickle layout the patcher reads/writes) ---
const BLOCK = 4 * 1024 * 1024;
function integrity(buf) {
  const blocks = [];
  for (let i = 0; i < buf.length; i += BLOCK) {
    blocks.push(crypto.createHash("sha256").update(buf.subarray(i, i + BLOCK)).digest("hex"));
  }
  return { algorithm: "SHA256", hash: crypto.createHash("sha256").update(buf).digest("hex"), blockSize: BLOCK, blocks };
}
function buildAsar(files) {
  // files: { "a/b/c.js": "text", ... } — insertion order = data order.
  const header = { files: {} };
  let offset = 0;
  const chunks = [];
  for (const [rel, text] of Object.entries(files)) {
    const buf = Buffer.from(text, "utf8");
    const parts = rel.split("/");
    let node = header;
    for (let i = 0; i < parts.length - 1; i += 1) {
      node.files[parts[i]] ??= { files: {} };
      node = node.files[parts[i]];
    }
    node.files[parts.at(-1)] = { size: buf.length, offset: String(offset), integrity: integrity(buf) };
    chunks.push(buf);
    offset += buf.length;
  }
  const headerStr = JSON.stringify(header);
  const headerBuf = Buffer.from(headerStr, "utf8");
  const aligned = Math.ceil(headerBuf.length / 4) * 4;
  const pickle = Buffer.alloc(16);
  pickle.writeUInt32LE(4, 0);
  pickle.writeUInt32LE(aligned + 8, 4);
  pickle.writeUInt32LE(aligned + 4, 8);
  pickle.writeUInt32LE(headerBuf.length, 12);
  return Buffer.concat([pickle, headerBuf, Buffer.alloc(aligned - headerBuf.length), ...chunks]);
}
function readAsar(asarPath) {
  const buf = fs.readFileSync(asarPath);
  const pickleSize = buf.readUInt32LE(4);
  const strSize = buf.readUInt32LE(12);
  const dataOffset = 8 + pickleSize;
  const header = JSON.parse(buf.subarray(16, 16 + strSize).toString("utf8"));
  const out = {};
  (function walk(node, prefix) {
    for (const [name, child] of Object.entries(node.files || {})) {
      const rel = prefix ? `${prefix}/${name}` : name;
      if (child.files) walk(child, rel);
      else out[rel] = buf.subarray(dataOffset + Number(child.offset), dataOffset + Number(child.offset) + child.size).toString("utf8");
    }
  })(header, "");
  return { header, headerStr: buf.subarray(16, 16 + strSize).toString("utf8"), files: out };
}

// ---- fake bundle contents (exact anchors from the real T3 bundles) --------
const FAKE_FILES = {
  "apps/server/dist/client/index.html":
    "<html><head><title>T3</title></head><body>hi</body></html>",
  "apps/server/dist/client/assets/limits-abc123.js":
    'const a = "No provider on the selected environments reports subscription limits";\n' +
    'const b = "text-3xl font-semibold text-foreground tabular-nums";\n' +
    'const c = "grid items-center gap-x-6 gap-y-3 rounded-lg border border-border/60 p-4 md:grid-cols-[11rem_minmax(0,1fr)]";\n' +
    'const d = "flex flex-col gap-8";\n',
  "apps/server/dist/client/assets/format-xyz.js":
    'throw new Error("malformed or inconsistent usage record");\n' +
    'const f = { minimumFractionDigits:2,maximumFractionDigits:2 };\n',
  "apps/server/dist/server.mjs":
    'const customApiEndpoint = "https://api.example.com";\n' +
    'const usageLimits = {};\n' +
    'const x = { usageLimits: resetCredits ? { ...usageLimits, resetCredits } : usageLimits };\n' +
    'const AGY_ACP_FORCE_FILE_STORAGE = "1";\n' +
    'const authFlow = yield* makeAntigravityAuth({\n' +
    '\t\t\tinstanceId,\n' +
    '\t\t\tmakeRuntime: makeDisposableRuntime,\n' +
    '\t\t\tonAuthenticated: (started, runtime) => suspend(() => provider.onSignedIn).pipe(andThen(publishCatalog(started, runtime))),\n' +
    '\t\t\tonSignedOut: suspend(() => provider.onSignedOut),\n' +
    'const layerAssetRoute = {};\n' +
    'const suffix = url.value.pathname.slice(`${ASSET_ROUTE_PREFIX}/`.length);\n',
  "apps/server/dist/runtime.mjs":
    'const tokenPath = path.join(input.profileDirectory, "antigravity-acp", "acp_token.json");\n' +
    'const startedGeneration = generation;\n',
  "apps/server/dist/modern.mjs":
    'const Hk=`/api/assets`;const route=function*(){let e=yield*a4,t=Gb(e);let n=t.value.pathname.slice(`${Hk}/`.length),r=n.indexOf(`/`);return k4(`Not Found`,{status:404})};',
};

function runPatcher(args) {
  return execFileSync("node", [PATCHER, ...args], { encoding: "utf8" });
}

// Extract an injected region from a patched bundle and syntax-check it as
// a standalone .mjs file (wraps it so top-level `return` and bundle
// variables resolve). Catches template-escaping bugs in the patcher.
function checkSyntax(name, code) {
  const tmpFile = path.join(TMP, "syntax-check.mjs");
  fs.writeFileSync(tmpFile, code);
  try {
    execFileSync("node", ["--check", tmpFile], { encoding: "utf8" });
    check(name, true);
  } catch (e) {
    check(name, false, String(e.stdout || e.stderr || e.message).slice(0, 400));
  }
}
function syntaxCheckWinCredHelper(patchedServer) {
  const start = patchedServer.indexOf("const __t3DecodeWinCred");
  const end = patchedServer.indexOf("const __t3SnapshotAgyOAuth");
  if (start < 0 || end < 0 || end <= start) { check("wincred helper extractable", false); return; }
  const code = patchedServer.slice(start, end);
  checkSyntax("wincred helper parses (node --check)", code);
}
function syntaxCheckCacheBlock(patchedServer) {
  const start = patchedServer.indexOf('if (suffix === "__t3_cache_scan"');
  const endMarker = 'return text$4(JSON.stringify({ freedBytes, removedFiles, items }), { status: 200, headers: { "content-type": "application/json; charset=utf-8", "cache-control": "no-store" } });';
  const end = patchedServer.indexOf(endMarker);
  if (start < 0 || end < 0) { check("cache block extractable", false); return; }
  const inner = patchedServer.slice(start, end + endMarker.length) + "\n\t}"; // close the if (suffix === ...) block
  // The extracted block declares __fs/__p/__os itself via
  // process.getBuiltinModule; only stub what it reads from outside.
  const code = "const text$4 = (s) => s;\n" +
    "const url = { value: { pathname: '/x', searchParams: new Map([['confirm', '0']]) } };\n" +
    "const suffix = '__t3_cache_scan';\n" +
    "function __check() {\n" + inner + "\n}\n";
  checkSyntax("cache routes block parses (node --check)", code);
}
function syntaxCheckRuntimeSync(patchedRuntime) {
  const start = patchedRuntime.indexOf("const __t3DecodeWinCred");
  const endMarker = "__t3SyncAgyQuotaAuthV2();";
  const end = patchedRuntime.lastIndexOf(endMarker);
  if (start < 0 || end < 0) { check("runtime sync extractable", false); return; }
  const inner = patchedRuntime.slice(start, end + endMarker.length);
  const code = "const input = { profileDirectory: '/home/u/.t3/userdata/providers/antigravity/abc' };\n" +
    "const tokenPath = '/home/u/.t3/userdata/providers/antigravity/abc/antigravity-acp/acp_token.json';\n" +
    "const generation = 0;\n" +
    "function __check() {\n" + inner + "\n}\n";
  checkSyntax("runtime sync block parses (node --check)", code);
}

fs.rmSync(TMP, { recursive: true, force: true });

// ---- Windows layout --------------------------------------------------------
const winDir = path.join(TMP, "fake-t3-win", "T3 Code");
const winAsar = path.join(winDir, "resources", "app.asar");
fs.mkdirSync(path.dirname(winAsar), { recursive: true });
fs.writeFileSync(winAsar, buildAsar(FAKE_FILES));
const winBefore = fs.readFileSync(winAsar);

console.log("== Windows layout: --dry-run writes nothing ==");
runPatcher(["--app", winDir, "--lang", "zh", "--platform", "win32", "--dry-run"]);
check("dry-run leaves app.asar byte-identical", fs.readFileSync(winAsar).equals(winBefore));

console.log("== Windows layout: real patch ==");
const winOut = runPatcher(["--app", winDir, "--lang", "zh", "--platform", "win32"]);
console.log(winOut);
const win = readAsar(winAsar);
const winIndex = win.files["apps/server/dist/client/index.html"];
const winLimits = win.files["apps/server/dist/client/assets/limits-abc123.js"];
const winServer = win.files["apps/server/dist/server.mjs"];
const winRuntime = win.files["apps/server/dist/runtime.mjs"];
const winModern = win.files["apps/server/dist/modern.mjs"];
check("index.html injected once", (winIndex.match(/T3_QUOTA_UI_START/g) || []).length === 1);
check("index.html has cacheCleanerAvailable:true", winIndex.includes("cacheCleanerAvailable: true"));
check("index.html has Magpie wallet panel", winIndex.includes("t3-magpie-balances") && winIndex.includes("API Wallet Balances · Magpie"));
check("index.html still has </head> after block", winIndex.includes("</head>"));
check("limits: 11rem grid gone, 8.5rem present",
  !winLimits.includes("grid-cols-[11rem_minmax(0,1fr)]") && winLimits.includes("grid-cols-[8.5rem_minmax(0,1fr)]"));
check("limits: text-3xl -> text-xl",
  !winLimits.includes("text-3xl font-semibold") && winLimits.includes("text-xl font-semibold"));
check("server: custom_api injected", winServer.includes('id: "custom_api"'));
check("server: Magpie balance route present", winServer.includes('suffix === "__t3_magpie_balances"') && winServer.includes("__t3ReadMagpieBalances"));
check("server: current Nightly Magpie balance route present", winModern.includes('n === "__t3_magpie_balances"') && winModern.includes("return k4(JSON.stringify(__t3ReadMagpieBalances"));
checkSyntax("current Nightly server bundle parses (node --check)", winModern);
check("server: Antigravity snapshot (§2) present", winServer.includes("__t3SnapshotAgyOAuth"));
check("server: cache routes (§3) present", winServer.includes("__t3_cache_scan"));
check("server: wincred helper present", winServer.includes("__t3ReadWinCred") && winServer.includes("CredReadW") && winServer.includes("gemini:antigravity"));
check("server: wincred delete via cmdkey", winServer.includes("__t3DeleteWinCred") && winServer.includes("cmdkey"));
check("server: Windows cache paths present", winServer.includes("LOCALAPPDATA") && winServer.includes("APPDATA"));
check("runtime: secret sync present", winRuntime.includes("__t3SyncAgyQuotaAuthV2"));
check("runtime: antigravity.exe binary matched", winRuntime.includes('"antigravity.exe"'));
check("runtime: win32 credential branch present", winRuntime.includes('process.platform === "win32"') && winRuntime.includes("__t3ReadWinCred()"));
syntaxCheckWinCredHelper(winServer);
syntaxCheckCacheBlock(winServer);
syntaxCheckRuntimeSync(winRuntime);

console.log("== Windows layout: second run is idempotent ==");
const winHashBefore2nd = crypto.createHash("sha256").update(fs.readFileSync(winAsar)).digest("hex");
const winOut2 = runPatcher(["--app", winDir, "--lang", "zh", "--platform", "win32"]);
console.log(winOut2);
const win2 = readAsar(winAsar);
check("index block still exactly once after 2nd run",
  (win2.files["apps/server/dist/client/index.html"].match(/T3_QUOTA_UI_START/g) || []).length === 1);
check("2nd run changes nothing (0 entries, byte-identical asar)",
  /Modified bundle entries: 0/.test(winOut2) &&
  crypto.createHash("sha256").update(fs.readFileSync(winAsar)).digest("hex") === winHashBefore2nd);

// ---- macOS layout (same fake files; proves the gating is two-way) ---------
const macDir = path.join(TMP, "fake-t3-mac", "T3 Code.app");
const macAsar = path.join(macDir, "Contents", "Resources", "app.asar");
const macPlist = path.join(macDir, "Contents", "Info.plist");
fs.mkdirSync(path.dirname(macAsar), { recursive: true });
fs.writeFileSync(macAsar, buildAsar(FAKE_FILES));
const dummyHash = "0".repeat(64);
fs.writeFileSync(macPlist,
  `<?xml version="1.0"?><plist><dict><key>ElectronAsarIntegrity</key><dict><key>Resources/app.asar</key><dict><key>hash</key><string>${dummyHash}</string></dict></dict></dict></plist>`);

console.log("== macOS layout: --platform darwin keeps upstream behaviour ==");
const macOut = runPatcher(["--app", macDir, "--lang", "zh", "--platform", "darwin"]);
console.log(macOut);
const mac = readAsar(macAsar);
const macServer = mac.files["apps/server/dist/server.mjs"];
const macRuntime = mac.files["apps/server/dist/runtime.mjs"];
const macIndex = mac.files["apps/server/dist/client/index.html"];
check("mac server: Antigravity snapshot present", macServer.includes("__t3SnapshotAgyOAuth"));
check("mac server: cache routes present", macServer.includes("__t3_cache_scan"));
check("mac server: wincred helper present (platform-guarded, shared code)", macServer.includes("__t3ReadWinCred"));
check("mac server: macOS keychain branch kept", macServer.includes('"security"') && macServer.includes("find-generic-password"));
check("mac runtime: secret sync present", macRuntime.includes("__t3SyncAgyQuotaAuthV2"));
check("mac runtime: darwin keychain branch kept", macRuntime.includes('process.platform === "darwin"'));
check("mac index: cacheCleanerAvailable true", macIndex.includes("cacheCleanerAvailable: true"));
const expectedHash = crypto.createHash("sha256").update(mac.headerStr).digest("hex");
const plistAfter = fs.readFileSync(macPlist, "utf8");
check("mac plist hash updated to sha256(new header)", plistAfter.includes(expectedHash) && !plistAfter.includes(dummyHash));

console.log(failures === 0 ? "\nALL CHECKS PASSED" : `\n${failures} CHECK(S) FAILED`);
process.exit(failures === 0 ? 0 : 1);
