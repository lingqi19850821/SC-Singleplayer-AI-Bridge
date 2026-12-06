# SC Singleplayer AI Bridge

[English](#english) · [简体中文](#simplified-chinese) · [繁體中文](#traditional-chinese)

> **Alpha — API & native bridge only (StarCraft 1.05 x86).** This repository provides the Python API, x86 bridge source, and build/cleanup tools. It does **not** include a GUI client or an AI model—you supply the host application that connects an agent to the API. Interfaces and behavior may still change.
>
> **Alpha 版 —— 仅提供底层接口与原生桥接源码（仅支持 StarCraft 1.05 x86）。** 本仓库包含 Python API、x86 桥接源码以及编译和卸载工具，**不包含**现成的图形界面客户端或 AI 模型，接入时需自备宿主程序。项目仍在持续开发，接口可能变动。
>
> **Alpha 版 —— 僅提供底層介面與原生橋接原始碼（僅支援 StarCraft 1.05 x86）。** 本儲存庫包含 Python API、x86 橋接原始碼以及編譯與卸載工具，**不包含**現成的圖形介面用戶端或 AI 模型，串接時需自備宿主應用程式。專案仍在持續開發，介面可能變動。

<a name="english"></a>

## English

**SC Singleplayer AI Bridge** lets external AI agents play *StarCraft* (1.05) single-player missions under the same sight and control limits as a human player. Rather than reading omniscient game memory or injecting hidden engine orders, an agent sees only the current viewport under fog of war, learns unit capabilities by inspecting the in-game HUD, selects 1–12 units on screen, and issues commands through the real command card. The default native bridge version is **v61 / ABI 27**.

```text
StarCraft 1.05 (x86) <--> Native Bridge DLL & Event Collector <--> Python API (Stage5 / ReadyRuntime / AutomaticInformation) <--> Your Host App & AI Agent
```

### Key features

- **Human-equivalent sight (`observe_view`)** — Reads only the playable viewport (excluding the HUD) under fog of war, high-ground occlusion, cloaking, and burrow detection rules. Exact HP/shields and own energy are available only when units are actually selected in the UI; unseen values remain explicitly `unknown` rather than `0` or `False`.
- **Learn by inspecting the HUD** — No preloaded unit encyclopedia. Keeping a selected unit or building visible for two seconds learns its stats, weapons, upgrades, skills, and mission build options. Active command cards also expose mineral/gas/supply/energy costs, native disabled-button reasons, and separate production vs. research option lists (`official_standard` merges learned unit capabilities across official missions; `isolated_scope` keeps each episode separate).
- **Real UI selection & command safety** — Selection, command-card buttons, targeting, production, and cargo actions run through the real UI at a ≥334 ms cadence (up to three actions per second), guarded by lossless session tokens (`*Ticket`) so stale commands never fire into a changed selection or new game. Transient HUD redraws wait up to 120 ms before returning `observation_pending` without consuming action cadence, non-queueable buttons reject `queued=True` (`queue_not_supported_on_button` / native `SC_QUEUE_NOT_SUPPORTED`), and active targeting (`pending_target`) blocks unrelated card buttons until targeted or canceled.
- **Building placement & visual grids** — Check valid build or flying-building landing spots (`build_sites`), preview placement anchors and power state (`placement_preview`), probe nearby Terran addon spots (`AddonPlacementSearch`), or read the active viewport placement grid (`Stage5.placement_grid(ticket)`) and render it as a PNG (`scapi.placement_grid_image.placement_raster(grid)`).
- **Automatic battlefield & event stream** — `AutomaticInformation` pushes snapshots, incremental patches, live 16×16 px viewport terrain, remembered buildings/terrain, unlocked in-game `Tips`, HUD error messages, vespene-depletion notices, minimap contacts, and off-screen under-attack alerts (`offscreen=True`, giving minimap location without revealing unseen attackers) through a crash-safe three-step delivery queue (`DeliveryOutbox`).
- **Role-separated agent notebooks** — AI agent roles (`interaction`, `tactics`, `operator`) can maintain and revise their own `episode` and `global` experience notes (`ExperienceStore`), kept strictly separate from API-verified game facts, with an offline CLI (`tools/role_experience_cli.py`).
- **Offline TinyCC build & clean unload** — Compiles locally with 32-bit TinyCC and supports verified, non-destructive hook and IAT restoration (`fully_withdrawn=True`) when a session ends.

Read the [full trilingual feature overview](docs/FEATURES.md#english) for details.

### Let an AI help you integrate it

If you are unfamiliar with the setup or host wiring, ask your AI coding assistant to read **[AI_INTEGRATION_GUIDE.md](docs/AI_INTEGRATION_GUIDE.md)** first. That English operational guide is written specifically for AI agents and walks through environment checks, building, host integration, API calls, automatic information delivery, and clean shutdown.

### Requirements and build

- **OS & Python:** Windows with **64-bit Python 3.12** (uses the Python standard library only).
- **Compiler:** A local **32-bit x86 TinyCC (`tcc.exe`)** installation with its accompanying headers and libraries.
- **Game target:** **StarCraft 1.05 x86** installed at the allowlisted path `D:/Starcraft/starcraft.exe`.

Run from the repository root, replacing `<ABSOLUTE_PATH_TO_32_BIT_TCC>` with the absolute path to your 32-bit `tcc.exe`:

```powershell
python tools/build_native.py --tcc "<ABSOLUTE_PATH_TO_32_BIT_TCC>"
```

This produces `build/stage5/scapi_stage5_v61_gas_depletion.dll`, the byte-identical `build/stage5/scapi_stage5_v61_next_episode.dll`, and their matching loaders `build/stage5/stage5_loader_v61_gas_depletion.exe` and `build/stage5/stage5_loader_v61_next_episode.exe`. To prevent accidental overwrites of loaded binaries, the build stops if any target file already exists (use `--output-dir` for an isolated test build; default host path checks still expect `build/stage5/`).

Passing `--visible-phase-diagnostic` builds an optional **v50 / ABI 28** diagnostic image instead. Note that `tools/session_native_cleanup.py` verifies `fully_withdrawn=True` for **v61 / ABI 27** (and recognized prior `v49` and `v51`–`v60` builds), not the `v50` diagnostic candidate.

### API entrypoints & documentation

```python
from scapi import Stage5, SelectionTicket, ButtonTicket, TargetTicket
from scapi.events import EventLog
from scapi.lifecycle import Lifecycle
from scapi.player_runtime import ReadyRuntime
from scapi.automatic_information import AutomaticInformation, DeliveryOutbox
```

Constructing `Stage5(pid, ...)` attaches to a running game process whose native bridge has already been installed and verified by your host, initializes local knowledge databases as configured, and starts a background watcher that restores the Windows system cursor when the game exits.

- [Trilingual feature overview](docs/FEATURES.md#english) — What the API sees, learns, and controls
- [API integration guide](docs/API.md) — Architecture layers, session handshake, action status codes, and host duties
- [Python interface reference](docs/API_REFERENCE.md) — Module index, constructors, and method signatures
- [AI integration guide](docs/AI_INTEGRATION_GUIDE.md) — End-to-end setup and runtime spec written for AI coding agents
- [Third-party sources and licenses](NOTICE.md) — Attribution and licensing details

### Acknowledgments

- **BWAPI** — upstream StarCraft technical reference, especially terrain/placement and VF4 flag semantics; see [NOTICE.md](NOTICE.md).
- [lingqi19850821](https://github.com/lingqi19850821) provided the concept, requirements, and product direction. The following models wrote all original project code under the developer’s guidance.
  - **GPT-6 Astra and GPT-6.1 Sol** — initial API design, core implementation, and standalone repository extraction.
  - **Gemini 4 Neon and Gemini 4 Carbon** — ongoing architecture stewardship, API feature evolution, and end-to-end engineering.
  - **GPT-6.2 Astra** — contributed to subsequent development and maintenance, including building placement previews, battlefield alerts, and improvements to agent coordination.
  - **DeepSeek V4.1 Flash** — subagent collaboration for source audits, bounded implementation, and documentation.

### License

Project-authored code is licensed under [GNU AGPL-3.0-only](LICENSE). Third-party material retains its original copyright, license, and conditions; see [NOTICE.md](NOTICE.md). This license grants no rights to the *StarCraft* game, assets, or trademarks.

[English](#english) · [简体中文](#simplified-chinese) · [繁體中文](#traditional-chinese)

---

<a name="simplified-chinese"></a>

## 简体中文

**SC Singleplayer AI Bridge** 是一套让外部 AI 像真实人类玩家一样游玩《星际争霸》（1.05）单人战役的 Python 接口与 x86 原生桥接库。它不提供全图内存透视或绕过界面的隐藏指令——AI 只能看到当前镜头内受战争迷雾、高地遮挡、隐形与潜地规则限制的画面，需要在屏幕上实际选中 1–12 个单位、停留查看 HUD 面板来学习兵种信息，并通过真实的命令卡下达操作。当前默认原生桥接版本为 **v61 / ABI 27**。

```text
StarCraft 1.05 (x86) <--> 原生桥接 DLL 与事件采集器 <--> Python 接口 (Stage5 / ReadyRuntime / AutomaticInformation) <--> 你的宿主程序与 AI
```

### 核心特性

- **与人类一致的视野边界（`observe_view`）** —— 只读取当前镜头内的可操作游戏区域（不含底部 HUD），严格遵守战争迷雾、地形遮挡、隐形与反隐规则。单位的精确生命值、护盾值与己方能量只有在界面中真实选中后才会提供；未探明的数据保持为 `unknown`，不会伪装成 `0` 或 `False`。
- **从 HUD 面板渐进学习** —— 不内置全知单位百科。在界面上选中单位或建筑并保持可见满 2 秒，即可学习其可见属性、武器、升级等级、技能与本关可造列表；当前命令卡还会给出按钮的矿物/瓦斯/人口/能量消耗、原生禁用提示文本，并区分生产与研究选项（`official_standard` 模式可跨官方战役关卡复用已学到的单位能力，`isolated_scope` 模式则严格限制在单局内）。
- **走真实界面的安全操作** —— 框选/点选、点击命令卡按钮、指定目标、建筑生产与运输机装卸均通过真实 UI 执行，共享不低于 334 ms 的操作间隔（每秒最多 3 次），并通过无损会话凭证（`*Ticket`）绑定进程与面板状态，防止过期指令误发。HUD 瞬时重绘时最多等待 120 ms 再返回 `observation_pending`（不扣减操作冷却）；对不支持排队的按钮传 `queued=True` 会明确拒绝（公开层 `queue_not_supported_on_button` / 原生码 `SC_QUEUE_NOT_SUPPORTED`）；处于待点目标状态（`pending_target`）时会拦截无关命令卡按钮，直至完成点选或确认取消。
- **建筑选址与可视化网格** —— 支持查询当前可建造点与人族飞行建筑降落点（`build_sites`）、预览建筑锚点与水晶供电状态（`placement_preview`）、自动探测人族附属建筑位置（`AddonPlacementSearch`），还可通过 `Stage5.placement_grid(ticket)` 读取当前视野的建造网格，并用 `scapi.placement_grid_image.placement_raster(grid)` 渲染成 PNG 图像供多模态模型查看。
- **战况与事件自动推送** —— `AutomaticInformation` 通过带崩溃恢复能力的三段式待投递队列（`DeliveryOutbox`），自动推送状态快照、增量补丁、16×16 像素实时视野地形、已探明建筑/地形记忆、按观察解锁的原版 `Tips`、界面报错文本、瓦斯矿枯竭提醒、小地图接触以及屏幕外己方受击警报（带 `offscreen=True` 与小地图位置，但不会泄露未看见的攻击者信息）。
- **按 AI 角色隔离的经验笔记** —— 不同职责的 AI 角色（`interaction`、`tactics`、`operator`）可各自维护可修订的单局（`episode`）与跨局（`global`）经验笔记（`ExperienceStore`），与 API 核实的客观游戏事实严格分开存储，并配有离线维护脚本 `tools/role_experience_cli.py`。
- **离线编译与无损卸载还原** —— 使用本地 32 位 TinyCC 离线编译，对局或会话结束时支持安全卸载并逐项核验钩子与 IAT 还原（`fully_withdrawn=True`），不破坏原游戏进程。

更多细节请参阅[三语功能总览](docs/FEATURES.md#simplified-chinese)。

### 让 AI 帮你接入

如果你不熟悉环境配置或宿主开发，可以直接让你的 AI 编程助手先阅读 **[AI_INTEGRATION_GUIDE.md](docs/AI_INTEGRATION_GUIDE.md)**。这是一份专门写给 AI 助手阅读执行的英文实操规范，涵盖了环境检查、编译、注入、宿主接入、接口调用、自动信息投递与安全停机全流程。

### 环境与构建

- **系统与 Python**：Windows 系统，安装 **64 位 Python 3.12**（仅用 Python 标准库，无需安装第三方包）。
- **编译器**：本地已准备好的 **32 位 x86 TinyCC（`tcc.exe`）** 及其自带头文件与库。
- **目标游戏**：安装在白名单固定路径 `D:/Starcraft/starcraft.exe` 的 **StarCraft 1.05 x86**。

在仓库根目录执行以下命令（将 `<ABSOLUTE_PATH_TO_32_BIT_TCC>` 替换为本机 32 位 `tcc.exe` 的实际绝对路径）：

```powershell
python tools/build_native.py --tcc "<ABSOLUTE_PATH_TO_32_BIT_TCC>"
```

编译完成后会生成 `build/stage5/scapi_stage5_v61_gas_depletion.dll`、字节完全一致的 `build/stage5/scapi_stage5_v61_next_episode.dll`，以及配套加载器 `build/stage5/stage5_loader_v61_gas_depletion.exe` 和 `build/stage5/stage5_loader_v61_next_episode.exe`。为防止覆盖正在驻留的镜像，若目标目录中已存在同名文件，构建会直接停止（可用 `--output-dir` 指定新目录做隔离编译；宿主默认路径检查仍以 `build/stage5/` 为准）。

附加 `--visible-phase-diagnostic` 参数可编译可选的 **v50 / ABI 28** 诊断版本。注意：`tools/session_native_cleanup.py` 的卸载还原核验支持 **v61 / ABI 27**（以及旧版 `v49`、`v51`–`v60`），不包含 `v50` 诊断构建。

### API 入口与文档导航

```python
from scapi import Stage5, SelectionTicket, ButtonTicket, TargetTicket
from scapi.events import EventLog
from scapi.lifecycle import Lifecycle
from scapi.player_runtime import ReadyRuntime
from scapi.automatic_information import AutomaticInformation, DeliveryOutbox
```

当宿主程序安装并校验好原生桥接后，即可通过 `Stage5(pid, ...)` 连接游戏进程。初始化时会按配置创建本地知识库，并启动后台监听，在游戏退出后自动重置 Windows 系统鼠标指针。

- [三语功能总览](docs/FEATURES.md#simplified-chinese) —— 详细介绍 AI 能看到什么、学到什么、怎么操作
- [API 接入说明（英文）](docs/API.md) —— 架构分层、开局握手、返回状态码与宿主职责
- [Python 接口速查手册（英文）](docs/API_REFERENCE.md) —— 模块目录、类构造函数与方法签名
- [AI 助手接入指南（英文）](docs/AI_INTEGRATION_GUIDE.md) —— 专供外部 AI 编程助手阅读执行的端到端规范
- [第三方来源与开源声明（英文）](NOTICE.md) —— 开源协议与第三方参考说明

### 鸣谢

- **BWAPI** —— StarCraft 地形/放置与 VF4 标志语义的上游技术参考；见 [NOTICE.md](NOTICE.md)。
- 概念、需求和产品方向由 [lingqi19850821](https://github.com/lingqi19850821) 提供。全部原始项目代码由以下模型在开发者指导下编写。
  - **GPT-6 Astra、GPT-6.1 Sol** —— 初始 API 设计、核心实现与独立仓库抽取。
  - **Gemini 4 Neon、Gemini 4 Carbon** —— 持续架构指导、API 功能演进与端到端工程。
  - **GPT-6.2 Astra** —— 参与后续开发与维护，包括建筑选址预览、战场提醒与组间协作改进。
  - **DeepSeek V4.1 Flash** —— 子代理协作，用于源码审计、有界实现与文档。

### 许可

本项目原创代码采用 [GNU AGPL-3.0-only](LICENSE) 协议开源。第三方材料保留其原有版权、许可证及适用条款，详见 [NOTICE.md](NOTICE.md)。本许可证不授予《StarCraft》游戏本体、美术音频素材或相关商标的任何权利。

[English](#english) · [简体中文](#simplified-chinese) · [繁體中文](#traditional-chinese)

---

<a name="traditional-chinese"></a>

## 繁體中文

**SC Singleplayer AI Bridge** 是一套讓外部 AI 像真實人類玩家一樣遊玩《星海爭霸》（StarCraft 1.05）單人戰役的 Python 介面與 x86 原生橋接函式庫。它不提供全圖記憶體透視或繞過介面的隱藏指令——AI 只能看到目前鏡頭內受戰爭迷霧、高地遮擋、隱形與遁地規則限制的畫面，需要在畫面上實際選取 1–12 個單位、停留查看 HUD 面板來學習兵種資訊，並透過真實的命令卡下達操作。目前預設原生橋接版本為 **v61 / ABI 27**。

```text
StarCraft 1.05 (x86) <--> 原生橋接 DLL 與事件擷取器 <--> Python 介面 (Stage5 / ReadyRuntime / AutomaticInformation) <--> 你的宿主程式與 AI
```

### 核心特性

- **與人類一致的視野邊界（`observe_view`）** —— 只讀取目前鏡頭內的可操作遊戲區域（不含底部 HUD），嚴格遵守戰爭迷霧、地形遮擋、隱形與反隱規則。單位的精確生命值、護盾值與己方能量只有在介面中真實選取後才會提供；未探明的資料保持為 `unknown`，不會偽裝成 `0` 或 `False`。
- **從 HUD 面板漸進學習** —— 不內建全知單位百科。在介面上選取單位或建築並保持可見滿 2 秒，即可學習其可見屬性、武器、升級等級、技能與本關可造清單；目前命令卡還會提供按鈕的礦物/瓦斯/人口/能量消耗、原生停用提示文字，並區分生產與研究選項（`official_standard` 模式可跨官方戰役關卡重用已學到的單位能力，`isolated_scope` 模式則嚴格限制在單局內）。
- **走真實介面的安全操作** —— 框選/點選、點擊命令卡按鈕、指定目標、建築生產與運輸機裝卸均透過真實 UI 執行，共用不低於 334 ms 的操作間隔（每秒最多 3 次），並透過無損工作階段憑證（`*Ticket`）綁定處理程序與面板狀態，防止過期指令誤發。HUD 瞬時重繪時最多等待 120 ms 再傳回 `observation_pending`（不扣減操作冷卻）；對不支援排隊的按鈕傳入 `queued=True` 會明確拒絕（公開層 `queue_not_supported_on_button` / 原生碼 `SC_QUEUE_NOT_SUPPORTED`）；處於待點目標狀態（`pending_target`）時會攔截無關命令卡按鈕，直到完成點選或確認取消。
- **建築選址與視覺化網格** —— 支援查詢目前可建造點與人類飛行建築降落點（`build_sites`）、預覽建築錨點與水晶供電狀態（`placement_preview`）、自動探測人類附屬建築位置（`AddonPlacementSearch`），也可透過 `Stage5.placement_grid(ticket)` 讀取目前視野的建造網格，並用 `scapi.placement_grid_image.placement_raster(grid)` 轉成 PNG 圖像供多模態模型檢視。
- **戰況與事件自動推送** —— `AutomaticInformation` 透過具備當機恢復能力的三段式待投遞佇列（`DeliveryOutbox`），自動推送狀態快照、增量修補、16×16 像素即時視野地形、已探明建築/地形記憶、依觀察解鎖的原版 `Tips`、介面錯誤文字、瓦斯礦枯竭提醒、小地圖接觸以及畫面外己方受擊警報（帶 `offscreen=True` 與小地圖位置，但不會洩露未看見的攻擊者資訊）。
- **依 AI 角色隔離的經驗筆記** —— 不同職責的 AI 角色（`interaction`、`tactics`、`operator`）可各自維護可修訂的單局（`episode`）與跨局（`global`）經驗筆記（`ExperienceStore`），與 API 核實的客觀遊戲事實嚴格分開儲存，並提供離線維護腳本 `tools/role_experience_cli.py`。
- **離線編譯與無損卸載還原** —— 使用本機 32 位元 TinyCC 離線編譯，對局或工作階段結束時支援安全卸載並逐項核驗掛鉤與 IAT 還原（`fully_withdrawn=True`），不破壞原遊戲處理程序。

更多細節請參閱[三語功能總覽](docs/FEATURES.md#traditional-chinese)。

### 讓 AI 幫你串接

如果你不熟悉環境設定或宿主開發，可以直接請你的 AI 程式設計助手先閱讀 **[AI_INTEGRATION_GUIDE.md](docs/AI_INTEGRATION_GUIDE.md)**。這是一份專門寫給 AI 助手閱讀執行的英文實作規範，涵蓋環境檢查、編譯、注入、宿主串接、介面呼叫、自動資訊投遞與安全停機全流程。

### 環境與建置

- **系統與 Python**：Windows 系統，安裝 **64 位元 Python 3.12**（僅使用 Python 標準函式庫，無須安裝第三方套件）。
- **編譯器**：本機已準備好的 **32 位元 x86 TinyCC（`tcc.exe`）** 及其隨附標頭檔與函式庫。
- **目標遊戲**：安裝於白名單固定路徑 `D:/Starcraft/starcraft.exe` 的 **StarCraft 1.05 x86**。

在儲存庫根目錄執行以下命令（將 `<ABSOLUTE_PATH_TO_32_BIT_TCC>` 替換為本機 32 位元 `tcc.exe` 的實際絕對路徑）：

```powershell
python tools/build_native.py --tcc "<ABSOLUTE_PATH_TO_32_BIT_TCC>"
```

編譯完成後會產生 `build/stage5/scapi_stage5_v61_gas_depletion.dll`、位元組完全一致的 `build/stage5/scapi_stage5_v61_next_episode.dll`，以及對應載入器 `build/stage5/stage5_loader_v61_gas_depletion.exe` 與 `build/stage5/stage5_loader_v61_next_episode.exe`。為防止覆寫正在駐留的映像，若目標目錄中已存在同名檔案，建置會直接停止（可用 `--output-dir` 指定新目錄進行隔離編譯；宿主預設路徑檢查仍以 `build/stage5/` 為準）。

附加 `--visible-phase-diagnostic` 參數可建置選用的 **v50 / ABI 28** 診斷版本。注意：`tools/session_native_cleanup.py` 的卸載還原驗證支援 **v61 / ABI 27**（以及舊版 `v49`、`v51`–`v60`），不包含 `v50` 診斷建置。

### API 入口與文件導覽

```python
from scapi import Stage5, SelectionTicket, ButtonTicket, TargetTicket
from scapi.events import EventLog
from scapi.lifecycle import Lifecycle
from scapi.player_runtime import ReadyRuntime
from scapi.automatic_information import AutomaticInformation, DeliveryOutbox
```

當宿主程式安裝並驗證好原生橋接後，即可透過 `Stage5(pid, ...)` 連線至遊戲處理程序。初始化時會依設定建立本機知識庫，並啟動背景監聽，在遊戲結束後自動重設 Windows 系統滑鼠游標。

- [三語功能總覽](docs/FEATURES.md#traditional-chinese) —— 詳細介紹 AI 能看到什麼、學到什麼、怎麼操作
- [API 串接說明（英文）](docs/API.md) —— 架構分層、開局交握、傳回狀態碼與宿主職責
- [Python 介面速查手冊（英文）](docs/API_REFERENCE.md) —— 模組目錄、類別建構子與方法簽章
- [AI 助手串接指南（英文）](docs/AI_INTEGRATION_GUIDE.md) —— 專供外部 AI 程式設計助手閱讀執行的端對端規範
- [第三方來源與開源聲明（英文）](NOTICE.md) —— 開源授權與第三方參考說明

### 鳴謝

- **BWAPI** —— StarCraft 地形/放置與 VF4 旗標語意的上游技術參考；見 [NOTICE.md](NOTICE.md)。
- 概念、需求和產品方向由 [lingqi19850821](https://github.com/lingqi19850821) 提供。全部原始專案程式碼由以下模型在開發者指導下撰寫。
  - **GPT-6 Astra、GPT-6.1 Sol** —— 初始 API 設計、核心實作與獨立儲存庫抽取。
  - **Gemini 4 Neon、Gemini 4 Carbon** —— 持續架構指導、API 功能演進與端到端工程。
  - **GPT-6.2 Astra** —— 參與後續開發與維護，包括建築選址預覽、戰場提醒與組間協作改進。
  - **DeepSeek V4.1 Flash** —— 子代理協作，用於原始碼審計、有界實作與文件。

### 授權

本專案原創程式碼採用 [GNU AGPL-3.0-only](LICENSE) 授權條款開源。第三方材料保留其原有著作權、授權條款與適用條件，詳見 [NOTICE.md](NOTICE.md)。本授權不授予《StarCraft》遊戲本體、美術音訊素材或相關商標的任何權利。

[English](#english) · [简体中文](#simplified-chinese) · [繁體中文](#traditional-chinese)
