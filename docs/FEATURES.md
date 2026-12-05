# Feature overview

[English](#english) · [简体中文](#simplified-chinese) · [繁體中文](#traditional-chinese)

> **Alpha — API only. The supported game version is StarCraft 1.05 x86.**
>
> **Alpha 版，仅提供 API。支持的游戏版本为 StarCraft 1.05 x86。**
>
> **Alpha 版，僅提供 API。支援的遊戲版本為 StarCraft 1.05 x86。**

Documentation: [README](../README.md) · [API integration](API.md) · [AI integration guide](AI_INTEGRATION_GUIDE.md) · [API reference](API_REFERENCE.md) · [Third-party notices](../NOTICE.md)

<a name="english"></a>

## English

[English](#english) · [简体中文](#simplified-chinese) · [繁體中文](#traditional-chinese)

`scapi/` follows the perception and control limits of a human player. It learns from the visible HUD, uses real UI selections of 1–12 units and the command card, and keeps the source of each observation. The x86 bridge in `native/` samples the game screen and HUD, and `tools/` provides host utilities.

### 1. Viewport, selected units and last observations

- **Current viewport.** `observe_view` returns the playable area of the current viewport. Fog of war, terrain occlusion, cloaking and burrow detection determine visibility.
- **Exact values after selection.** After an actual UI selection, `current_selection` / `selected_panel` report exact live HP and shields, plus energy for owned units.
- **Last seen in fog.** Buildings and resources currently in fog carry the time they were last observed.
- **Unknown fields.** The API uses `None`, `unknown` or `?` for unknown values.
- **Own-unit overview.** `own_units` lists current owned entities across the map. For eligible units, `stationary_s` estimates how long their observed position stayed the same. It uses fresh observations of unloaded units during unpaused play and reports buckets of `15`, `30`, `60`, `120`, `180`, `300` or `600` seconds.
- **Visible map clues.** A trusted host can provide a verified game-frame capture to read the displayed minimap or match fogged building appearances against learned samples. Matches remain uncertain. The own-unit overview also reports eligible mission items carried by a worker, including a position derived through a transport when available.

### 2. Progressive two-second HUD learning

- **Learning from the live HUD.** The base API learns unit names, visible stats, weapons, upgrade grades, skills and build options during play.
- **One selection, two seconds.** Keep one selected unit or building visible for two seconds (`details_wait_ms`) to learn its visible details. A change in selection or visible rules restarts the timer.
- **Command cards for completed units.** For completed owned units, the same dwell learns visible command-card skill labels, saves skill names by unit type and learns mission-permitted `build_options`. The currently selected card reports mineral, gas, supply and energy costs, the game's disabled-button text and separate production and research groups.
- **Group command cards.** A stable selection of 2–12 owned units of the same type learns their shared, visible command-card labels after the same dwell.
- **Detector status.** The exact HUD status text `"Detector"` is required to save `detector: True`. Otherwise the value stays unknown.
- **Two knowledge modes.** `official_standard` may attach an explicitly supplied, verified shared static library across official maps, union observed unit capabilities across missions and mark options absent from this mission's card as `unavailable_in_current_mission`, while upgrade grades and mission `build_options` remain episode-isolated. `isolated_scope` keeps all learning inside the episode database and attaches no shared library.
- **Observed footprints.** Legally observed building dimensions and optional Addon geometry can be learned across missions with an explicit shared store. They describe static geometry. Consult current build sites or placement preview before issuing an action.

### 3. Ticket-bound real actions, native cadence and spatial memory

- **Actions use the real UI.** Selection, command-card activation, targeting, production and cargo operations go through actual selection and the current native card. The shared action budget is at least 334 ms, up to three operations per second; automatic information does not consume game actions.
- **Tickets bind identity.** `SelectionTicket`, `ButtonTicket`, `TargetTicket`, `ProductionTicket` and `CargoTicket` bind `pid`, the 64-bit `process_creation` FILETIME, `epoch`, and the relevant generation or serial.
- **JSON stays lossless.** At the JSON boundary `scapi.wire_identity` encodes `process_creation` as an exact decimal string. The command card keeps its serial while redraws are suppressed.
- **Action status.** `enqueued` means the action was submitted. Check subsequent game observations or events for results such as movement, construction or production. If the outcome is unknown, the bridge returns `outcome_unknown` with `automatic_retry: False`.
- **Preview before the click.** `placement_preview` observes a pending placement and returns the chosen anchor, Addon footprint, power requirement/state and `engine_click_point`. `AddonPlacementSearch` probes at most four previews per scan, prefers the parent building's aligned start and probes again if the mailbox is temporarily busy. `build_sites` reports current legal build starts and, with a verified pending Land target, landing starts for the selected flying building. These calls are read-only.
- **Placement grid.** Read the current placement ticket with `Stage5.placement_grid(ticket)` to get viewport rows. `G` is visibly legal, `R` is blocked and `F` is explored fog with hidden conditions still unverified. Pass the observed result to `placement_raster(grid)` for a base64 PNG.
- **Card timing and pending-target safety.** A card-dependent request waits up to 120 ms for the HUD rows to settle, then returns `observation_pending` without charging the action cadence. A `pending_target` response blocks unrelated command-card buttons until the target resolves or a verified Cancel clears it. Setting `queued=True` on a button whose native handler cannot queue is rejected explicitly as `SC_QUEUE_NOT_SUPPORTED`.
- **Memory keeps provenance.** Fog-aware `BuildingMemory` stores last-observed structures, and persistent `TerrainReference` stores explored terrain as `cells` or a compact 16x16px `grid` of at most 1,024 tiles. Missing cells and old sightings stay unknown or historical.

### 4. Automatic incremental information and a durable three-stage outbox

- **Host-driven updates.** `AutomaticInformation` streams snapshots and RFC 6901 field-pointer patches through the host. Use the stream for `INFORMATION_OPS`. Direct requests through `ReadyRuntime.handle` return `information_is_automatic`.
- **Viewport terrain.** `screen_terrain` and `screen_terrain_creep` describe the current viewport with one character per 16×16 pixel cell. The creep view distinguishes current and last-observed creep.
- **Durable events.** `EventLog` reads narrative, completion, nuclear and minimap events from a durable `Journal`. It provides sequence numbers and cursors and reports overflow and gaps.
- **Native feedback.** The event journal includes displayed `ui_error` and `vespene_geyser_depleted` text. Event capture acknowledges durable records through its own cursor, leaving the game-action mailbox available.
- **Minimap contacts.** Off-screen enemy threats are reported after five seconds of contact. `offscreen_non_enemy_contact` labels other contacts as `allied`, `rescuable` or `neutral`. Actions still require the relevant ticket.
- **Off-screen own damage.** When an owned unit or building wholly outside the viewport is hit, the alert can report a minimap pixel, a camera target derived from it and an optional opaque victim token. Alerts for the same victim are at least two real seconds apart.
- **Gated Tips.** `TipsRuntime` unlocks original-game Tips only from lawfully observed public names and context, and records delivery separately from the offer. `reference_read(query=...)` searches only Tips already offered to the profile, and cursor pagination keeps result pages bounded.
- **Three-stage delivery.** `DeliveryOutbox` persists each record as `enqueue`, then records receipt through `receive` and processing through `processed`. Effects can be reapplied safely after a crash without duplicating them.

### 5. Role-isolated, dual-scope experience notebooks

- **Player-authored notes.** Players can revise their notes. The API labels them `player_authored_not_api_verified` to identify their source.
- **Physical role isolation.** `ExperienceStore` and `execute_role_experience` maintain separate notebooks for `interaction`, `tactics` and `operator`, each with its own database and profile identity.
- **Two explicit scopes.** `episode` and `global` remain separate stores. `promote` moves a verified episode note into the configured global notebook and deletes the episode copy, while direct global records stay in that scope; `isolated_scope` disables global experience entirely.
- **Revisable operations.** The role boundary supports `record`, `revise`, `refute`, `promote`, `delete` and `list`, with revision checks and bounded pages.
- **On-demand global recall.** Request global experience through `list(scope='global')` with `author_role` or a selected read. Delivery follows observed names or authored IDs.
- **Offline maintenance.** `tools/role_experience_cli.py` accepts one JSON request on standard input and can maintain global notes without attaching to a game; episode writes require a connected episode.

### 6. Bounded x86 bridge, lifecycle permits and verified non-destructive withdrawal

- **Target and default ABI.** The adapter targets StarCraft 1.05 x86 at `D:/Starcraft/starcraft.exe`. The default **v61 / ABI 27** uses a 676-byte `ScapiState`.
- **Offline, bounded build.** `tools/build_native.py` builds with an existing 32-bit x86 TinyCC, refuses to overwrite existing outputs, holds a build-directory lock and verifies the exact UTF-16LE DLL path allowlist embedded in each loader.
- **Preparation and artifacts.** `prepare_loader_runtime` performs identity checks and a suspended-process token preflight on an approved loader copy. `build_episode_candidate` creates immutable per-episode images and exact-path loaders without attaching to the game.
- **Host-gated lifecycle.** `Lifecycle` permits require explicit quiescence, bind the verified session, rate-limit menu inputs at 334 ms and apply save cooldowns. Existing human pauses and `menu_open` state remain human-owned.
- **Verified withdrawal.** `NativeCleanupAttempt` / `verify_native_cleanup` check 73 original code spans, 5 minimap-ping ABI spans, IAT restoration and zeroed native flags. Check for `fully_withdrawn=True` to confirm withdrawal. The verifier recognizes the current v61 set and prior v60/v59/v58/v57/v56/v55/v54/v53/v52/v51/v49 candidates.
- **Cursor recovery and portability.** A single-owner waiter watches the exact game process and attempts one `SPI_SETCURSORS` reset after game exit. The Python API uses the 64-bit Python 3.12 standard library and is independent of the model and UI.

### Diagnostic and licensing

- **Visible-phase diagnostic.** Use **v50 / ABI 28** with its matching build and client for the optional visible-phase diagnostic.
- **Licensing.** Project-authored code is AGPL-3.0-only. Third-party material keeps its original terms. See [NOTICE.md](../NOTICE.md).
- **Start here.** [README](../README.md) · [API integration](API.md) · [AI integration guide](AI_INTEGRATION_GUIDE.md) · [API reference](API_REFERENCE.md)

<a name="simplified-chinese"></a>

## 简体中文

[English](#english) · [简体中文](#simplified-chinese) · [繁體中文](#traditional-chinese)

`scapi/` 按人类玩家的感知和操作边界设计。它从可见 HUD 学习，通过游戏 UI 选中 1–12 个单位并使用命令卡操作，同时记录观察来源。`native/` 中的 x86 桥接采集游戏画面和 HUD，`tools/` 提供宿主工具。

### 1. 当前视野、选中单位与历史观察

- **当前视野。** `observe_view` 返回当前视野中的游戏区域。战争迷雾、地形遮挡、隐形与潜地检测决定哪些内容可见。
- **选中后的精确值。** 在游戏 UI 中实际选中单位后，`current_selection` / `selected_panel` 提供精确的实时生命值与护盾值，以及己方单位的能量值。
- **迷雾中的历史记录。** 当前处于迷雾中的建筑与资源记录最后一次观察时间。
- **未知字段。** API 使用 `None`、`unknown` 或 `?` 表示未知值。
- **己方单位总览。** `own_units` 列出全图当前的己方实体。符合条件的单位可带有 `stationary_s`，根据游戏未暂停时对未装载单位的新观察，估算所观察到的位置保持不变的时长，并按 `15`、`30`、`60`、`120`、`180`、`300` 或 `600` 秒分档。
- **可见地图线索。** 可信宿主可提供经过核验的游戏画面，读取实际显示的小地图，或用既有样本匹配迷雾中的建筑外观。匹配结果仍带不确定性。己方概览还会报告工人携带的符合条件的任务物品，有依据时可沿运输单位给出位置。

### 2. 两秒 HUD 渐进学习

- **从实时 HUD 学习。** 基础 API 在游戏中学习单位名称、可见属性、武器、升级等级、技能及建造选项。
- **单个对象，停留两秒。** 选中单个单位或建筑并保持可见两秒（`details_wait_ms`），即可学习其可见细节。选中对象或可见规则变化时重新计时。
- **已完成己方单位的命令卡。** 两秒停留也可读取可见的命令卡技能标签，按单位类型保存技能名称，并学习本关允许的 `build_options`。当前命令卡显示矿物、瓦斯、人口与能量消耗、游戏给出的按钮禁用原因，以及分别归组的生产和研究选项。
- **编组命令卡。** 同时选中 2–12 个同类型己方单位，稳定停留两秒后，可学习它们共享的可见命令卡标签。
- **探测器状态。** HUD 状态文本精确匹配 `"Detector"` 时保存 `detector: True`，其余情况标记为未知。
- **两种知识模式。** `official_standard` 可挂载调用方显式提供、已核验的共享静态库，用于跨官方地图复用，并可跨任务合并已观察到的单位能力，把当前任务卡上不再出现的选项标记为 `unavailable_in_current_mission`；升级等级和任务 `build_options` 仍按对局隔离。`isolated_scope` 把所有学习限制在对局数据库内，不挂载共享库。
- **已观测的建筑占地。** 合法观测到的建筑尺寸和附属建筑几何可经显式共享库跨任务复用。这些是静态几何，操作前仍需查看当前建造点或放置预览。

### 3. 票据绑定的真实操作、原生节奏与空间记忆

- **操作走真实 UI。** 选择、命令卡激活、指定目标、生产与货物操作都经过真实选择和当前原生命令卡。共享操作预算至少为 334 ms，每秒最多三次；自动信息不消耗游戏操作。
- **票据绑定身份。** `SelectionTicket`、`ButtonTicket`、`TargetTicket`、`ProductionTicket` 和 `CargoTicket` 绑定 `pid`、64 位 `process_creation` FILETIME、`epoch`，以及对应的 generation 或 serial。
- **JSON 保持无损。** 在 JSON 边界，`scapi.wire_identity` 把 `process_creation` 编码为精确十进制字符串。UI 重绘抑制期间保留命令卡的 serial。
- **操作状态。** `enqueued` 表示操作已提交。移动、建造或生产的结果可通过后续游戏观察或事件查看。结果未知时，桥接返回 `outcome_unknown` 和 `automatic_retry: False`。
- **先预览，再点击。** `placement_preview` 读取待放置状态，返回所选锚点、Addon 占地、供电需求和状态，以及 `engine_click_point`。`AddonPlacementSearch` 每次扫描最多探测四个预览，优先选择与主建筑对齐的位置，邮箱暂忙时重新探测。`build_sites` 返回当前合法的建造起点。核验待定的 Land 目标后，还会返回所选飞行建筑的降落起点。 这些调用都是只读的。
- **放置网格。** 用 `Stage5.placement_grid(ticket)` 读取当前票据的视野网格。`G` 表示可见合法，`R` 表示受阻，`F` 表示已探索迷雾且隐藏条件仍待核验。将观察结果传给 `placement_raster(grid)` 可生成 base64 PNG。
- **命令卡时序与待定目标安全。** 依赖命令卡的请求最多等待 120 ms 让 HUD 行完成重绘，然后返回 `observation_pending`，且不扣除操作节奏。`pending_target` 会拦截无关的命令卡按钮，直到指定目标或经核验的 Cancel 清除待定状态。对原生处理器不支持排队的按钮设置 `queued=True` 会以 `SC_QUEUE_NOT_SUPPORTED` 明确拒绝。
- **记忆保留出处。** 感知迷雾的 `BuildingMemory` 保存最后观察到的建筑；持久化的 `TerrainReference` 以 `cells` 或最多 1,024 格的紧凑 16x16px `grid` 保存已探索地形。缺失格子和旧观察保持未知/历史状态。

### 4. 自动增量信息流与持久三段式发件箱

- **宿主推送。** `AutomaticInformation` 通过宿主推送快照和 RFC 6901 字段指针补丁。通过此信息流接收 `INFORMATION_OPS`。经 `ReadyRuntime.handle` 直接请求会返回 `information_is_automatic`。
- **视野内地形。** `screen_terrain` 和 `screen_terrain_creep` 描述当前视野，每个 16×16 像素格用一个字符表示。菌毯视图区分当前可见与上次观察到的菌毯。
- **持久事件。** `EventLog` 从持久化的 `Journal` 读取叙事、完成、核弹与小地图事件，提供序列号和游标，并报告溢出与缺口。
- **原生反馈。** 事件日志收录实际显示的 `ui_error` 与 `vespene_geyser_depleted` 文本。采集通过自己的游标确认已持久化的记录，游戏动作邮箱可继续使用。
- **小地图接触。** 视野外的敌方威胁在持续接触五秒后报告。`offscreen_non_enemy_contact` 将其他接触标为 `allied`、`rescuable` 或 `neutral`。 执行操作需使用相应的票据。
- **视野外己方受击。** 完全位于视野外的己方单位或建筑受击时，警报可返回小地图像素、由其推导的镜头目标，以及可选的不透明受击对象标记。同一对象的警报至少间隔两秒实际时间。
- **受控 Tips。** `TipsRuntime` 只根据合法观察到的公开名称与上下文解锁原版 Tips，并把“提供”与“已交付”分开记录。`reference_read(query=...)` 只搜索已向该配置提供过的 Tips，游标分页使结果页保持有界。
- **三段式交付。** `DeliveryOutbox` 通过 `enqueue` 持久化入队记录，通过 `receive` 确认接收，通过 `processed` 确认处理。崩溃后重放处理具有幂等性。

### 5. 角色隔离的双作用域经验笔记

- **玩家笔记。** 玩家可以修订自己的笔记。API 用 `player_authored_not_api_verified` 标记这类笔记的来源。
- **物理角色隔离。** `ExperienceStore` 与 `execute_role_experience` 为 `interaction`、`tactics` 和 `operator` 维护彼此独立的笔记，各自拥有数据库和配置身份。
- **两个显式作用域。** `episode` 与 `global` 保持为独立存储。`promote` 把已验证的对局笔记移入已配置的全局笔记并删除对局副本，直接写入的全局记录仍保留在该作用域；`isolated_scope` 完全禁用全局经验。
- **可修订操作。** 角色边界支持 `record`、`revise`、`refute`、`promote`、`delete` 与 `list`，并带修订检查和有界分页。
- **按需读取全局经验。** 通过带 `author_role` 的 `list(scope='global')` 或指定读取获取全局经验。交付依据实际观察到的名称或作者提供的 ID。
- **离线维护。** `tools/role_experience_cli.py` 从标准输入接收一个 JSON 请求，可在不连接游戏的情况下维护全局笔记；对局写入需要已连接的对局。

### 6. 有界 x86 桥接、生命周期许可与经核验的非破坏性撤离

- **目标版本与默认 ABI。** 适配器面向 `D:/Starcraft/starcraft.exe` 的 StarCraft 1.05 x86。默认 **v61 / ABI 27** 使用 676 字节的 `ScapiState`。
- **离线、有界构建。** `tools/build_native.py` 使用现有的 32 位 x86 TinyCC 构建，拒绝覆盖已有输出，持有构建目录锁，并校验每个 loader 中嵌入的精确 UTF-16LE DLL 路径白名单。
- **准备与产物。** `prepare_loader_runtime` 对已批准的 loader 副本执行身份检查与挂起进程令牌预检。`build_episode_candidate` 生成不可变的逐对局镜像与精确路径 loader，全程不连接游戏。
- **宿主门控的生命周期。** `Lifecycle` 许可要求显式的静默证明、绑定已核验会话、把菜单输入限制在 334 ms 节奏并执行存档冷却。既有人类暂停与 `menu_open` 状态始终归人类所有。
- **核验撤离。** `NativeCleanupAttempt` / `verify_native_cleanup` 核验 73 段原始代码、5 段小地图 ping ABI、IAT 还原与原生标志清零。通过 `fully_withdrawn=True` 确认撤离完成。验证器识别当前 v61，以及 v60、v59、v58、v57、v56、v55、v54、v53、v52、v51 和 v49 旧候选。
- **光标恢复与可移植性。** 单一所有者等待器监视对应的游戏进程，游戏退出后尝试一次 `SPI_SETCURSORS` 重置。Python API 使用 64 位 Python 3.12 标准库，独立于模型和 UI。

### 诊断与许可

- **可见阶段诊断。** 使用可选的 **v50 / ABI 28** 可见阶段诊断时，需配套的构建产物和客户端。
- **许可。** 项目自有代码采用 AGPL-3.0-only。第三方材料保留其原始条款，见 [NOTICE.md](../NOTICE.md)。
- **从这里开始。** [README](../README.md) · [API 集成](API.md) · [AI 接入指南](AI_INTEGRATION_GUIDE.md) · [API 参考](API_REFERENCE.md)

<a name="traditional-chinese"></a>

## 繁體中文

[English](#english) · [简体中文](#simplified-chinese) · [繁體中文](#traditional-chinese)

`scapi/` 依照人類玩家的感知與操作邊界設計。它從可見 HUD 學習，透過遊戲 UI 選取 1–12 個單位並使用命令卡操作，同時記錄觀察來源。`native/` 中的 x86 橋接擷取遊戲畫面與 HUD，`tools/` 提供宿主工具。

### 1. 目前視野、選取單位與歷史觀察

- **目前視野。** `observe_view` 傳回目前視野中的遊戲區域。戰爭迷霧、地形遮擋、隱形與遁地偵測決定哪些內容可見。
- **選取後的精確值。** 在遊戲 UI 中實際選取單位後，`current_selection` / `selected_panel` 提供精確的即時生命值與護盾值，以及己方單位的能量值。
- **迷霧中的歷史記錄。** 目前處於迷霧中的建築與資源記錄最後一次觀察時間。
- **未知欄位。** API 使用 `None`、`unknown` 或 `?` 表示未知值。
- **己方單位總覽。** `own_units` 列出全圖目前的己方實體。符合條件的單位可帶有 `stationary_s`，根據遊戲未暫停時對未裝載單位的新觀察，估算所觀察到的位置維持不變的時長，並按 `15`、`30`、`60`、`120`、`180`、`300` 或 `600` 秒分級。
- **可見地圖線索。** 可信宿主可提供經過核驗的遊戲畫面，讀取實際顯示的小地圖，或用既有樣本比對迷霧中的建築外觀。比對結果仍帶不確定性。己方概覽也會報告工人攜帶的符合條件的任務物品，有依據時可沿運輸單位給出位置。

### 2. 兩秒 HUD 漸進學習

- **從即時 HUD 學習。** 基礎 API 在遊戲中學習單位名稱、可見屬性、武器、升級等級、技能及建造選項。
- **單一對象，停留兩秒。** 選取單一單位或建築並保持可見兩秒（`details_wait_ms`），即可學習其可見細節。選取對象或可見規則改變時重新計時。
- **已完成己方單位的命令卡。** 兩秒停留也可讀取可見的命令卡技能標籤，按單位類型儲存技能名稱，並學習本關允許的 `build_options`。目前命令卡顯示礦物、瓦斯、人口與能量消耗、遊戲提供的按鈕停用原因，以及分組顯示的生產和研究選項。
- **編組命令卡。** 同時選取 2–12 個同類型己方單位，穩定停留兩秒後，可學習它們共用的可見命令卡標籤。
- **偵測器狀態。** HUD 狀態文字精確符合 `"Detector"` 時儲存 `detector: True`，其餘情況標記為未知。
- **兩種知識模式。** `official_standard` 可掛載呼叫端明確提供、已核驗的共享靜態庫，用於跨官方地圖重用，並可跨任務合併已觀察到的單位能力，把目前任務卡上不再出現的選項標記為 `unavailable_in_current_mission`；升級等級和任務 `build_options` 仍按對局隔離。`isolated_scope` 把所有學習限制在對局資料庫內，不掛載共享庫。
- **已觀測的建築佔地。** 合法觀測到的建築尺寸和附屬建築幾何可經明確指定的共享庫跨任務重用。這些是靜態幾何，操作前仍需查看目前建造點或放置預覽。

### 3. 票據綁定的真實操作、原生節奏與空間記憶

- **操作走真實 UI。** 選擇、命令卡啟用、指定目標、生產與貨物操作都經過真實選擇和目前原生命令卡。共享操作預算至少為 334 ms，每秒最多三次；自動資訊不消耗遊戲操作。
- **票據綁定身分。** `SelectionTicket`、`ButtonTicket`、`TargetTicket`、`ProductionTicket` 和 `CargoTicket` 綁定 `pid`、64 位元 `process_creation` FILETIME、`epoch`，以及對應的 generation 或 serial。
- **JSON 保持無損。** 在 JSON 邊界，`scapi.wire_identity` 把 `process_creation` 編碼為精確十進位字串。UI 重繪抑制期間保留命令卡的 serial。
- **操作狀態。** `enqueued` 表示操作已提交。移動、建造或生產的結果可透過後續遊戲觀察或事件查看。結果未知時，橋接傳回 `outcome_unknown` 和 `automatic_retry: False`。
- **先預覽，再點擊。** `placement_preview` 讀取待放置狀態，傳回所選錨點、Addon 佔地、供電需求與狀態，以及 `engine_click_point`。`AddonPlacementSearch` 每次掃描最多探測四個預覽，優先選擇與主建築對齊的位置，信箱暫時忙碌時重新探測。`build_sites` 傳回目前合法的建造起點。核驗待定的 Land 目標後，還會傳回所選飛行建築的降落起點。 這些呼叫都是唯讀的。
- **放置網格。** 用 `Stage5.placement_grid(ticket)` 讀取目前票據的視野網格。`G` 表示可見合法，`R` 表示受阻，`F` 表示已探索迷霧且隱藏條件仍待核驗。將觀察結果傳給 `placement_raster(grid)` 可產生 base64 PNG。
- **命令卡時序與待定目標安全。** 依賴命令卡的請求最多等待 120 ms 讓 HUD 列完成重繪，然後傳回 `observation_pending`，且不扣除操作節奏。`pending_target` 會攔截無關的命令卡按鈕，直到指定目標或經核驗的 Cancel 清除待定狀態。對原生處理常式不支援排隊的按鈕設定 `queued=True` 會以 `SC_QUEUE_NOT_SUPPORTED` 明確拒絕。
- **記憶保留出處。** 感知迷霧的 `BuildingMemory` 儲存最後觀察到的建築；持久化的 `TerrainReference` 以 `cells` 或最多 1,024 格的緊湊 16x16px `grid` 儲存已探索地形。缺失格子和舊觀察保持未知/歷史狀態。

### 4. 自動增量資訊流與持久三段式寄件匣

- **宿主推送。** `AutomaticInformation` 透過宿主推送快照和 RFC 6901 欄位指標補丁。透過此資訊流接收 `INFORMATION_OPS`。經 `ReadyRuntime.handle` 直接請求會傳回 `information_is_automatic`。
- **視野內地形。** `screen_terrain` 和 `screen_terrain_creep` 描述目前視野，每個 16×16 像素格用一個字元表示。菌毯視圖區分目前可見與上次觀察到的菌毯。
- **持久事件。** `EventLog` 從持久化的 `Journal` 讀取敘事、完成、核彈與小地圖事件，提供序號與游標，並報告溢位與缺口。
- **原生回饋。** 事件日誌收錄實際顯示的 `ui_error` 與 `vespene_geyser_depleted` 文字。擷取透過自己的游標確認已持久化的記錄，遊戲操作信箱可繼續使用。
- **小地圖接觸。** 視野外的敵方威脅在持續接觸五秒後報告。`offscreen_non_enemy_contact` 將其他接觸標為 `allied`、`rescuable` 或 `neutral`。 執行操作須使用相應的票據。
- **視野外己方受擊。** 完全位於視野外的己方單位或建築受擊時，警報可傳回小地圖像素、由其推導的鏡頭目標，以及選用的不透明受擊物件標記。同一物件的警報至少間隔兩秒實際時間。
- **受控 Tips。** `TipsRuntime` 只根據合法觀察到的公開名稱與脈絡解鎖原版 Tips，並把「提供」與「已交付」分開記錄。`reference_read(query=...)` 只搜尋已向該設定提供過的 Tips，游標分頁使結果頁保持有界。
- **三段式交付。** `DeliveryOutbox` 透過 `enqueue` 持久化入佇列記錄，透過 `receive` 確認接收，透過 `processed` 確認處理。當機後重播處理具有等冪性。

### 5. 角色隔離的雙作用域經驗筆記

- **玩家筆記。** 玩家可以修訂自己的筆記。API 用 `player_authored_not_api_verified` 標記這類筆記的來源。
- **實體角色隔離。** `ExperienceStore` 與 `execute_role_experience` 為 `interaction`、`tactics` 和 `operator` 維護彼此獨立的筆記，各自擁有資料庫和設定身分。
- **兩個明確作用域。** `episode` 與 `global` 保持為獨立儲存。`promote` 把已驗證的對局筆記移入已設定的全域筆記並刪除對局副本，直接寫入的全域記錄仍保留在該作用域；`isolated_scope` 完全停用全域經驗。
- **可修訂操作。** 角色邊界支援 `record`、`revise`、`refute`、`promote`、`delete` 與 `list`，並帶修訂檢查和有界分頁。
- **按需讀取全域經驗。** 透過帶 `author_role` 的 `list(scope='global')` 或指定讀取取得全域經驗。交付依據實際觀察到的名稱或作者提供的 ID。
- **離線維護。** `tools/role_experience_cli.py` 從標準輸入接收一個 JSON 請求，可在不連線遊戲的情況下維護全域筆記；對局寫入需要已連線的對局。

### 6. 有界 x86 橋接、生命週期許可與經核驗的非破壞性撤離

- **目標版本與預設 ABI。** 適配器面向 `D:/Starcraft/starcraft.exe` 的 StarCraft 1.05 x86。預設 **v61 / ABI 27** 使用 676 位元組的 `ScapiState`。
- **離線、有界建置。** `tools/build_native.py` 使用現有的 32 位元 x86 TinyCC 建置，拒絕覆寫既有輸出，持有建置目錄鎖，並驗證每個 loader 中嵌入的精確 UTF-16LE DLL 路徑白名單。
- **準備與產物。** `prepare_loader_runtime` 對已批准的 loader 副本執行身分檢查與暫停處理程序權杖預檢。`build_episode_candidate` 產生不可變的逐對局映像與精確路徑 loader，全程不連線遊戲。
- **宿主閘控的生命週期。** `Lifecycle` 許可要求明確的靜止證明、綁定已核驗工作階段、把選單輸入限制在 334 ms 節奏並執行存檔冷卻。既有人類暫停與 `menu_open` 狀態始終歸人類所有。
- **核驗撤離。** `NativeCleanupAttempt` / `verify_native_cleanup` 核驗 73 段原始程式碼、5 段小地圖 ping ABI、IAT 還原與原生旗標歸零。透過 `fully_withdrawn=True` 確認撤離完成。驗證器辨識目前 v61，以及 v60、v59、v58、v57、v56、v55、v54、v53、v52、v51 與 v49 舊候選。
- **游標恢復與可攜性。** 單一擁有者等待器監視對應的遊戲處理程序，遊戲結束後嘗試一次 `SPI_SETCURSORS` 重設。Python API 使用 64 位元 Python 3.12 標準函式庫，獨立於模型與 UI。

### 診斷與授權

- **可見階段診斷。** 使用選用的 **v50 / ABI 28** 可見階段診斷時，需搭配對應的建置產物與用戶端。
- **授權。** 專案自有程式碼採用 AGPL-3.0-only。第三方材料保留其原始條款，見 [NOTICE.md](../NOTICE.md)。
- **從這裡開始。** [README](../README.md) · [API 串接](API.md) · [AI 串接指南](AI_INTEGRATION_GUIDE.md) · [API 參考](API_REFERENCE.md)
