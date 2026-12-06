# Feature Overview

[English](#english) · [简体中文](#simplified-chinese) · [繁體中文](#traditional-chinese)

> **Alpha — API & native bridge only. Supported game version: StarCraft 1.05 x86 (`D:/Starcraft/starcraft.exe`).**
>
> **Alpha 版 —— 仅提供底层接口与原生桥接源码。支持版本：StarCraft 1.05 x86（`D:/Starcraft/starcraft.exe`）。**
>
> **Alpha 版 —— 僅提供底層介面與原生橋接原始碼。支援版本：StarCraft 1.05 x86（`D:/Starcraft/starcraft.exe`）。**

Documentation: [README](../README.md) · [API integration](API.md) · [AI integration guide](AI_INTEGRATION_GUIDE.md) · [API reference](API_REFERENCE.md) · [Third-party notices](../NOTICE.md)

<a name="english"></a>

## English

[English](#english) · [简体中文](#simplified-chinese) · [繁體中文](#traditional-chinese)

`scapi/` is built around a straightforward design principle: **an AI agent plays under the same sight and UI constraints as a human sitting at the screen.** Rather than exposing full-map memory or hidden engine commands, the x86 bridge in `native/` samples the live game viewport and HUD, `scapi/` enforces visibility, selection, and learning rules in Python, and `tools/` provides offline build, event-collection, and cleanup utilities.

*(Note on naming: throughout the codebase, terms such as `player_runtime` or `player_authored` refer to the AI agent operating the game through the API, while "host" refers to your external application managing the process and model session.)*

### 1. What the AI Can See (Viewport, Selection & Fog Memory)

- **Active viewport only (`observe_view`)** — Returns only the playable screen area (excluding the bottom HUD), respecting fog of war, high-ground terrain occlusion, cloaking, and burrow detection. Unseen or unverified fields stay explicitly `None`, `unknown`, or `?` instead of defaulting to `0` or `False`.
- **Exact stats require real selection** — Just like a human player clicking a unit, exact live HP and shields (plus energy for owned units) are reported through `current_selection` / `selected_panel` only after an actual UI selection on screen.
- **Scouted buildings & resources in fog** — Structures and resource nodes currently hidden under fog of war retain what was previously seen along with a last-observed timestamp, without leaking changes that happened out of sight.
- **Owned-unit overview (`own_units`)** — Lists currently owned units and structures across the map. For unloaded units observed during unpaused play, `stationary_s` estimates how long a unit has stayed in the same spot using coarse buckets (`15`, `30`, `60`, `120`, `180`, `300`, or `600` seconds). It also tracks mission items carried by workers (following transports when applicable).
- **Optional visual frame clues** — If your host supplies a verified 640×480 game frame, helper utilities can read color markers from the displayed minimap (`read_minimap_display`) or compare fogged building silhouettes against previously learned samples (`fog_appearance`). Visual matches are explicitly treated as tentative clues rather than ground truth.

### 2. Learning Unit Capabilities from the HUD (2-Second Dwell)

The API starts without a preloaded unit encyclopedia—an agent learns what units and buildings do by inspecting them during play:

- **Single-unit 2-second dwell** — Selecting one unit or building and keeping it visible for two seconds (`details_wait_ms`) learns its name, visible stats, weapons, upgrade levels, skills, and mission-permitted `build_options`. Changing the selection or visibility state resets the timer. `"Detector"` status (`detector: True`) is saved only when the literal `"Detector"` label appears on the HUD.
- **Live command card & group selection** — For completed owned units, the live command card reports mineral, gas, supply, and energy costs, native disabled-button requirement text, and separate production vs. research option groups. Selecting 2–12 owned units of the same type for two seconds learns their shared command-card labels (without overwriting individual unit stat signatures).
- **Observed building footprints** — Once a building or Terran Addon has been legitimately observed, its static tile/pixel dimensions can be remembered. Agents should still check live `build_sites` or `placement_preview` before placing a structure.
- **Knowledge sharing modes:**

| Mode | Shared across missions | Kept isolated per episode | Typical use |
| --- | --- | --- | --- |
| `official_standard` | Verified static unit stats, weapons, skills, supply facts, building footprints, and cross-mission capability unions (marking options absent from the current mission card as `unavailable_in_current_mission`) | Current upgrade levels and mission-specific `build_options` | Playing through a multi-mission official campaign with an explicitly attached shared knowledge DB |
| `isolated_scope` | Nothing (no shared DB attached) | All learned facts stay inside the single-episode database | Standalone single-map runs, testing, or strict zero-prior benchmarks |

### 3. Real UI Actions, Placement Previews & Spatial Memory

- **UI-paced command execution** — Selections (1–12 units), command-card buttons, targeting clicks, building production, and transport cargo operations all run through the active in-game UI at a shared minimum interval of **334 ms** (up to 3 actions/second). Background information updates do not consume this action budget.
- **Session-bound action tokens (`*Ticket`)** — `SelectionTicket`, `ButtonTicket`, `TargetTicket`, `ProductionTicket`, and `CargoTicket` bind `pid`, the 64-bit `process_creation` FILETIME (serialized losslessly as a decimal string via `scapi.wire_identity`), `epoch`, and the active selection/card serial so delayed commands cannot misfire after the UI state changes.
- **Clear action outcomes & card guards** — `enqueued` confirms that an order entered the UI; check subsequent observations or events to verify movement, construction, or production. If delivery cannot be confirmed, the bridge returns `outcome_unknown` (`automatic_retry: False`) so the host does not blindly duplicate commands. During transient HUD redraws, card requests wait up to 120 ms before returning `observation_pending` without charging the 334 ms cadence. Active targeting (`pending_target`) blocks unrelated command-card buttons until resolved or canceled, and passing `queued=True` to a button that cannot queue is rejected (`queue_not_supported_on_button` / native `SC_QUEUE_NOT_SUPPORTED`).
- **Building sites, addon search & placement grids** — Read-only helpers let an agent inspect valid construction starts or flying-building landing spots (`build_sites`), check a pending placement's anchor, Addon geometry, power state, and `engine_click_point` (`placement_preview`), or probe up to four candidate Terran addon positions per scan (`AddonPlacementSearch`). Hosts can also read the viewport placement grid via `Stage5.placement_grid(ticket)` (`G` = visibly valid, `R` = blocked, `F` = explored fog with unverified hidden blockers) and render it into a base64 PNG with `placement_raster(grid)`.
- **Fog-aware spatial memory** — `BuildingMemory` tracks last-seen structures under fog, and `TerrainReference` stores explored map terrain as `cells` or compact 16×16 px `grid` slices (up to 1,024 tiles per read), keeping unexplored areas marked unknown.

### 4. Automatic Battlefield Stream & Crash-Safe Delivery

- **Push updates (`AutomaticInformation`)** — Streams snapshots and incremental JSON Pointer (RFC 6901) patches for background state (`INFORMATION_OPS`). Calling those read-stream operations directly through `ReadyRuntime.handle` returns `information_is_automatic`.
- **Live viewport terrain & creep** — Publishes `screen_terrain` and `screen_terrain_creep` at one character per 16×16 px viewport cell, distinguishing live visible creep from previously observed fog creep.
- **Durable game events (`EventLog` / `Journal`)** — Captures mission dialogue/objectives, completions, nuclear alerts, displayed HUD error messages (`ui_error`), and depleted-geyser notices (`vespene_geyser_depleted`) with sequence cursors and gap/overflow detection, without occupying the action mailbox.
- **Off-screen contacts & damage alerts** — Reports off-screen enemy minimap threats after five seconds of contact, classifies other off-screen blips via `offscreen_non_enemy_contact` (`allied`, `rescuable`, or `neutral`), and emits rate-limited (≥2 s per victim) `own_under_attack` alerts (`offscreen=True`) with a minimap pixel and camera target when an off-screen owned unit or building takes hits—without leaking unseen attackers.
- **Context-gated Tips & three-step outbox** — `TipsRuntime` unlocks original-game guidance Tips only from legitimately observed names/contexts and supports paginated keyword search (`reference_read(query=...)`) over already-offered Tips. `DeliveryOutbox` tracks every push message through `enqueue` → `receive` → `processed` for idempotent crash recovery.

### 5. Role-Separated Agent Experience Notebooks

- **Agent notes vs. API facts** — AI roles can write, revise, refute, promote, delete, and list their own strategy or lessons-learned notes. Every note is tagged `player_authored_not_api_verified` so self-written agent hypotheses are never mistaken for verified game state.
- **Per-role & dual-scope isolation** — `ExperienceStore` and `execute_role_experience` isolate `interaction`, `tactics`, and `operator` into separate databases, each supporting an `episode` notebook and (when configured) a cross-episode `global` notebook. `promote` moves a verified episode note into `global` and removes the episode copy; `isolated_scope` disables global notebooks completely.
- **On-demand recall & offline CLI** — Global notes are retrieved on demand via `list(scope='global', author_role=...)` or targeted reads. `tools/role_experience_cli.py` accepts a single JSON request on stdin to inspect or maintain `global` notes offline without a running game.

### 6. Native Bridge Safety, Lifecycle & Verified Unload

- **Offline deterministic build** — Targets `D:/Starcraft/starcraft.exe` (StarCraft 1.05 x86). `tools/build_native.py` compiles with a local 32-bit TinyCC, holds a directory lock, refuses to overwrite existing binaries, and embeds an exact UTF-16LE DLL path allowlist into each loader. `prepare_loader_runtime` runs pre-injection identity/token checks, and `build_episode_candidate` creates unique per-episode binaries offline.
- **Host-gated menu lifecycle & cursor recovery** — `Lifecycle` enforces session identity, idle-action checks, 334 ms menu input pacing, and save cooldowns while respecting human-initiated pauses (`menu_open`). A background process watcher resets the Windows system cursor (`SPI_SETCURSORS`) once the game exits.
- **Verified non-destructive unload** — When detaching, `NativeCleanupAttempt` and `verify_native_cleanup` verify that hooks, IAT entries, and native flags are cleanly restored (`fully_withdrawn=True`).
- **Technical & version summary** — Default native protocol **v61 / ABI 27** uses a 676-byte `ScapiState` and verifies 73 original code spans plus 5 minimap-ping ABI spans during cleanup (retaining recognition for `v61` and prior `v49`, `v51`–`v60` candidates). The optional **v50 / ABI 28** build is for visible-phase diagnostics only and is not covered by the cleanup verifier. Project-authored code is licensed under AGPL-3.0-only; see [NOTICE.md](../NOTICE.md).

---

<a name="simplified-chinese"></a>

## 简体中文

[English](#english) · [简体中文](#simplified-chinese) · [繁體中文](#traditional-chinese)

`scapi/` 围绕一个直观的原则构建：**让 AI 在与人类玩家完全一致的视野与界面限制下玩游戏。** 它不读取全图隐藏内存，也不绕过界面直接改写引擎指令，而是由 `native/` 中的 x86 桥接实时采样游戏画面与 HUD，由 `scapi/` 在 Python 层执行可见性、选区与学习规则，再由 `tools/` 提供离线编译、事件采集与无损卸载工具。

*（命名说明：源码与接口中的 `player_runtime`、`player_authored` 等带有 `player` 的名称，均指代通过本 API 操作游戏的 AI 角色，而“宿主 / host”指代你编写的外部控制与会话程序。）*

### 1. AI 能看到什么（当前视野、选中详情与迷雾记忆）

- **仅限当前可操作视野（`observe_view`）** —— 只返回当前屏幕内的游戏区域（排除底部 HUD），严格遵循战争迷雾、高地地形遮挡、隐形与潜地反隐规则。未探明或不可见的信息保持为 `None`、`unknown` 或 `?`，绝不伪装成 `0` 或 `False`。
- **真实选中后才有精确数值** —— 和人类玩家点选单位一样，只有在游戏界面中实际选中对象后，`current_selection` / `selected_panel` 才会返回精确的实时生命值、护盾值以及己方单位能量值。
- **迷雾中的历史印记** —— 曾探明但重新落入迷雾的建筑和矿区会保留最后一次看到时的信息及时间戳，不会偷看迷雾后的新变化。
- **己方单位总览（`own_units`）** —— 汇总全图当前的己方单位与建筑。对于未暂停期间持续观察到的未装载单位，`stationary_s` 会按 `15`、`30`、`60`、`120`、`180`、`300`、`600` 秒分档估算其原地停留时长；同时还能报告工人携带的任务物品（含搭载于运输机时的位置关联）。
- **可选画面线索辅助** —— 若宿主提供经校验的 640×480 游戏画面帧，辅助工具可读取小地图色块标记（`read_minimap_display`）或将迷雾建筑外观与已学样本比对（`fog_appearance`）；此类视觉匹配结果均明确标为推测线索而非确定事实。

### 2. 从 HUD 面板渐进学习（选中停留 2 秒）

API 不预置兵种全书，所有单位和建筑的能力都在实战观察中逐步解锁：

- **单选停留满 2 秒** —— 在界面上选中单个单位或建筑并保持可见满 2 秒（`details_wait_ms`），即可学习其名称、可见属性、武器、升级等级、技能以及本关允许的 `build_options`（切换选区或可见规则改变会重新计时）。仅当 HUD 状态栏明确显示 `"Detector"` 字样时才会记录 `detector: True`。
- **实时命令卡与编组学习** —— 选中已完工的己方单位时，当前命令卡会提供按钮所需的矿物/瓦斯/人口/能量消耗、原生禁用原因文本，并把生产与研究选项分组呈现。同时选中 2–12 个同类型己方单位停留满 2 秒，可学习它们共有的命令卡按钮名称（不会覆盖单体精确属性签名）。
- **建筑占地几何记忆** —— 合法观察到的建筑尺寸及人族附属建筑（Addon）几何信息可作为静态占地保存，但实际下令建造前仍需查询实时 `build_sites` 或 `placement_preview`。
- **两种知识库模式对比：**

| 模式 | 跨关卡共享内容 | 单局独立隔离内容 | 适用场景 |
| --- | --- | --- | --- |
| `official_standard` | 经校验的单位静态属性、武器、技能、人口占用、建筑占地，以及跨关合并的单位能力（当前关卡面板未开放的项会标为 `unavailable_in_current_mission`） | 当前升级等级与本关专属 `build_options` | 挂载共享知识库连续攻关官方标准战役 |
| `isolated_scope` | 无（不挂载任何跨局共享库） | 全部学习记录仅保存在当局数据库内 | 单图独立测试、基准评估或严格零先验实验 |

### 3. 真实界面操作、建造预览与空间记忆

- **遵循真实 UI 节奏** —— 点选/框选（1–12 个单位）、点击命令卡、指定目标、生产训练与运输装卸均走真实游戏界面，共享至少 **334 ms** 的操作间隔（每秒最多 3 次操作）；后台自动信息流不占用该操作配额。
- **防过期的会话操作凭证（`*Ticket`）** —— `SelectionTicket`、`ButtonTicket`、`TargetTicket`、`ProductionTicket` 与 `CargoTicket` 绑定了 `pid`、64 位进程创建时间 `process_creation`（跨 JSON 时由 `scapi.wire_identity` 无损编码为十进制字符串）、`epoch` 及面板序号，防止延迟指令在选区变化或换局后误触发。
- **明确的执行状态与面板保护** —— 返回 `enqueued` 代表指令已送入界面，后续移动、建造或生产结果通过观察与事件确认；若无法确认执行结果则返回 `outcome_unknown`（`automatic_retry: False`），避免宿主盲目重发导致重复操作。HUD 重绘未稳时，依赖命令卡的请求最多等待 120 ms 后返回 `observation_pending` 且不扣减操作冷却；处于待指定目标状态（`pending_target`）时会拦截无关命令卡按钮，直到完成点选或确认取消；对不支持排队的按钮传 `queued=True` 会直接拒绝（公开层 `queue_not_supported_on_button` / 原生码 `SC_QUEUE_NOT_SUPPORTED`）。
- **选址查询、附属建筑探测与网格渲染** —— 提供只读选址辅助：`build_sites` 查询当前合法建造起点与飞行建筑降落起点；`placement_preview` 返回待放置建筑的锚点、Addon 占地、水晶供电状态与 `engine_click_point`；`AddonPlacementSearch` 每次扫描最多探测 4 个附属建筑候选位（优先对齐主建筑）。宿主还可用 `Stage5.placement_grid(ticket)` 读取视野放置网格（`G` = 可见可造，`R` = 受阻，`F` = 已探索迷雾、隐藏阻挡待核实），并传给 `placement_raster(grid)` 生成 base64 PNG 图片。
- **区分迷雾的空间记忆** —— `BuildingMemory` 记录迷雾中最后见到的建筑，`TerrainReference` 以 `cells` 或单次最多 1,024 格的 16×16 像素 `grid` 存储已探索地形，未探索区域保持未知。

### 4. 自动战况推送与可靠投递队列

- **宿主驱动增量流（`AutomaticInformation`）** —— 自动推送状态快照与 RFC 6901 JSON Pointer 增量补丁（`INFORMATION_OPS`）；若绕过信息流直接向 `ReadyRuntime.handle` 请求这些只读推送项，会返回 `information_is_automatic`。
- **视野实时地形与菌毯** —— `screen_terrain` 与 `screen_terrain_creep` 按每个 16×16 像素格一个字符描述当前镜头地形，并区分当前可见菌毯与迷雾中记忆的菌毯。
- **持久化游戏事件（`EventLog` / `Journal`）** —— 采集剧情字幕/任务目标、关卡结算、核弹警报、界面错误提示（`ui_error`）与瓦斯矿枯竭提示（`vespene_geyser_depleted`），自带序列号游标与溢出/断档检测，且不占用动作指令通道。
- **屏幕外小地图动态与受击警报** —— 视野外敌方小地图红点持续接触满 5 秒后上报，`offscreen_non_enemy_contact` 将其他接触标记为友军（`allied`）、可救援（`rescuable`）或中立（`neutral`）；当视野外的己方单位或建筑受击时，按同一目标至少间隔 2 秒的频率推送带 `offscreen=True` 的警报（含小地图坐标与切屏参考点，不泄露未看见的攻击者信息）。
- **按观察解锁的 Tips 与三段式队列** —— `TipsRuntime` 仅根据合法观察到的单位名称与场景解锁游戏提示，支持在已解锁范围内做关键词分页检索（`reference_read(query=...)`）。`DeliveryOutbox` 按 `enqueue` → `receive` → `processed` 三阶段持久化每条推送，崩溃重连后可幂等恢复而不重复生效。

### 5. 按 AI 角色隔离的双作用域经验笔记

- **严分 AI 笔记与客观事实** —— 各 AI 角色可记录、修订、反驳、晋升、删除和查询自己的战术/交互总结，API 统一打上 `player_authored_not_api_verified` 标签，防止模型自写推测与 API 核实的游戏事实混淆。
- **角色物理隔离与双作用域** —— `ExperienceStore` 与 `execute_role_experience` 为 `interaction`、`tactics`、`operator` 三个角色分别维护独立数据库，并区分单局（`episode`）与跨局（`global`）两级存储：`promote` 可将验证有效的单局笔记晋升至 `global` 并移除单局副本；`isolated_scope` 模式下完全关闭 `global` 经验。
- **按需召回与离线维护** —— 跨局经验通过 `list(scope='global', author_role=...)` 或指定 ID 按需读取。离线工具 `tools/role_experience_cli.py` 支持从标准输入读取单条 JSON 请求，在不启动游戏的情况下查看或维护全局笔记。

### 6. 原生桥接安全、生命周期与无损卸载还原

- **离线确定性构建** —— 面向固定路径 `D:/Starcraft/starcraft.exe` 的 StarCraft 1.05 x86。`tools/build_native.py` 调用本地 32 位 TinyCC 离线编译，自带构建目录锁、拒绝覆盖已有产物，并在每个加载器内嵌入精确的 UTF-16LE DLL 路径白名单；`prepare_loader_runtime` 负责注入前身份与令牌预检，`build_episode_candidate` 支持离线生成单局独立镜像。
- **菜单生命周期门控与光标恢复** —— `Lifecycle` 校验会话绑定与在途动作清空状态，将菜单输入限制在 334 ms 节奏并执行存档冷却；人类主动打开菜单或暂停（`menu_open`）时始终保持人类控制权。独立监听线程会在游戏进程退出后调用一次 `SPI_SETCURSORS` 恢复系统鼠标指针。
- **经核验的无损卸载** —— 会话收尾时，`NativeCleanupAttempt` / `verify_native_cleanup` 逐项核实钩子、IAT 与原生状态标志已完整还原，返回 `fully_withdrawn=True`。
- **版本与技术规格说明** —— 当前默认 **v61 / ABI 27** 使用 676 字节 `ScapiState`，卸载校验覆盖全部 73 段原始代码跨度与 5 段小地图 ping ABI 跨度（同时兼容识别旧版 `v49` 及 `v51`–`v60`）；可选的 **v50 / ABI 28** 仅供可见阶段诊断使用，不在自动卸载验证器支持列表内。本项目原创代码采用 AGPL-3.0-only 协议，详见 [NOTICE.md](../NOTICE.md)。

---

<a name="traditional-chinese"></a>

## 繁體中文

[English](#english) · [简体中文](#simplified-chinese) · [繁體中文](#traditional-chinese)

`scapi/` 圍繞一個直觀的原則建構：**讓 AI 在與人類玩家完全一致的視野與介面限制下玩遊戲。** 它不讀取全圖隱藏記憶體，也不繞過介面直接改寫引擎指令，而是由 `native/` 中的 x86 橋接即時取樣遊戲畫面與 HUD，由 `scapi/` 在 Python 層執行可見性、選取與學習規則，再由 `tools/` 提供離線編譯、事件擷取與無損卸載工具。

*（命名說明：原始碼與介面中的 `player_runtime`、`player_authored` 等帶有 `player` 的名稱，均指代透過本 API 操作遊戲的 AI 角色，而「宿主 / host」指代你撰寫的外部控制與工作階段程式。）*

### 1. AI 能看到什麼（目前視野、選取詳情與迷霧記憶）

- **僅限目前可操作視野（`observe_view`）** —— 只傳回目前畫面內的遊戲區域（排除底部 HUD），嚴格遵循戰爭迷霧、高地地形遮擋、隱形與遁地反隱規則。未探明或不可見的資訊保持為 `None`、`unknown` 或 `?`，絕不偽裝成 `0` 或 `False`。
- **真實選取後才有精確數值** —— 和人類玩家點選單位一樣，只有在遊戲介面中實際選取物件後，`current_selection` / `selected_panel` 才會傳回精確的即時生命值、護盾值以及己方單位能量值。
- **迷霧中的歷史印記** —— 曾探明但重新落入迷霧的建築與礦區會保留最後一次看到時的資訊及時間戳記，不會偷看迷霧後的新變化。
- **己方單位總覽（`own_units`）** —— 彙整全圖目前的己方單位與建築。對於未暫停期間持續觀察到的未裝載單位，`stationary_s` 會依 `15`、`30`、`60`、`120`、`180`、`300`、`600` 秒分級估算其原地停留時長；同時也能報告工人攜帶的任務物品（含搭載於運輸機時的位置關聯）。
- **選用畫面線索輔助** —— 若宿主提供經核驗的 640×480 遊戲畫面幀，輔助工具可讀取小地圖色塊標記（`read_minimap_display`）或將迷霧建築外觀與已學樣本比對（`fog_appearance`）；此類視覺比對結果均明確標示為推測線索而非確定事實。

### 2. 從 HUD 面板漸進學習（選取停留 2 秒）

API 不預載兵種百科，所有單位與建築的能力都在實戰觀察中逐步解鎖：

- **單選停留滿 2 秒** —— 在介面上選取單一單位或建築並保持可見滿 2 秒（`details_wait_ms`），即可學習其名稱、可見屬性、武器、升級等級、技能以及本關允許的 `build_options`（切換選取或可見規則改變會重新計時）。僅當 HUD 狀態列明確顯示 `"Detector"` 字樣時才會記錄 `detector: True`。
- **即時命令卡與編組學習** —— 選取已完工的己方單位時，目前命令卡會提供按鈕所需的礦物/瓦斯/人口/能量消耗、原生停用原因文字，並將生產與研究選項分組呈現。同時選取 2–12 個同類型己方單位停留滿 2 秒，可學習它們共用的命令卡按鈕名稱（不會覆寫單體精確屬性簽章）。
- **建築佔地幾何記憶** —— 合法觀察到的建築尺寸及人類附屬建築（Addon）幾何資訊可作為靜態佔地儲存，但實際下令建造前仍須查詢即時 `build_sites` 或 `placement_preview`。
- **兩種知識庫模式對照：**

| 模式 | 跨關卡共用內容 | 單局獨立隔離內容 | 適用情境 |
| --- | --- | --- | --- |
| `official_standard` | 經核驗的單位靜態屬性、武器、技能、人口佔用、建築佔地，以及跨關合併的單位能力（目前關卡面板未開放的項目會標為 `unavailable_in_current_mission`） | 目前升級等級與本關專屬 `build_options` | 掛載共用知識庫連續攻關官方標準戰役 |
| `isolated_scope` | 無（不掛載任何跨局共用庫） | 全部學習記錄僅保存在當局資料庫內 | 單圖獨立測試、基準評估或嚴格零先驗實驗 |

### 3. 真實介面操作、建造預覽與空間記憶

- **遵循真實 UI 節奏** —— 點選/框選（1–12 個單位）、點擊命令卡、指定目標、生產訓練與運輸裝卸均走真實遊戲介面，共用至少 **334 ms** 的操作間隔（每秒最多 3 次操作）；背景自動資訊流不佔用該操作配額。
- **防過期的工作階段操作憑證（`*Ticket`）** —— `SelectionTicket`、`ButtonTicket`、`TargetTicket`、`ProductionTicket` 與 `CargoTicket` 綁定了 `pid`、64 位元處理程序建立時間 `process_creation`（跨 JSON 時由 `scapi.wire_identity` 無損編碼為十進位字串）、`epoch` 及面板序號，防止延遲指令在選取變化或換局後誤觸發。
- **明確的執行狀態與面板保護** —— 傳回 `enqueued` 代表指令已送入介面，後續移動、建造或生產結果透過觀察與事件確認；若無法確認執行結果則傳回 `outcome_unknown`（`automatic_retry: False`），避免宿主盲目重送導致重複操作。HUD 重繪未穩時，依賴命令卡的請求最多等待 120 ms 後傳回 `observation_pending` 且不扣減操作冷卻；處於待指定目標狀態（`pending_target`）時會攔截無關命令卡按鈕，直到完成點選或確認取消；對不支援排隊的按鈕傳入 `queued=True` 會直接拒絕（公開層 `queue_not_supported_on_button` / 原生碼 `SC_QUEUE_NOT_SUPPORTED`）。
- **選址查詢、附屬建築探測與網格繪製** —— 提供唯讀選址輔助：`build_sites` 查詢目前合法建造起點與飛行建築降落起點；`placement_preview` 傳回待放置建築的錨點、Addon 佔地、水晶供電狀態與 `engine_click_point`；`AddonPlacementSearch` 每次掃描最多探測 4 個附屬建築候選位（優先對齊主建築）。宿主也可用 `Stage5.placement_grid(ticket)` 讀取視野放置網格（`G` = 可見可造，`R` = 受阻，`F` = 已探索迷霧、隱藏阻擋待核實），並傳給 `placement_raster(grid)` 產生 base64 PNG 圖片。
- **區分迷霧的空間記憶** —— `BuildingMemory` 記錄迷霧中最後見到的建築，`TerrainReference` 以 `cells` 或單次最多 1,024 格的 16×16 像素 `grid` 儲存已探索地形，未探索區域保持未知。

### 4. 自動戰況推送與可靠投遞佇列

- **宿主驅動增量流（`AutomaticInformation`）** —— 自動推送狀態快照與 RFC 6901 JSON Pointer 增量修補（`INFORMATION_OPS`）；若繞過資訊流直接向 `ReadyRuntime.handle` 請求這些唯讀推送項目，會傳回 `information_is_automatic`。
- **視野即時地形與蟲苔** —— `screen_terrain` 與 `screen_terrain_creep` 以每個 16×16 像素格一個字元描述目前鏡頭地形，並區分目前可見蟲苔與迷霧中記憶的蟲苔。
- **持久化遊戲事件（`EventLog` / `Journal`）** —— 擷取劇情字幕/任務目標、關卡結算、核彈警報、介面錯誤提示（`ui_error`）與瓦斯礦枯竭提示（`vespene_geyser_depleted`），內建序號游標與溢位/斷檔偵測，且不佔用動作指令通道。
- **畫面外小地圖動態與受擊警報** —— 視野外敵方小地圖紅點持續接觸滿 5 秒後回報，`offscreen_non_enemy_contact` 將其他接觸標記為友軍（`allied`）、可救援（`rescuable`）或中立（`neutral`）；當視野外的己方單位或建築受擊時，依同一目標至少間隔 2 秒的頻率推送帶 `offscreen=True` 的警報（含小地圖座標與切屏參考點，不洩露未看見的攻擊者資訊）。
- **依觀察解鎖的 Tips 與三段式佇列** —— `TipsRuntime` 僅根據合法觀察到的單位名稱與脈絡解鎖遊戲提示，支援在已解鎖範圍內進行關鍵字分頁檢索（`reference_read(query=...)`）。`DeliveryOutbox` 依 `enqueue` → `receive` → `processed` 三階段持久化每筆推送，當機重連後可等冪恢復而不重複生效。

### 5. 依 AI 角色隔離的雙作用域經驗筆記

- **嚴分 AI 筆記與客觀事實** —— 各 AI 角色可記錄、修訂、反駁、晉升、刪除和查詢自己的戰術/互動總結，API 統一標上 `player_authored_not_api_verified`，防止模型自寫推測與 API 核實的遊戲事實混淆。
- **角色實體隔離與雙作用域** —— `ExperienceStore` 與 `execute_role_experience` 為 `interaction`、`tactics`、`operator` 三個角色分別維護獨立資料庫，並區分單局（`episode`）與跨局（`global`）兩級儲存：`promote` 可將驗證有效的單局筆記晉升至 `global` 並移除單局副本；`isolated_scope` 模式下完全關閉 `global` 經驗。
- **按需召回與離線維護** —— 跨局經驗透過 `list(scope='global', author_role=...)` 或指定 ID 按需讀取。離線工具 `tools/role_experience_cli.py` 支援從標準輸入讀取單筆 JSON 請求，在不啟動遊戲的情況下檢視或維護全域筆記。

### 6. 原生橋接安全、生命週期與無損卸載還原

- **離線確定性建置** —— 面向固定路徑 `D:/Starcraft/starcraft.exe` 的 StarCraft 1.05 x86。`tools/build_native.py` 呼叫本機 32 位元 TinyCC 離線編譯，內建建置目錄鎖、拒絕覆寫既有產物，並在每個載入器內嵌入精確的 UTF-16LE DLL 路徑白名單；`prepare_loader_runtime` 負責注入前身分與權杖預檢，`build_episode_candidate` 支援離線產生單局獨立映像。
- **選單生命週期閘控與游標恢復** —— `Lifecycle` 驗證工作階段綁定與在途動作清空狀態，將選單輸入限制在 334 ms 節奏並執行存檔冷卻；人類主動開啟選單或暫停（`menu_open`）時始終保持人類控制權。獨立監聽執行緒會在遊戲處理程序結束後呼叫一次 `SPI_SETCURSORS` 恢復系統滑鼠游標。
- **經核驗的無損卸載** —— 工作階段收尾時，`NativeCleanupAttempt` / `verify_native_cleanup` 逐項核實掛鉤、IAT 與原生狀態旗標已完整還原，傳回 `fully_withdrawn=True`。
- **版本與技術規格說明** —— 目前預設 **v61 / ABI 27** 使用 676 位元組 `ScapiState`，卸載驗證涵蓋全部 73 段原始程式碼跨度與 5 段小地圖 ping ABI 跨度（同時相容辨識舊版 `v49` 及 `v51`–`v60`）；選用的 **v50 / ABI 28** 僅供可見階段診斷使用，不在自動卸載驗證器支援清單內。本專案原創程式碼採用 AGPL-3.0-only 授權，詳見 [NOTICE.md](../NOTICE.md)。
