import assert from "node:assert/strict";
import fs from "node:fs";
import os from "node:os";
import path from "node:path";
import vm from "node:vm";
import { fileURLToPath } from "node:url";

const root = path.resolve(path.dirname(fileURLToPath(import.meta.url)), "..");
const source = fs.readFileSync(path.join(root, "scripts", "magpie-balance-server.mjs"), "utf8");
const home = fs.mkdtempSync(path.join(os.tmpdir(), "t3-magpie-balances-"));
const dir = path.join(home, ".magpie");
fs.mkdirSync(dir);

function read() {
  const context = { process, result: null };
  vm.runInNewContext(`${source}\nresult = __t3ReadMagpieBalances(${JSON.stringify(home)});`, context);
  return JSON.parse(JSON.stringify(context.result));
}

assert.deepEqual(read(), { available: false, items: [] });
fs.writeFileSync(path.join(dir, "quotas.json"), JSON.stringify({
  "plugin:newapi-wallet/site#1": {
    at: "2026-12-25T12:00:00Z",
    quota: { provider: "plugin:newapi-wallet", name: "New API 钱包", user: "https://relay.example#1", balance: "$12.34", token: "must-not-leak" },
  },
  "claude/user@example.com": {
    quota: { provider: "claude", name: "Claude", user: "user@example.com", windows: [] },
  },
  "deepseek/key": {
    quota: { provider: "deepseek", name: "DeepSeek", balance: "¥8.00" },
  },
}));
const result = read();
assert.equal(result.available, true);
assert.equal(result.items.length, 2);
assert.equal(result.items[0].balance, "¥8.00");
assert.equal(result.items[1].balance, "$12.34");
assert.equal(result.items[1].checkedAt, "2026-12-25T12:00:00Z");
assert.equal(JSON.stringify(result).includes("must-not-leak"), false);
fs.writeFileSync(path.join(dir, "quotas.json"), "{bad json");
assert.throws(read, /Magpie 余额快照读取失败/);
fs.rmSync(home, { recursive: true, force: true });
console.log("Magpie balance reader checks passed");
