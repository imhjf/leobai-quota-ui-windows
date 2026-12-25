function __t3ReadMagpieBalances(home) {
  const fs = process.getBuiltinModule("node:fs");
  const path = process.getBuiltinModule("node:path");
  const file = path.join(home, ".magpie", "quotas.json");
  let saved;
  try {
    saved = JSON.parse(fs.readFileSync(file, "utf8"));
  } catch (error) {
    if (error?.code === "ENOENT") return { available: false, items: [] };
    throw new Error("Magpie 余额快照读取失败");
  }
  const items = [];
  for (const [key, entry] of Object.entries(saved || {})) {
    const quota = entry?.quota;
    if (!quota || typeof quota.balance !== "string" || !quota.balance.trim()) continue;
    const provider = String(quota.provider || key.split("/")[0] || "API");
    items.push({
      id: key,
      provider,
      name: String(quota.name || provider.replace(/^plugin:/, "")),
      user: String(quota.user || ""),
      balance: quota.balance.trim(),
      checkedAt: entry.at || quota.asOf || null,
    });
  }
  items.sort((a, b) => a.name.localeCompare(b.name) || a.user.localeCompare(b.user));
  return { available: true, items };
}
