# T3 Code Quota UI — Windows UI-only port

基于 [Leobai03/t3code-quota-ui](https://github.com/Leobai03/t3code-quota-ui) v1.4.3（HEAD `2eaab54`，2026-11-23）的 Windows 移植版，**只做界面部分**。上游原版是 macOS 专属（`install.sh`、`.app` 包、`Info.plist`、`codesign`、macOS 钥匙串），这个移植版让它能在 Windows 版 T3 Code 上跑。

上游项目与致谢：T3 Code 官方 [pingdotgg/t3code](https://github.com/pingdotgg/t3code)（MIT）、nanami-0713/t3code（MIT）、T3 Stardust [zds-xiaoxin/xiaoxin-t3code](https://github.com/zds-xiaoxin/xiaoxin-t3code)（MIT）。本移植版同样 MIT，见 `LICENSE`。

同款深挖报告（上游改了什么）：`~/workspace/leobai-quota-ui-research/RESEARCH.md`。

## 能装什么（UI 部分，全在）

- Limits 双列紧凑网格 + 多账号左右并排（Antigravity 1 / 2 对照）
- ¥/$ 与中/EN 一键切换（Usage 工具栏，实时生效）
- 顶栏额度胶囊（剩 % + 重置倒计时，点击跳 Usage → Limits）
- 模型选择器里的 `剩 X%` 徽章、燃尽预测（约 X 后触顶 / 重置前够用）
- Stardust V18 流体星舰推理滑块 + Composer V9 样式、预览图钉批注
- 自定义 Claude API 端点在 Limits 里可见（`custom_api` 合成窗口）

## 故意没装的（macOS 专属，超出本次范围）

- **双 Antigravity 账号隔离**：上游用 macOS 钥匙串（`security find-generic-password`）+ 从本地 Antigravity 二进制里抠 35 位 `GOCSPX-` secret 再去 Google 换 token。Windows 没有对应实现，本移植版在 Windows 模式下整段跳过，`patchRuntimeLayerBundle` 也不跑。双号在 Windows 上还是上游默认行为（可能串号），别指望这个补丁解决。
- **磁盘缓存清理**：上游扫 `~/Library/Caches`、`~/Library/Application Support` 并加了两条服务端路由。Windows 模式下路由不注入，Usage 工具栏里的 🧹 缓存按钮也不出现（运行时 flag `cacheCleanerAvailable: false` 控制）。

## 前置条件

1. Windows 版 T3 Code 已装好并能正常打开。没装过先装：
   `winget install T3Tools.T3Code`（或 `scoop install extras/t3code`，或 `npx t3@latest` 先试）。
2. Node.js（建议 ≥18）。没有也行，安装器会退回用 T3 自带的 Electron 当 Node 跑（`ELECTRON_RUN_AS_NODE=1`）。
3. PowerShell 5.1+（Windows 自带）。

## 安装

把整个 `leobai-quota-ui-windows` 文件夹拷到 Windows 电脑上，在文件夹里开 PowerShell：

```powershell
# 先看一遍会改什么，不写盘（仍会先关 T3、从备份还原干净底）
powershell -ExecutionPolicy Bypass -File .\install.ps1 -DryRun

# 正式安装
powershell -ExecutionPolicy Bypass -File .\install.ps1

# 英文界面 + 装完自动重开 T3
powershell -ExecutionPolicy Bypass -File .\install.ps1 -Lang en -Relaunch

# 指定安装位置（winget 默认在 %LOCALAPPDATA%\Programs\T3 Code，安装器会自己找）
powershell -ExecutionPolicy Bypass -File .\install.ps1 -App "C:\Program Files\T3 Code"
```

安装器做的事：关掉正在跑的 T3（否则 `app.asar` 被锁住写不了）→ 把原版 `app.asar` 备份到 `%USERPROFILE%\.t3\quota-ui-backups\<应用名>\app.asar.orig`（同版本重装会先从备份还原干净底再打补丁，保证幂等）→ 跑 `scripts\patch-asar.mjs --platform win32` → 清 `resources\server-compile-cache`。

装完打开 T3，进 Usage / Limits 看：双列网格、顶栏胶囊、燃尽预测都在，就说明成了。安装器打完会打印 `Modified bundle entries`，正常应该是 3 条以上（`index-head`、`client-ui`、`server-runtime`）；如果是 0，说明当前 T3 版本的 bundle 文本变了、锚点没命中，补丁没生效但也没破坏东西，先别重跑，把输出贴回来再查。

## 回滚

```powershell
powershell -ExecutionPolicy Bypass -File .\uninstall.ps1
```

从备份把原版 `app.asar` 拷回去，删掉备份目录。T3 官方一更新也会把补丁覆盖掉，更新后想继续用就重跑一遍 `install.ps1`（它会按新版本号重新备份）。

## 文件清单

| 文件 | 说明 |
|---|---|
| `install.ps1` | Windows 安装器（找 T3、备份、跑补丁、清缓存、可重开） |
| `uninstall.ps1` | 回滚：从备份还原原版 `app.asar` |
| `scripts/patch-asar.mjs` | 移植后的补丁器（改动见 `PORTING.md`） |
| `scripts/stardust/v18-starship-scenes.js`、`v9-stardust.css` | 上游原样复制，跨平台的 JS/CSS，未改 |
| `scripts/apply-source-patches.mjs` | 上游原样保留，仅 v1.1.0 快照，`install.ps1` 不用它（没有 `--build-full`） |
| `install.sh`、`uninstall.sh` | 上游 macOS 原版，保留作对照，Windows 上不用 |
| `tests/fake-asar-test.mjs` | 假 ASAR 验证（见下） |
| `tools/port_patch.py` | 当时用来改 `patch-asar.mjs` 的脚本，可复现全部改动 |
| `PORTING.md` | 逐项改动清单 |

## 在这里验过什么、没验过什么（说实话）

**验过（本机 Linux，2026-11-23）：**

- `node --check scripts/patch-asar.mjs` 通过。
- `tests/fake-asar-test.mjs`：`node tests/fake-asar-test.mjs`，19 项全过。它用最小假 ASAR（只含补丁要找的锚点字符串）搭了 Windows 和 macOS 两种布局，验证了：`--dry-run` 不写盘；Windows 模式下 index 注入一次、Limits 网格 11rem→8.5rem、text-3xl→text-xl、`custom_api` 进去了而 `__t3SnapshotAgyOAuth` / `__t3_cache_scan` / `SSH_CONNECTION` / `__t3SyncAgyQuotaAuthV2` 都没进去、缓存按钮 flag 为 false；重跑一次 0 改动、文件字节不变；macOS 模式下上述 mac 功能全部保留且 plist hash 正确更新。
- 测试还抓到一个真 bug 并已修掉：第一版把 `cacheCleanerAvailable` 写成了模板字面量里的裸 `opts.…`，在浏览器里 `opts` 是 undefined，会让整个注入运行时报错；已改成打补丁时就把 `true`/`false` 字面量插进去。

**没验过（需要你的 Windows 真机）：**

- `install.ps1` / `uninstall.ps1` 的 PowerShell 语法：这台 Linux 虚拟机上没有 PowerShell，没法跑。第一次跑建议先加 `-DryRun`，有报错把报错贴回来。
- 真实 Windows 版 T3：补丁锚点是按上游某一版 bundle 文本写的，T3 更新后锚点可能失效（表现为 `Modified bundle entries: 0`），也可能部分命中。
- **最大的未知数：Electron ASAR 完整性校验。** macOS 上校验 hash 存在 `Info.plist` 里，补丁器会更新它；Windows 没有 plist，校验（如果 T3 的 Windows 构建开了这个 fuse）存在别处。补丁器已重算了 ASAR 头里每个文件的 SHA-256，但如果 Windows 构建还校验整个包的外部 hash，改完 T3 可能拒绝启动。真遇到启动失败就跑 `uninstall.ps1` 还原，然后把现象告诉我，再想别的办法（比如走源码编译路线）。
- 真实界面效果：假 ASAR 只验证了代码路径，没跑过 T3 的界面。装完请在 Limits 页看一眼双列和胶囊是否正常，有截图最好。

## 已知限制

- T3 每次官方更新都会覆盖补丁，需重装。
- 补丁靠 bundle 里的字符串锚点定位，上游一改 bundle 文本就可能静默失效（安装器只打印改了几条，不校验“该改的 9 个是不是全改了”，这是上游原版就有的毛病）。
- Windows 上双 Antigravity 账号隔离、磁盘缓存清理均未移植（见上）。
- `apply-source-patches.mjs` 是 v1.1.0 的旧快照，不含 v1.2.0 之后的顶栏胶囊、燃尽预测、V18/V9，别拿它当源码版的 v1.4.3 用。
