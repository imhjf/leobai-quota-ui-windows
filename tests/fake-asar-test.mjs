#!/usr/bin/env node
/**
 * Fake-ASAR verification for the Windows UI-only port.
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
 *     cacheCleanerAvailable:false
 *   - Limits bundle: 11rem grid -> 8.5rem, text-3xl -> text-xl
 *   - server bundle: custom_api IS injected, but __t3SnapshotAgyOAuth,
 *     __t3_cache_scan and SSH_CONNECTION are NOT (macOS §2/§3 skipped)
 *   - runtime bundle: unchanged, no __t3SyncAgyQuotaAuthV2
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
};

function runPatcher(args) {
  return execFileSync("node", [PATCHER, ...args], { encoding: "utf8" });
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
check("index.html injected once", (winIndex.match(/T3_QUOTA_UI_START/g) || []).length === 1);
check("index.html has cacheCleanerAvailable:false", winIndex.includes("cacheCleanerAvailable: false"));
check("index.html still has </head> after block", winIndex.includes("</head>"));
check("limits: 11rem grid gone, 8.5rem present",
  !winLimits.includes("grid-cols-[11rem_minmax(0,1fr)]") && winLimits.includes("grid-cols-[8.5rem_minmax(0,1fr)]"));
check("limits: text-3xl -> text-xl",
  !winLimits.includes("text-3xl font-semibold") && winLimits.includes("text-xl font-semibold"));
check("server: custom_api injected", winServer.includes('id: "custom_api"'));
check("server: no Antigravity snapshot (§2 skipped)", !winServer.includes("__t3SnapshotAgyOAuth"));
check("server: no cache routes (§3 skipped)", !winServer.includes("__t3_cache_scan"));
check("server: no SSH_CONNECTION injected", !winServer.includes("SSH_CONNECTION"));
check("runtime: unchanged, no secret sync", !winRuntime.includes("__t3SyncAgyQuotaAuthV2"));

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
check("mac runtime: secret sync present", macRuntime.includes("__t3SyncAgyQuotaAuthV2"));
check("mac index: cacheCleanerAvailable true", macIndex.includes("cacheCleanerAvailable: true"));
const expectedHash = crypto.createHash("sha256").update(mac.headerStr).digest("hex");
const plistAfter = fs.readFileSync(macPlist, "utf8");
check("mac plist hash updated to sha256(new header)", plistAfter.includes(expectedHash) && !plistAfter.includes(dummyHash));

console.log(failures === 0 ? "\nALL CHECKS PASSED" : `\n${failures} CHECK(S) FAILED`);
process.exit(failures === 0 ? 0 : 1);
