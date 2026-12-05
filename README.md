# SC Singleplayer AI Bridge

[English](#english) · [简体中文](#simplified-chinese) · [繁體中文](#traditional-chinese)

> **Alpha — API only.** **Compatible with StarCraft 1.05 only.** This API is under active development. Its interfaces and behavior may change, and it may contain bugs. This repository provides the API and native bridge source only; no client or complete application is included. You must provide your own integration and host application.
>
> **Alpha — 仅提供 API。** **仅适用于 StarCraft 1.05 版本。** 本 API 仍处于开发阶段，接口和行为可能变动，也可能存在错误。本仓库仅提供 API 与原生桥接源码，不包含客户端或完整应用；你需要自行完成接口接入并提供宿主应用。
>
> **Alpha — 僅提供 API。** **僅適用於 StarCraft 1.05 版本。** 本 API 仍處於開發階段，介面與行為可能變動，也可能存在錯誤。本儲存庫僅提供 API 與原生橋接原始碼，不包含用戶端或完整應用程式；你需要自行完成介面串接並提供宿主應用程式。

<a name="english"></a>

## English

A restricted Python API and native x86 bridge for StarCraft single-player games. The API provides observations, selection, commands, construction, production, events, knowledge storage, automatic information delivery and lifecycle interfaces, with native build and cleanup helpers. The default native version is **v61 / ABI 27**.

Desktop UI, voice, model sessions, role orchestration and a complete application host are not included. The repository does not bundle the game, saves, models, a compiler, account configuration, runtime records or test files.

### Key features

- **Lawful viewport perception** — `observe_view` sees only the playable, HUD-free viewport under fog, occlusion, cloaking and burrow rules; exact HP/shields and own energy require a real selection, and unknown values stay unknown.
- **Progressive HUD learning** — no preloaded encyclopedia; two-second real-selection dwells learn visible stats, weapons, upgrades, skills (persisted per observed type) and mission build options, while the live card exposes button mineral/gas/supply/energy costs, native disabled-reason text and separate production/research option groups; `official_standard` unions observed capabilities across missions with per-mission `unavailable_in_current_mission` tracking, while `isolated_scope` stays episode-local.
- **Ticket-bound native actions** — selection and command-card actions run at the native ≥334 ms cadence with lossless process/session tickets, fail-closed outcomes, placement grids, build and landing sites, a bounded `AddonPlacementSearch` (at most four previews per scan, parent-site preference, transient-busy re-probe) and persistent building/terrain memory; a transient HUD redraw holds card requests for up to 120 ms and yields `observation_pending` without charging the cadence, `queued=True` on a non-queueable button is rejected as `SC_QUEUE_NOT_SUPPORTED`, and `pending_target` blocks unrelated command-card buttons until the target resolves or a verified Cancel clears it.
- **Automatic information** — a push stream of snapshots, patches, live 16×16 px screen terrain, events, minimap contacts, offered-only `Tips` keyword search and pagination, and a durable three-stage delivery outbox. Events include local UI errors and vespene depletion notices. Own offscreen under-attack alerts carry `offscreen=True` while withholding the unseen attacker, weapon, HP and exact world position.
- **Placement text and images** — the trusted host can read the active grid through `Stage5.placement_grid(ticket)` and render the observed result with `scapi.placement_grid_image.placement_raster(grid)`.
- **Role-isolated experience** — revisable player-authored notes kept separate from API facts, with per-role `episode`/`global` notebooks and an offline CLI.
- **Bounded native bridge** — v61 / ABI 27, offline 32-bit TinyCC build, lifecycle permits, and verified non-destructive cleanup with `fully_withdrawn=True`.

Read the [full trilingual feature overview](docs/FEATURES.md#english).

### Let an AI help you integrate it

If you are unfamiliar with setup, ask your AI assistant to read **[AI_INTEGRATION_GUIDE.md](docs/AI_INTEGRATION_GUIDE.md)** first. This English-language guide explains environment preparation, building, host integration, API calls, automatic information delivery and shutdown. It identifies the host functionality the AI must help you implement or connect; compiling a DLL alone does not create a playable application.

### Requirements and build

- Windows with **64-bit Python 3.12**. The Python API uses the standard library; Qt, Node.js, the Codex SDK and Capstone are not required.
- An existing **32-bit x86 TinyCC**, including its accompanying headers and libraries. This repository does not install or distribute the compiler.
- The current adapter targets a specific **StarCraft 1.05 x86** layout, with the game path allowlisted as `D:/Starcraft/starcraft.exe`. Other patches or arbitrary installation paths are not supported by changing a path string alone.

Run from the repository root. Replace `<ABSOLUTE_PATH_TO_32_BIT_TCC>` with your compiler's actual absolute path:

```powershell
python tools/build_native.py --tcc "<ABSOLUTE_PATH_TO_32_BIT_TCC>"
```

The outputs are `build/stage5/scapi_stage5_v61_gas_depletion.dll`, the byte-identical `build/stage5/scapi_stage5_v61_next_episode.dll`, and the matching `build/stage5/stage5_loader_v61_gas_depletion.exe` and `build/stage5/stage5_loader_v61_next_episode.exe`. The build does not run the loader, inspect game processes or inject into the game. Existing outputs are not overwritten. Binaries and runtime directories are excluded from Git.

`--visible-phase-diagnostic` builds the optional **v50 / ABI 28** diagnostic candidate; it does not change the default v61 or establish that end-of-game detection has been verified in a live game. The current native cleanup verifier supports **v61 / ABI 27** and retains recognition of prior v60/v59/v58/v57/v56/v55/v54/v53/v52/v51/v49 candidates, so v50 is not a drop-in integration replacement. `--output-dir` supports isolated compilation; the default host path checks still expect the standard output locations above.

### API entrypoints

```python
from scapi import Stage5, SelectionTicket, ButtonTicket, TargetTicket
from scapi.events import EventLog
from scapi.lifecycle import Lifecycle
from scapi.player_runtime import ReadyRuntime
from scapi.automatic_information import AutomaticInformation, DeliveryOutbox
```

Importing modules does not connect to the game. Constructing `Stage5(pid, ...)` connects to a bridge already installed and verified by a trusted host, may create local knowledge databases, and starts the existing waiter that resets the system cursor after the game exits. The visible cursor recovery has not been verified from this checkout. Object construction is not a side-effect-free check.

- [Trilingual feature overview](docs/FEATURES.md#english)
- [Host integration and responsibilities](docs/API.md)
- [Python signatures and field references](docs/API_REFERENCE.md)
- [Third-party sources and licenses](NOTICE.md)

Current validation covers source dependencies, imports and offline compilation. It does not establish live game takeover, actions, complete stop or cross-mission continuation from this standalone repository.

### Acknowledgments

- **BWAPI** — upstream StarCraft technical reference, especially terrain/placement and VF4 flag semantics; see [NOTICE.md](NOTICE.md).
- [lingqi19850821](https://github.com/lingqi19850821) provided the concept, requirements, and product direction. The following models wrote all original project code under the developer’s guidance.
  - **GPT-6 Astra and GPT-6.1 Sol** — initial API design, core implementation, and standalone repository extraction.
  - **Gemini 4 Neon and Gemini 4 Carbon** — ongoing architecture stewardship, API feature evolution, and end-to-end engineering.
  - **GPT-6.2 Astra** — Contributed to the subsequent development and maintenance of SCAPI-Gemini, including fixes for inter-agent message receipts and updates to the public API.
  - **DeepSeek (Subagent)** — subagent collaboration for source audits, bounded implementation, and documentation.

### License

Project-authored code uses [GNU AGPL-3.0-only](LICENSE). Third-party material retains its copyright, original license and applicable conditions; see [NOTICE.md](NOTICE.md). This license grants no rights to the StarCraft game, assets or trademarks.

[English](#english) · [简体中文](#simplified-chinese) · [繁體中文](#traditional-chinese)

---

<a name="simplified-chinese"></a>

## 简体中文

用于 StarCraft 单人游戏的受限 Python API 与原生 x86 桥接源码。API 提供观察、选择、命令、建造、生产、事件、知识存储、自动信息交付和生命周期接口，以及原生构建与安全收尾辅助。当前默认原生版本为 **v61 / ABI 27**。

本仓库不包含桌面界面、语音、模型会话、角色编排或完整应用宿主，也不打包游戏、存档、模型、编译器、账户配置、运行记录或测试文件。

### 核心特性

- **合法视野感知** —— `observe_view` 只读取可游玩、排除 HUD 的当前视野，并遵守战争迷雾、地形遮挡、隐形与潜地规则；精确生命/护盾与己方能量必须来自真实选择，未知值保持未知。
- **渐进式 HUD 学习** —— 不预载百科；对真实选择保持两秒即可学习可见属性、武器、升级、技能（按观察类型持久保存）与任务建造选项；当前命令卡还会给出按钮的矿物/瓦斯/人口/能量消耗、原生禁用原因文本，并把生产选项与研究选项分组；`official_standard` 跨任务合并已观察能力并跟踪每个任务内的 `unavailable_in_current_mission`，`isolated_scope` 则保持对局内隔离。
- **票据绑定的原生操作** —— 选择与命令卡操作遵循不低于 334 ms 的原生节奏，使用无损进程/会话票据，结果失败即拒绝，并提供放置网格、建造与降落点、有界 `AddonPlacementSearch`（每次扫描最多四个预览、优先父站点、瞬时忙碌重探）与持久的建筑/地形记忆；HUD 瞬时重绘最多等待 120 ms，随后返回 `observation_pending` 且不扣除节奏；对不可排队按钮设置 `queued=True` 会以 `SC_QUEUE_NOT_SUPPORTED` 拒绝；`pending_target` 期间会拦截无关的命令卡按钮，直到指定目标或经核验的 Cancel 清除待定状态。
- **自动信息流** —— 推送快照、补丁、16×16 像素实时屏幕地形、事件、小地图接触、仅限已提供 Tips 的关键词搜索与分页，以及持久的三段式交付发件箱。事件包括本机 UI 提示与瓦斯枯竭。己方屏幕外受攻击警报带 `offscreen=True`，但不暴露未见攻击者、武器、生命或精确世界位置。
- **放置网格文字与图像** —— 可信宿主可通过 `Stage5.placement_grid(ticket)` 读取当前网格，再用 `scapi.placement_grid_image.placement_raster(grid)` 将观察结果渲染成图像。
- **角色隔离经验** —— 可修订的玩家自述与 API 事实严格分离，按角色维护 `episode`/`global` 笔记，并提供离线 CLI。
- **有界原生桥接** —— v61 / ABI 27、离线 32 位 TinyCC 构建、生命周期许可，以及以 `fully_withdrawn=True` 核验的非破坏性清理。

完整说明见[三语功能总览](docs/FEATURES.md#simplified-chinese)。

### 让 AI 帮你接入

如果你不熟悉配置和开发，可以让 AI 助手先阅读 **[AI_INTEGRATION_GUIDE.md](docs/AI_INTEGRATION_GUIDE.md)**。这份英文指南说明了环境准备、构建、宿主接入、API 调用、自动信息交付和停止收尾流程，并明确哪些宿主能力需要 AI 帮你实现或接入；仅编译出 DLL 并不等于已有可游玩的应用。

### 环境与构建

- Windows 与 **64 位 Python 3.12**。Python API 使用标准库，不需要 Qt、Node.js、Codex SDK 或 Capstone。
- 现有的 **32 位 x86 TinyCC**，保留它自身配套的头文件和库。仓库不安装或分发编译器。
- 当前适配特定 **StarCraft 1.05 x86** 布局，游戏路径白名单为 `D:/Starcraft/starcraft.exe`。只修改路径字符串，并不能支持其他补丁或任意安装路径。

在仓库根目录运行以下命令，将 `<ABSOLUTE_PATH_TO_32_BIT_TCC>` 替换为编译器的实际绝对路径：

```powershell
python tools/build_native.py --tcc "<ABSOLUTE_PATH_TO_32_BIT_TCC>"
```

输出为 `build/stage5/scapi_stage5_v61_gas_depletion.dll`、与其字节一致的 `build/stage5/scapi_stage5_v61_next_episode.dll`，以及匹配的 `build/stage5/stage5_loader_v61_gas_depletion.exe` 与 `build/stage5/stage5_loader_v61_next_episode.exe`。构建不会运行 loader、检查游戏进程或注入游戏，也不会覆盖已有同名输出。二进制和运行目录已从 Git 中排除。

`--visible-phase-diagnostic` 仅构建可选的 **v50 / ABI 28** 诊断候选；它不改变默认 v61，也不代表终局检测已获真实游戏验收。当前原生清理验证器支持 **v61 / ABI 27**，并可识别 v60、v59、v58、v57、v56、v55、v54、v53、v52、v51 和 v49 旧候选，因此 v50 不能直接替换完整接入流程。`--output-dir` 可用于隔离编译；宿主的默认路径校验仍绑定上述标准输出位置。

### API 入口

```python
from scapi import Stage5, SelectionTicket, ButtonTicket, TargetTicket
from scapi.events import EventLog
from scapi.lifecycle import Lifecycle
from scapi.player_runtime import ReadyRuntime
from scapi.automatic_information import AutomaticInformation, DeliveryOutbox
```

导入模块不会连接游戏。构造 `Stage5(pid, ...)` 会连接已经由可信宿主安装并核验的桥接，可能建立本地知识数据库，并启动既有的游戏退出后系统鼠标指针恢复等待器；恢复的可见效果尚未经本仓库现场验证。不能把对象构造当成无副作用检查。

- [三语功能总览](docs/FEATURES.md#simplified-chinese)
- [接入方式和宿主责任](docs/API.md)
- [Python 接口签名与字段入口](docs/API_REFERENCE.md)
- [第三方来源与许可](NOTICE.md)

当前检查范围为源码依赖、导入和离线编译。这不证明此独立仓库中的实际游戏接管、操作、完整停止或跨关流程已经通过验证。

### 鸣谢

- **BWAPI** —— StarCraft 地形/放置与 VF4 标志语义的上游技术参考；见 [NOTICE.md](NOTICE.md)。
- 概念、需求和产品方向由 [lingqi19850821](https://github.com/lingqi19850821) 提供。全部原始项目代码由以下模型在开发者指导下编写。
  - **GPT-6 Astra、GPT-6.1 Sol** —— 初始 API 设计、核心实现与独立仓库抽取。
  - **Gemini 4 Neon、Gemini 4 Carbon** —— 持续架构指导、API 功能演进与端到端工程。
  - **GPT-6.2 Astra** —— 参与 SCAPI-Gemini 的后续开发与维护，包括组间消息回执修复和公开 API 更新。
  - **DeepSeek（子代理）** —— 子代理协作，用于源码审计、有界实现与文档。

### 许可

本项目自有代码采用 [GNU AGPL-3.0-only](LICENSE)。第三方材料保留其版权、原许可和适用条件，见 [NOTICE.md](NOTICE.md)。本许可证不授予 StarCraft 游戏、素材或商标的权利。

[English](#english) · [简体中文](#simplified-chinese) · [繁體中文](#traditional-chinese)

---

<a name="traditional-chinese"></a>

## 繁體中文

用於 StarCraft 單人遊戲的受限 Python API 與原生 x86 橋接原始碼。API 提供觀察、選取、命令、建造、生產、事件、知識儲存、自動資訊交付與生命週期介面，以及原生建置與安全清理輔助。當前預設原生版本為 **v61 / ABI 27**。

本儲存庫不包含桌面介面、語音、模型工作階段、角色協調或完整應用程式宿主，也不隨附遊戲、存檔、模型、編譯器、帳戶設定、執行紀錄或測試檔案。

### 核心特性

- **合法視野感知** —— `observe_view` 只讀取可遊玩、排除 HUD 的當前視野，並遵守戰爭迷霧、地形遮擋、隱形與遁地規則；精確生命/護盾與己方能量必須來自真實選擇，未知值保持未知。
- **漸進式 HUD 學習** —— 不預載百科；對真實選擇保持兩秒即可學習可見屬性、武器、升級、技能（按觀察類型持久保存）與任務建造選項；目前命令卡還會提供按鈕的礦物/瓦斯/人口/能量消耗、原生停用原因文字，並把生產選項與研究選項分組；`official_standard` 跨任務合併已觀察能力並追蹤每個任務內的 `unavailable_in_current_mission`，`isolated_scope` 則保持對局內隔離。
- **票據綁定的原生操作** —— 選擇與命令卡操作遵循不低於 334 ms 的原生節奏，使用無損處理程序/工作階段票據，結果失敗即拒絕，並提供放置網格、建造與降落點、有界 `AddonPlacementSearch`（每次掃描最多四個預覽、優先父站點、瞬時忙碌重探）與持久的建築/地形記憶；HUD 瞬時重繪最多等待 120 ms，隨後傳回 `observation_pending` 且不扣除節奏；對不可排隊按鈕設定 `queued=True` 會以 `SC_QUEUE_NOT_SUPPORTED` 拒絕；`pending_target` 期間會攔截無關的命令卡按鈕，直到指定目標或經核驗的 Cancel 清除待定狀態。
- **自動資訊流** —— 推送快照、補丁、16×16 像素即時螢幕地形、事件、小地圖接觸、僅限已提供 Tips 的關鍵字搜尋與分頁，以及持久的三段式交付寄件匣。事件包括本機 UI 提示與瓦斯枯竭。己方螢幕外受攻擊警報帶 `offscreen=True`，但不暴露未見攻擊者、武器、生命或精確世界位置。
- **放置網格文字與圖像** —— 可信宿主可透過 `Stage5.placement_grid(ticket)` 讀取目前網格，再用 `scapi.placement_grid_image.placement_raster(grid)` 將觀察結果轉成圖像。
- **角色隔離經驗** —— 可修訂的玩家自述與 API 事實嚴格分離，按角色維護 `episode`/`global` 筆記，並提供離線 CLI。
- **有界原生橋接** —— v61 / ABI 27、離線 32 位元 TinyCC 建置、生命週期許可，以及以 `fully_withdrawn=True` 核驗的非破壞性清理。

完整說明見[三語功能總覽](docs/FEATURES.md#traditional-chinese)。

### 讓 AI 幫你串接

如果你不熟悉設定與開發，可以請 AI 助手先閱讀 **[AI_INTEGRATION_GUIDE.md](docs/AI_INTEGRATION_GUIDE.md)**。這份英文指南說明了環境準備、建置、宿主串接、API 呼叫、自動資訊交付與停止清理流程，並明確指出哪些宿主能力需要 AI 幫你實作或串接；僅編譯出 DLL 並不等於已有可遊玩的應用程式。

### 環境與建置

- Windows 與 **64 位元 Python 3.12**。Python API 使用標準函式庫，不需要 Qt、Node.js、Codex SDK 或 Capstone。
- 現有的 **32 位元 x86 TinyCC**，保留其配套的標頭檔與函式庫。本儲存庫不安裝或散布編譯器。
- 目前適配特定 **StarCraft 1.05 x86** 記憶體配置，遊戲路徑白名單為 `D:/Starcraft/starcraft.exe`。僅修改路徑字串，並不能支援其他更新版本或任意安裝路徑。

在儲存庫根目錄執行以下命令，將 `<ABSOLUTE_PATH_TO_32_BIT_TCC>` 替換為編譯器的實際絕對路徑：

```powershell
python tools/build_native.py --tcc "<ABSOLUTE_PATH_TO_32_BIT_TCC>"
```

輸出為 `build/stage5/scapi_stage5_v61_gas_depletion.dll`、與其位元組一致的 `build/stage5/scapi_stage5_v61_next_episode.dll`，以及對應的 `build/stage5/stage5_loader_v61_gas_depletion.exe` 與 `build/stage5/stage5_loader_v61_next_episode.exe`。建置不會執行 loader、檢查遊戲處理程序或注入遊戲，也不會覆寫既有的同名輸出。二進位檔案與執行目錄已從 Git 中排除。

`--visible-phase-diagnostic` 僅建置可選的 **v50 / ABI 28** 診斷候選；它不改變預設 v61，也不代表終局偵測已通過實際遊戲驗收。現有原生清理驗證器支援 **v61 / ABI 27**，並可辨識 v60、v59、v58、v57、v56、v55、v54、v53、v52、v51 與 v49 舊候選，因此 v50 不能直接替換完整串接流程。`--output-dir` 可用於隔離編譯；宿主的預設路徑驗證仍綁定上述標準輸出位置。

### API 入口

```python
from scapi import Stage5, SelectionTicket, ButtonTicket, TargetTicket
from scapi.events import EventLog
from scapi.lifecycle import Lifecycle
from scapi.player_runtime import ReadyRuntime
from scapi.automatic_information import AutomaticInformation, DeliveryOutbox
```

匯入模組不會連線至遊戲。建構 `Stage5(pid, ...)` 會連線至已由可信宿主安裝並驗證的橋接，可能建立本機知識資料庫，並啟動既有的遊戲結束後系統滑鼠游標還原等待器；還原的可見效果尚未經本儲存庫實際驗證。不能將物件建構視為沒有副作用的檢查。

- [三語功能總覽](docs/FEATURES.md#traditional-chinese)
- [串接方式與宿主責任](docs/API.md)
- [Python 介面簽章與欄位參考](docs/API_REFERENCE.md)
- [第三方來源與授權](NOTICE.md)

目前檢查範圍為原始碼相依項目、匯入與離線編譯。這不代表此獨立儲存庫中的實際遊戲接管、操作、完整停止或跨關流程已通過驗證。

### 鳴謝

- **BWAPI** —— StarCraft 地形/放置與 VF4 旗標語意的上游技術參考；見 [NOTICE.md](NOTICE.md)。
- 概念、需求和產品方向由 [lingqi19850821](https://github.com/lingqi19850821) 提供。全部原始專案程式碼由以下模型在開發者指導下撰寫。
  - **GPT-6 Astra、GPT-6.1 Sol** —— 初始 API 設計、核心實作與獨立儲存庫抽取。
  - **Gemini 4 Neon、Gemini 4 Carbon** —— 持續架構指導、API 功能演進與端到端工程。
  - **GPT-6.2 Astra** —— 參與 SCAPI-Gemini 的後續開發與維護，包括修正組間訊息的送達回報及更新公開 API。
  - **DeepSeek（子代理）** —— 子代理協作，用於原始碼審計、有界實作與文件。

### 授權

本專案自行撰寫的程式碼採用 [GNU AGPL-3.0-only](LICENSE)。第三方材料保留其著作權、原授權與適用條件，見 [NOTICE.md](NOTICE.md)。本授權不授予 StarCraft 遊戲、素材或商標的權利。

[English](#english) · [简体中文](#simplified-chinese) · [繁體中文](#traditional-chinese)
