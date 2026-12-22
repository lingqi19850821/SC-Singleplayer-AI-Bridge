# Feature Overview

[English](#english) · [简体中文](#simplified-chinese) · [繁體中文](#traditional-chinese)

> **Beta for original StarCraft 1.05 x86.** Use an absolute local drive path to `StarCraft.exe` under 260 characters. Spaces and Chinese folder names are supported. MOD compatibility is unverified.
>
> **Beta 版，适用于原版 StarCraft 1.05 x86。** 请选择长度小于 260 个字符、带本地盘符的 `StarCraft.exe` 绝对路径。支持空格和中文目录。MOD 兼容性未经验证。
>
> **Beta 版，適用於原版 StarCraft 1.05 x86。** 請選取長度小於 260 個字元、含本機磁碟機代號的 `StarCraft.exe` 絕對路徑。支援空格和中文目錄。MOD 相容性未經驗證。

Documentation: [README](../README.md) · [API integration](API.md) · [AI integration guide](AI_INTEGRATION_GUIDE.md) · [API reference](API_REFERENCE.md) · [Third-party notices](../NOTICE.md)

<a name="english"></a>

## English

[English](#english) · [简体中文](#simplified-chinese) · [繁體中文](#traditional-chinese)

The native bridge samples the game view and HUD. The Python API separates what is on screen, what the player owns, and what the agent has learned. This overview describes the current source. Use [API.md](API.md) for the host contract and [API_REFERENCE.md](API_REFERENCE.md) for signatures.

In `player_runtime` and `player_authored`, `player` refers to the AI playing the game. The host is the application managing the game process and model session.

### 1. What the AI Can See (Viewport, Selection & Fog Memory)

- **Current view.** `observe_view` covers the playable area above the HUD. Fog, terrain, cloaking and burrowing limit what appears. A fogged building or resource retains its last observation and timestamp. A missing field, `None`, `unknown` or `?` can mean the value is unavailable. Use zero only when reported.
- **Selection.** `current_selection` and `selected_panel` reflect an actual selection. A single selection gives the current HP and shields shown by the panel, and energy for your own units. The unit can leave the camera view while the panel stays open.
- **Geometry and movement.** `bounds_px` gives inclusive pixel distances from the center in the order left, top, right, bottom. Placement and click tests are separate. For a moving enemy seen in consecutive samples, `motion` can give `dx`, `dy`, `dt_ms` and `dir`. These describe the observed displacement. A one-based `player_slot` refers to the game's player and color legend.
- **Own roster.** `own_units` includes off-screen units, buildings and mission items. `position_basis` tells you when a position refers to a carrier or a work site. For mobile units whose position stays unchanged during unpaused play, `stationary_s` uses buckets of 15, 30, 60, 120, 180, 300 and 600 seconds. It excludes loaded, gathering, constructing and repairing units. A stationary unit may still be busy.

#### Workers and buildings

- **Gathering.** `gathering` is `mineral` or `gas` through travel, waiting, gathering and return. With `position_basis` set to `gathering_site`, the position is the resource center or `null` if unknown. Worker assignments can remain historical offscreen. With timed observations, centering a receiving base reveals `gatherers` in stages. The initial number of assigned workers sets a delay of one second per full ten. A longer observation can report a combined estimate after one second. Exact mineral and gas counts then update while centered. See [timing and compatibility](API_REFERENCE.md#depot-sight).
- **Construction.** An approaching SCV reports its own position. While `constructing` is true, `position_basis` becomes `construction_site` and movement around the building is suppressed. The roster links the SCV's `construction_target` and the building's `builder` through entity tokens. Ordinary position reporting resumes when construction stops.
- **Repair.** Each SCV has `repairing` only while actively repairing. When that flag disappears from a fresh observation of the same worker, repair has stopped. The reason, target health and worker's next job require separate evidence.
- **Appearance.** `building_appearance` can include `damage_effect_count` and `construction_stage` (`in_progress` or `finishing`). A canceled upgrade can also look like it is finishing.
- **Larvae.** On each visible own Hatchery, Lair or Hive, `larva_count` counts attached larvae, including a confirmed zero. Omission means unknown. Some of those larvae may be outside the selectable area. Individual larva coordinates are withheld.
- **Optional visual frame clues** — If your host supplies a verified 640×480 game frame, helper utilities can read color markers from the displayed minimap (`read_minimap_display`) or compare fogged building silhouettes against previously learned samples (`fog_appearance`). Visual matches are explicitly treated as tentative clues rather than ground truth.

### 2. Learning Unit Capabilities from the HUD (2-Second Dwell)

Watch the selected unit's panel to learn its capabilities. Repeated reads do not restart the timer.

- **Single selection.** Keep a legal single selection and a stable panel for `details_wait_ms` (normally two seconds). The camera can move. A different selection or a change to the relevant visible rules can require a fresh interval. `unlearned` marks a pending observation. The API records `detector` only when it reads the literal “Detector” label.
- **Partial learning.** A foreign panel can teach visible stats, weapons and upgrades. Enemy energy stays private. Once those facts are learned, `partial_learned` can remain without prompting another observation. Only a normal own command card can complete that knowledge (`fully_known`) with skills and applicable `build_options`.
- **Own upgrades.** A knowledge lookup separates completed levels in `own_upgrades` from older observed numbers. Learned values for a matching level are available immediately.
- **Power and burrowing.** A first encounter with an unpowered building can teach stats. Once power returns, hold a stable selection again to learn the normal card. A `temporary_card` shows the current controls and preserves previously learned capabilities.
- **Eggs.** Learn Larva and ordinary Egg once each. For the selected own Egg, read `hatching_target` and `work_progress.percent` when available on the panel. Both belong to that Egg at that moment.
- **Live command card & group selection** — For completed owned units, the live command card reports mineral, gas, supply, and energy costs, native disabled-button requirement text, and separate production vs. research option groups. Selecting 2–12 owned units of the same type for two seconds learns their shared command-card labels (without overwriting individual unit stat signatures).
- **Observed building footprints** — Once a building or Terran Addon has been legitimately observed, its static tile/pixel dimensions can be remembered. Agents should still check live `build_sites` or `placement_preview` before placing a structure.
- **Knowledge sharing modes:**

| Mode | Shared across missions | Kept isolated per episode | Typical use |
| --- | --- | --- | --- |
| `official_standard` | Verified static unit stats, weapons, skills, supply facts, building footprints, and cross-mission capability unions (missing research and upgrade buttons remain unverified on current-mission rows, other absent options may be listed as `unavailable_in_current_mission`) | Current upgrade levels and mission-specific `build_options` | Playing through a multi-mission official campaign with an explicitly attached shared knowledge DB |
| `isolated_scope` | Nothing (no shared DB attached) | All learned facts stay inside the single-episode database | Standalone single-map runs, testing, or strict zero-prior benchmarks |

### 3. Real UI Actions, Placement Previews & Spatial Memory

- **Action pacing.** Camera moves, selection (1–12 units), buttons, targeting, production and cargo actions share a minimum interval of **334 ms**. Background observations do not spend this budget.
- **Workers.** Use `select_at(gathering="mineral")` or `select_at(gathering="gas")` alone to select one random eligible own worker in view. Ordinary clicks and boxes still use real bodies. A worker crossing the box may join your group. Check the actual members before ordering.
- **Larvae.** `select_at(larva_of=base_token)` selects one random eligible larva from that visible own base only. Use its Select Larva button for the brood. `select_same_type(larva=True)` selects up to 12 across the current view, including eligible orphans. Read the new selection and card before issuing a separate production action.
- **Identity check.** For `select_at(entity_token=token)`, `expected_selection_unconfirmed` with `command_sent=True` means the click occurred but membership could not be confirmed. Inspect the selection before continuing.
- **Session-bound action tokens (`*Ticket`)** — `SelectionTicket`, `ButtonTicket`, `TargetTicket`, `ProductionTicket`, and `CargoTicket` bind `pid`, the 64-bit `process_creation` FILETIME (serialized losslessly as a decimal string via `scapi.wire_identity`), `epoch`, and the active selection/card serial so delayed commands cannot misfire after the UI state changes.
- **Clear action outcomes & card guards** — `enqueued` confirms that an order entered the UI; check subsequent observations or events to verify movement, construction, or production. If delivery cannot be confirmed, the bridge returns `outcome_unknown` (`automatic_retry: False`) so the host does not blindly duplicate commands. During transient HUD redraws, card requests wait up to 120 ms before returning `observation_pending` without charging the 334 ms cadence. Active targeting (`pending_target`) blocks unrelated command-card buttons until resolved or canceled, and passing `queued=True` to a button that cannot queue is rejected (`queue_not_supported_on_button` / native `SC_QUEUE_NOT_SUPPORTED`).
- **Building sites, addon search & placement grids** — Read-only helpers let an agent inspect valid construction starts or flying-building landing spots (`build_sites`), check a pending placement's anchor, Addon geometry, power state, and `engine_click_point` (`placement_preview`), or explicitly probe up to four candidate Terran addon positions per scan (`AddonPlacementSearch`). Automatic feedback presents the full placement grid for the combined footprints without ranking sites. Hosts can also read the viewport placement grid via `Stage5.placement_grid(ticket)` (`G` = visibly valid, `R` = blocked, `F` = explored fog with unverified hidden blockers) and render it into a base64 PNG with `placement_raster(grid)`.
- **Fog-aware spatial memory** — `BuildingMemory` tracks last-seen structures under fog, and `TerrainReference` stores explored map terrain as `cells` or compact 16×16 px `grid` slices (up to 1,024 tiles per read), keeping unexplored areas marked unknown.

### 4. Automatic Battlefield Stream & Crash-Safe Delivery

- **Delivery.** `AutomaticInformation` emits snapshots and JSON Pointer patches. For `INFORMATION_OPS`, `ReadyRuntime.handle` returns `information_is_automatic`. Consume the stream and apply patches in order. `ObservationDelivery` can merge intermediate position changes while preserving ordered events and state changes.
- **Timing.** During bursts, `ObservationSchedule` checks change hints at 100 ms and schedules position updates at 300 ms. Quiet periods use configured intervals. These are scheduling targets. Hints alone supply no observations.
- **Live viewport terrain & creep** — Publishes `screen_terrain` and `screen_terrain_creep` at one character per 16×16 px viewport cell, distinguishing live visible creep from previously observed fog creep.
- **Visible losses.** `visible_death` requires confirmed lethal damage on screen to an own or enemy unit or building. It includes a visible point except for larvae. Loading, entering fog or disappearing alone never establishes a death.
- **Unit effects.** `visible_states` can include `locked_down`, `irradiated`, `defensive_matrix`, `stasis_field` and `plagued`. Radiation can endanger nearby units as the affected unit moves. The API supplies no hidden timer or damage radius.
- **Ground remains.** `ground_remains` reports visible traces by appearance and map pixel, with two building rubble sizes. These screen-only graphics are nonblocking and untargetable. Current building observations are separate from the recorded enemy sightings and their player slots.
- **Area effects.** `visible_effects` lists `dark_swarm`, `psionic_storm` and `recall` independently, even on empty ground or when overlapping. `visible_bounds_px` gives the inclusive map-pixel rectangle around the visible graphic, clipped to the view. A Recall graphic can appear at either end and gives no caster, team or confirmation that units moved. Brief effects can fall between observations.
- **Fast units.** `projectile:"scarab"` follows ordinary position updates. A short flight can pass between samples. Launched Interceptors have no individual positions. Neither type requires learning.

#### Reading the Interceptor grid

`interceptors` groups visible launched fighters by relation. For example, `{"enemy":{"count":4,"cells":[1,5,9],"cell_counts":[1,0,0,0,2,0,0,0,1],"trend":"W"}}` gives one fighter at top left, two in the center and one at bottom right. The recent majority heading was west. An automatic `trend` may also be `mixed` or absent when direction is unknown. Each fighter counts once. Occupied cells are sorted and listed once. Fighters in the hangar are excluded.

```text
1  2  3
4  5  6
7  8  9
```

#### Events and delivery receipts
- **Durable game events (`EventLog` / `Journal`)** — Captures mission dialogue/objectives, completions, nuclear alerts, displayed HUD error messages (`ui_error`), and depleted-geyser notices (`vespene_geyser_depleted`) with sequence cursors and gap/overflow detection, without occupying the action mailbox.
- **Visible weapon impacts.** On-screen `own_under_attack` reports `weapon.name` for visible impacts. New captures omit verified spell hotkeys, as in `Psionic Storm`. The attacker remains unidentified.
- **Off-screen contacts.** Enemy contact must persist for `contact_wait_ms` (normally five seconds). `offscreen_non_enemy_contact` covers `allied`, `rescuable` and `neutral` contacts. Off-screen `own_under_attack` alerts include a minimap pixel, camera target and victim type when available, omit the victim ID and unseen attacker and are spaced at least two seconds apart per victim.
- **Tips.** `TipsRuntime` unlocks guidance from observed evidence. `reference_read(query=...)` searches previously offered Tips. The flight guidance requires a visible launched fighter. A Carrier sighting alone is insufficient.
- **Receipts.** Use `DeliveryOutbox` in order, `enqueue` → `receive` → `processed`. Confirm processing only after the recipient has handled the information. Keep receipts through reconnects.

### 5. Role-Separated Agent Experience Notebooks

- **Agent notes vs. API facts** — AI roles can write, revise, refute, promote, delete, and list their own strategy or lessons-learned notes. Every note is tagged `player_authored_not_api_verified` so self-written agent hypotheses are never mistaken for verified game state.
- **Scopes.** `ExperienceStore` and `execute_role_experience` keep `interaction`, `tactics` and `operator` notes separate. Each has an `episode` notebook. With a shared store, `promote` moves the latest revision to `global` and removes the episode copy. Its authorship and verification status stay unchanged. In `isolated_scope` with no shared store, global operations are unavailable.
- **Offline access.** Read global notes on demand with `list(scope='global', author_role=...)` or by ID. [`tools/role_experience_cli.py`](../tools/role_experience_cli.py) reads a single JSON request from standard input and can inspect or maintain global notes without starting a game.

### 6. Native Bridge Safety, Lifecycle & Verified Unload

- **Game path.** Select the original 1.05 x86 `StarCraft.exe` again after moving it. An explicit path takes precedence over `SCAPI_GAME_EXE`, then `D:/Starcraft/starcraft.exe`. `scapi.game_install.NATIVE_LOADER_SUPPORTS_SELECTED_PATH` is true. `inspect_game_install(...).version_matches` is advisory.
- **Build.** `tools/build_native.py` uses local 32-bit TinyCC, locks its output directory and refuses overwrites. Each loader is bound to its DLL's full path. `build_episode_candidate` creates a fresh pair for another episode. Keep the Python package and native tools together. The default build is **v69 / ABI 27**. Older **v63 / ABI 27** builds may lack `SCAPI_HarvestV1`, `SCAPI_LarvaV1` or `SCAPI_VisibleEffectsV1`.
- **Installation.** `prepare_loader_runtime` checks identity and access before loading. The v69 loader takes `PID ABSOLUTE_BUILT_DLL SELECTED_GAME_EXE` and verifies both paths. The bridge checks the image base `0x400000`, a call site, a single matching `SWarClass` window and the expected import table. A late failure can leave a resident bridge with actions disabled. If the result is uncertain, inspect the session before proceeding. Never load a second copy.
- **Menus and exit.** `Lifecycle` checks ownership and pending actions, with a 334 ms menu interval and a 300-second save cooldown. Respect a player pause. If the cursor watcher starts, it attempts one Windows `SPI_SETCURSORS` reset when the game process exits.
- **Withdrawal.** Use `NativeCleanupAttempt` and `verify_native_cleanup` to check hooks, import entries and flags. Require `fully_withdrawn=True` before reporting restoration. The default protocol uses a 676-byte `ScapiState`. Verification covers 74 original code spans and 5 minimap-ping ABI spans. It recognizes v69 and previous v49 and v51–v68 candidates. The v50 / ABI 28 diagnostic build falls outside this verifier.
- **License.** Project code is AGPL-3.0-only. See [NOTICE.md](../NOTICE.md).

---

<a name="simplified-chinese"></a>

## 简体中文

[English](#english) · [简体中文](#simplified-chinese) · [繁體中文](#traditional-chinese)

原生桥接采集游戏画面和操作面板。Python API 分别提供当前视野、己方名单和已学知识。本页介绍当前源码的行为。宿主接入约定见 [API.md](API.md)，调用签名见 [API_REFERENCE.md](API_REFERENCE.md)。

*（命名说明：源码与接口中的 `player_runtime`、`player_authored` 等带有 `player` 的名称，均指代通过本 API 操作游戏的 AI 角色，而“宿主 / host”指代你编写的外部控制与会话程序。）*

### 1. AI 能看到什么（当前视野、选中详情与迷雾记忆）

- **当前画面。** `observe_view` 覆盖操作面板上方的游戏区域。迷雾、地形、隐形和钻地会影响可见性。迷雾中的建筑和资源保留上次观察结果和时间。字段缺失、`None`、`unknown` 或 `?` 都可能表示未知。只有明确报出零时才按零处理。
- **实际选区。** `current_selection` 和 `selected_panel` 反映游戏中的真实选择。单选后可读面板上的当前生命、护盾和己方单位能量。只要面板还在，镜头可以移开。
- **尺寸与移动。** `bounds_px` 依次给出从中心到左、上、右、下边缘的像素距离，包含边缘。建造占地和点击命中另行判断。连续两次看到同一敌人移动时，`motion` 可给出 `dx`、`dy`、`dt_ms` 和 `dir`，只描述已经观察到的位移。`player_slot` 从 1 起算，可对照本局玩家和颜色表。
- **己方名单。** `own_units` 包括屏外单位、建筑和任务物品。`position_basis` 标明坐标是否指向载体或工作地点。未暂停时，非建筑单位位置持续不变，`stationary_s` 按 15、30、60、120、180、300、600 秒分档。已装载、采集、施工和维修的单位除外。停在原地也可能正在执行任务。

#### 工人和建筑

- **采集。** 前往、等待、采集和送还期间，`gathering` 为 `mineral` 或 `gas`。`position_basis` 为 `gathering_site` 时，位置指向资源中心，未知时为 `null`。屏外保留上次观察到的采集状态。启用分时观察后，镜头中心落在交资源的基地上时，按开始观察时的工人总数，每满十人需一秒。等候超过一秒时，第一秒可先给出整十总数下界。时间到后，`gatherers` 分别给出采矿、采气人数，持续居中时随变化更新。[计时和兼容说明](API_REFERENCE.md#depot-sight)
- **施工。** SCV 前往工地时报告自身位置。开工后 `constructing` 为真，`position_basis` 变为 `construction_site`，不再逐次报告绕楼移动。名单中，工人的 `construction_target` 和建筑的 `builder` 通过实体标识互相指向。停工后恢复常规位置报告。
- **维修。** 每名 SCV 只在实际维修时带有 `repairing`。同一名工人的新观察中该标记消失，表示维修已停止。停止原因、目标是否满血、工人是否空闲都需另行确认。
- **建筑外观。** `building_appearance` 可含受损特效数 `damage_effect_count` 和施工外观 `construction_stage`。取值为施工中 `in_progress` 或收尾 `finishing`。取消升级也可能出现收尾外观。
- **幼虫。** 屏内每座己方孵化场、虫穴或蜂巢的 `larva_count` 表示实际隶属的幼虫数。明确为零与字段缺失有区别，缺失表示未知。其中部分幼虫可能在可选范围外。接口不逐条提供幼虫坐标。
- **可选画面线索辅助** —— 若宿主提供经校验的 640×480 游戏画面帧，辅助工具可读取小地图色块标记（`read_minimap_display`）或将迷雾建筑外观与已学样本比对（`fog_appearance`）；此类视觉匹配结果均明确标为推测线索而非确定事实。

### 2. 从 HUD 面板渐进学习（选中停留 2 秒）

保持单选，观察操作面板即可学习。重复读取不会重新计时。

- **单选观察。** 保持有效单选和面板稳定，达到 `details_wait_ms`（通常为两秒）即可学习。镜头可以移开。改选或相关可见规则改变后可能需要重新计时。`unlearned` 标记仍需观察的对象。只有面板明确出现 “Detector” 字样时才记录 `detector`。
- **部分学习。** 非己方面板能教会可见属性、武器和升级等级。敌方能量不公开。学完这些信息后，`partial_learned` 可以保留，接口不再反复催学。只有己方常规命令卡能补全技能和适用的 `build_options`，达到 `fully_known`。
- **己方攻防。** 查询知识时，`own_upgrades` 提供本局已完成的等级。数值按类型、等级和当前规则复用，历史数值保留当时等级。
- **供电与钻地。** 首次遇到断电建筑可先学属性。复电后再保持单选，补学常规命令卡。`temporary_card` 反映当前可见操作，保留已学的常规能力。
- **蛋。** 幼虫和普通蛋各学一次。单选己方蛋时，按面板可见信息读取 `hatching_target` 和 `work_progress.percent`。两者仅描述这枚蛋当前的孵化任务。
- **实时命令卡与编组学习** —— 选中已完工的己方单位时，当前命令卡会提供按钮所需的矿物/瓦斯/人口/能量消耗、原生禁用原因文本，并把生产与研究选项分组呈现。同时选中 2–12 个同类型己方单位停留满 2 秒，可学习它们共有的命令卡按钮名称（不会覆盖单体精确属性签名）。
- **建筑占地几何记忆** —— 合法观察到的建筑尺寸及人族附属建筑（Addon）几何信息可作为静态占地保存，但实际下令建造前仍需查询实时 `build_sites` 或 `placement_preview`。
- **两种知识库模式对比：**

| 模式 | 跨关卡共享内容 | 单局独立隔离内容 | 适用场景 |
| --- | --- | --- | --- |
| `official_standard` | 经校验的单位静态属性、武器、技能、人口占用、建筑占地，以及跨关合并的单位能力（研究和升级按钮消失不能证明本关禁用，本关未确认的历史研究项列在 `unverified_in_current_mission`，其他缺项仍可标为 `unavailable_in_current_mission`） | 当前升级等级与本关专属 `build_options` | 挂载共享知识库连续攻关官方标准战役 |
| `isolated_scope` | 无（不挂载任何跨局共享库） | 全部学习记录仅保存在当局数据库内 | 单图独立测试、基准评估或严格零先验实验 |

### 3. 真实界面操作、建造预览与空间记忆

- **操作间隔。** 移动镜头、选择 1–12 个单位、按按钮、指定目标、生产和装卸共用 **334 毫秒**最短间隔。后台观察不占用操作额度。
- **选择工人。** 单独用 `select_at(gathering="mineral")` 或 `select_at(gathering="gas")` 可随机选中屏内一名符合条件的己方工人。普通点击和框选仍按实体实际位置判定。路过的工人可能被框入，下令前先核对选区成员。
- **选择幼虫。** `select_at(larva_of=base_token)` 只从指定的屏内己方基地随机单选一条可选幼虫。用该基地的 Select Larva 按钮选本窝。`select_same_type(larva=True)` 在当前画面跨基地选择至多 12 条，包括仍可选的孤立幼虫。拿到新选区和命令卡后，再单独下生产命令。
- **核对身份。** 使用 `select_at(entity_token=token)` 时，若返回 `expected_selection_unconfirmed` 和 `command_sent=True`，表示点击已发生，选中对象尚未确认。先核对选区再继续。
- **防过期的会话操作凭证（`*Ticket`）** —— `SelectionTicket`、`ButtonTicket`、`TargetTicket`、`ProductionTicket` 与 `CargoTicket` 绑定了 `pid`、64 位进程创建时间 `process_creation`（跨 JSON 时由 `scapi.wire_identity` 无损编码为十进制字符串）、`epoch` 及面板序号，防止延迟指令在选区变化或换局后误触发。
- **明确的执行状态与面板保护** —— 返回 `enqueued` 代表指令已送入界面，后续移动、建造或生产结果通过观察与事件确认；若无法确认执行结果则返回 `outcome_unknown`（`automatic_retry: False`），避免宿主盲目重发导致重复操作。HUD 重绘未稳时，依赖命令卡的请求最多等待 120 ms 后返回 `observation_pending` 且不扣减操作冷却；处于待指定目标状态（`pending_target`）时会拦截无关命令卡按钮，直到完成点选或确认取消；对不支持排队的按钮传 `queued=True` 会直接拒绝（公开层 `queue_not_supported_on_button` / 原生码 `SC_QUEUE_NOT_SUPPORTED`）。
- **选址查询、附属建筑探测与网格渲染** —— 提供只读选址辅助：`build_sites` 查询当前合法建造起点与飞行建筑降落起点；`placement_preview` 返回待放置建筑的锚点、Addon 占地、水晶供电状态与 `engine_click_point`；需要单独探测时可调用 `AddonPlacementSearch`，每次最多探测 4 个候选位。自动反馈提供主建筑与附属建筑共同占地的完整网格，不指定优先位置。宿主还可用 `Stage5.placement_grid(ticket)` 读取视野放置网格（`G` = 可见可造，`R` = 受阻，`F` = 已探索迷雾、隐藏阻挡待核实），并传给 `placement_raster(grid)` 生成 base64 PNG 图片。
- **区分迷雾的空间记忆** —— `BuildingMemory` 记录迷雾中最后见到的建筑，`TerrainReference` 以 `cells` 或单次最多 1,024 格的 16×16 像素 `grid` 存储已探索地形，未探索区域保持未知。

### 4. 自动战况推送与可靠投递队列

- **接收信息。** `AutomaticInformation` 推送快照和 JSON Pointer 补丁。通过 `ReadyRuntime.handle` 请求 `INFORMATION_OPS` 会返回 `information_is_automatic`。宿主应按顺序接收和应用补丁。`ObservationDelivery` 可以合并中间位置变化，保留事件和状态变化的顺序。
- **更新节奏。** 活跃期间，`ObservationSchedule` 以 100 毫秒为间隔检查变化线索，以 300 毫秒为间隔调度位置更新。平静时按配置执行。实际送达时间可能更晚。变化线索本身不构成观察结果。
- **视野实时地形与菌毯** —— `screen_terrain` 与 `screen_terrain_creep` 按每个 16×16 像素格一个字符描述当前镜头地形，并区分当前可见菌毯与迷雾中记忆的菌毯。
- **可见阵亡。** `visible_death` 只报告屏内确认受到致命伤害的己方或敌方单位和建筑。除幼虫外会附可见位置。装载、进入迷雾或消失本身都不能确认阵亡。
- **单位特效。** `visible_states` 可含锁定 `locked_down`、辐射 `irradiated`、防御矩阵 `defensive_matrix`、静止 `stasis_field` 和瘟疫 `plagued`。辐射的危险会随携带者移动，影响附近单位。接口不提供隐藏计时和伤害半径。
- **地面残骸。** `ground_remains` 只报告当前画面内可见的残骸外观和地图像素位置。建筑废墟分大小两种。残骸不挡路、不可点选。建筑的当前观察与敌方建筑最后目击位置和玩家编号分开提供。
- **区域特效。** `visible_effects` 分别列出黑暗蜂群 `dark_swarm`、心灵风暴 `psionic_storm` 和仲裁者召回 `recall`，空地和重叠区域也能报告。`visible_bounds_px` 是可见图像在当前画面内的外接矩形，使用地图像素，包含边缘。不能据此判断精确伤害范围。召回两端可出现相同图像，无法据此确定施法者、阵营或是否传送成功。短暂特效可能出现在两次观察之间。
- **高速单位。** 甲虫弹 `projectile:"scarab"` 随普通位置变化更新，短暂飞行可能落在两次采样之间。出击的舰载机不逐架报告坐标。两者均免学。

#### 舰载机九宫格读法

`interceptors` 按阵营关系汇总屏内可见且已出击的舰载机。例如 `{"enemy":{"count":4,"cells":[1,5,9],"cell_counts":[1,0,0,0,2,0,0,0,1],"trend":"W"}}` 表示左上 1 架、中央 2 架、右下 1 架。近期连续可见且有位移的舰载机中过半向西。自动观察中没有多数方向时标 `mixed`，无法判断方向时省略 `trend`。同格多架全部计数，格号升序去重。机库内的舰载机不计入。

```text
1  2  3
4  5  6
7  8  9
```

#### 事件与投递回执
- **持久化游戏事件（`EventLog` / `Journal`）** —— 采集剧情字幕/任务目标、关卡结算、核弹警报、界面错误提示（`ui_error`）与瓦斯矿枯竭提示（`vespene_geyser_depleted`），自带序列号游标与溢出/断档检测，且不占用动作指令通道。
- **屏内受击。** 己方单位在屏内可见地受击时，`own_under_attack` 通过 `weapon.name` 给出武器名称，不透露攻击者身份。新采集的技能名称去掉已核实的快捷键前缀，例如 `Psionic Storm`。
- **屏外接触。** 敌情需持续 `contact_wait_ms`（通常为五秒）。`offscreen_non_enemy_contact` 区分友军 `allied`、可救援 `rescuable` 和中立 `neutral`。屏外 `own_under_attack` 提供小地图像素、切屏参考点及可用的受击类型，隐去受击个体编号和未见的攻击者，同一受击目标至少间隔两秒才会再报。
- **提示。** `TipsRuntime` 根据已观察到的证据解锁提示。`reference_read(query=...)` 只搜索已提供的提示。首次看见出击的舰载机才会提示飞行位置的限制。只看到航母不会触发这条提示。
- **回执。** `DeliveryOutbox` 的处理顺序是 `enqueue` → `receive` → `processed`。接收方处理完信息后再确认，重连时保留回执。

### 5. 按 AI 角色隔离的双作用域经验笔记

- **严分 AI 笔记与客观事实** —— 各 AI 角色可记录、修订、反驳、晋升、删除和查询自己的战术/交互总结，API 统一打上 `player_authored_not_api_verified` 标签，防止模型自写推测与 API 核实的游戏事实混淆。
- **保存范围。** `ExperienceStore` 和 `execute_role_experience` 分开保存 `interaction`、`tactics` 和 `operator` 的笔记。各角色有自己的单局笔记本 `episode`。接入共享库时，`promote` 将最新修订移到 `global` 并删除单局副本，作者及验证状态不变。未接共享库的 `isolated_scope` 不提供全局操作。
- **离线访问。** 通过 `list(scope='global', author_role=...)` 或指定 ID 按需读取跨局笔记。[`tools/role_experience_cli.py`](../tools/role_experience_cli.py) 从标准输入读取单条 JSON 请求，无需启动游戏即可查看或维护全局笔记。

### 6. 原生桥接安全、生命周期与无损卸载还原

- **游戏路径。** 移动游戏后，重新选择原版 1.05 x86 的 `StarCraft.exe`。优先使用显式路径，其次为 `SCAPI_GAME_EXE`，最后回退到 `D:/Starcraft/starcraft.exe`。`scapi.game_install.NATIVE_LOADER_SUPPORTS_SELECTED_PATH` 为真。`inspect_game_install(...).version_matches` 只作提示。
- **构建。** `tools/build_native.py` 使用本地 32 位 TinyCC，锁定输出目录并拒绝覆盖。每个加载器绑定相应 DLL 的完整路径。`build_episode_candidate` 为后续关卡生成新的一对文件。Python 包与原生工具应配套使用。当前默认构建为 **v69 / ABI 27**。部分旧版 **v63 / ABI 27** 可能缺少 `SCAPI_HarvestV1`、`SCAPI_LarvaV1` 或 `SCAPI_VisibleEffectsV1`。
- **安装。** `prepare_loader_runtime` 预检身份和访问权限。v69 加载器接收 `PID ABSOLUTE_BUILT_DLL SELECTED_GAME_EXE`，核对两个路径。桥接检查映像基址 `0x400000`、调用点、唯一匹配的 `SWarClass` 窗口和预期导入表。安装后期失败时，桥接可能仍驻留且禁用操作。结果不明时先检查当前会话。禁止重复加载。
- **菜单与退出。** `Lifecycle` 核对会话归属和待处理动作，菜单操作间隔 334 毫秒，存档冷却 300 秒。须尊重玩家暂停。若光标监视器启动成功，游戏进程退出时会尝试一次 Windows `SPI_SETCURSORS` 重置。
- **撤回。** 使用 `NativeCleanupAttempt` 和 `verify_native_cleanup` 核对挂钩、导入表项及状态标记。确认 `fully_withdrawn=True` 后才能报告已恢复。默认协议使用 676 字节的 `ScapiState`。验证器检查 74 段原始代码和 5 段小地图信号 ABI，识别 v69 以及早期的 v49、v51–v68 候选。v50 / ABI 28 诊断版不在验证范围内。
- **许可。** 项目代码采用 AGPL-3.0-only。详见 [NOTICE.md](../NOTICE.md)。

---

<a name="traditional-chinese"></a>

## 繁體中文

[English](#english) · [简体中文](#simplified-chinese) · [繁體中文](#traditional-chinese)

原生橋接擷取遊戲畫面和操作面板。Python API 分別提供目前視野、己方名單和已學知識。本頁介紹目前原始碼的行為。宿主串接約定見 [API.md](API.md)，呼叫簽章見 [API_REFERENCE.md](API_REFERENCE.md)。

*（命名說明：原始碼與介面中的 `player_runtime`、`player_authored` 等帶有 `player` 的名稱，均指代透過本 API 操作遊戲的 AI 角色，而「宿主 / host」指代你撰寫的外部控制與工作階段程式。）*

### 1. AI 能看到什麼（目前視野、選取詳情與迷霧記憶）

- **目前畫面。** `observe_view` 涵蓋操作面板上方的遊戲區域。迷霧、地形、隱形和鑽地會影響可見性。迷霧中的建築和資源保留上次觀察結果和時間。欄位缺失、`None`、`unknown` 或 `?` 都可能表示未知。只有明確回報零時才按零處理。
- **實際選取。** `current_selection` 和 `selected_panel` 反映遊戲中的實際選取結果。單選後可讀面板上的目前生命、護盾和己方單位能量。只要面板還在，鏡頭可以移開。
- **尺寸與移動。** `bounds_px` 依序給出從中心到左、上、右、下邊緣的像素距離，包含邊緣。建造占地和點擊命中另行判斷。連續兩次看到同一敵人移動時，`motion` 可給出 `dx`、`dy`、`dt_ms` 和 `dir`，只描述已經觀察到的位移。`player_slot` 從 1 起算，可對照本局玩家和顏色表。
- **己方名單。** `own_units` 包括畫面外單位、建築和任務物品。`position_basis` 標明座標是否指向載體或工作地點。未暫停時，非建築單位位置持續不變，`stationary_s` 按 15、30、60、120、180、300、600 秒分級。已裝載、採集、施工和維修的單位除外。停在原地也可能正在執行任務。

#### 工人和建築

- **採集。** 前往、等待、採集和送還期間，`gathering` 為 `mineral` 或 `gas`。`position_basis` 為 `gathering_site` 時，位置指向資源中心，未知時為 `null`。畫面外保留上次觀察到的採集狀態。啟用分時觀察後，鏡頭中心落在收取資源的基地上時，按開始觀察時的工人總數，每滿十人需一秒。等候超過一秒時，第一秒可先給出整十總數下限。時間到後，`gatherers` 分別給出採礦、採氣人數，持續置中時隨變化更新。[計時及相容說明](API_REFERENCE.md#depot-sight)
- **施工。** SCV 前往工地時回報自身位置。開工後 `constructing` 為真，`position_basis` 變為 `construction_site`，不再逐次回報繞樓移動。名單中，工人的 `construction_target` 和建築的 `builder` 透過實體識別碼互相指向。停工後恢復一般位置回報。
- **維修。** 每名 SCV 只在實際維修時帶有 `repairing`。同一名工人的新觀察中該標記消失，表示維修已停止。停止原因、目標是否滿血、工人是否閒置都需另行確認。
- **建築外觀。** `building_appearance` 可含受損特效數 `damage_effect_count` 和施工外觀 `construction_stage`。取值為施工中 `in_progress` 或收尾 `finishing`。取消升級也可能出現收尾外觀。
- **幼蟲。** 畫面內每座己方孵化場、蟲穴或蜂巢的 `larva_count` 表示實際隸屬的幼蟲數。明確為零與欄位缺失有區別，缺失表示未知。其中部分幼蟲可能在可選範圍外。介面不逐隻提供幼蟲座標。
- **選用畫面線索輔助** —— 若宿主提供經核驗的 640×480 遊戲畫面幀，輔助工具可讀取小地圖色塊標記（`read_minimap_display`）或將迷霧建築外觀與已學樣本比對（`fog_appearance`）；此類視覺比對結果均明確標示為推測線索而非確定事實。

### 2. 從 HUD 面板漸進學習（選取停留 2 秒）

保持單選，觀察操作面板即可學習。重複讀取不會重新計時。

- **單選觀察。** 保持有效單選和面板穩定，達到 `details_wait_ms`（通常為兩秒）即可學習。鏡頭可以移開。改選或相關可見規則改變後可能需要重新計時。`unlearned` 標記仍需觀察的對象。只有面板明確出現 “Detector” 字樣時才記錄 `detector`。
- **部分學習。** 非己方面板能教會可見屬性、武器和升級等級。敵方能量不公開。學完這些資訊後，`partial_learned` 可以保留，介面不再反覆提示學習。只有己方常規命令卡能補全技能和適用的 `build_options`，達到 `fully_known`。
- **己方攻防。** 查詢知識時，`own_upgrades` 提供本局已完成的等級。數值依類型、等級與目前規則沿用，歷史數值保留當時等級。
- **供電與鑽地。** 首次遇到斷電建築可先學屬性。復電後再保持單選，補學常規命令卡。`temporary_card` 反映目前可見操作，保留已學的常規能力。
- **蛋。** 幼蟲和普通蛋各學一次。單選己方蛋時，按面板可見資訊讀取 `hatching_target` 和 `work_progress.percent`。兩者僅描述這枚蛋目前的孵化任務。
- **即時命令卡與編組學習** —— 選取已完工的己方單位時，目前命令卡會提供按鈕所需的礦物/瓦斯/人口/能量消耗、原生停用原因文字，並將生產與研究選項分組呈現。同時選取 2–12 個同類型己方單位停留滿 2 秒，可學習它們共用的命令卡按鈕名稱（不會覆寫單體精確屬性簽章）。
- **建築佔地幾何記憶** —— 合法觀察到的建築尺寸及人類附屬建築（Addon）幾何資訊可作為靜態佔地儲存，但實際下令建造前仍須查詢即時 `build_sites` 或 `placement_preview`。
- **兩種知識庫模式對照：**

| 模式 | 跨關卡共用內容 | 單局獨立隔離內容 | 適用情境 |
| --- | --- | --- | --- |
| `official_standard` | 經核驗的單位靜態屬性、武器、技能、人口佔用、建築佔地，以及跨關合併的單位能力（研究與升級按鈕消失不能證明本關禁用，本關未確認的歷史研究項目列在 `unverified_in_current_mission`，其他缺項仍可標為 `unavailable_in_current_mission`） | 目前升級等級與本關專屬 `build_options` | 掛載共用知識庫連續攻關官方標準戰役 |
| `isolated_scope` | 無（不掛載任何跨局共用庫） | 全部學習記錄僅保存在當局資料庫內 | 單圖獨立測試、基準評估或嚴格零先驗實驗 |

### 3. 真實介面操作、建造預覽與空間記憶

- **操作間隔。** 移動鏡頭、選取 1–12 個單位、按按鈕、指定目標、生產和裝卸共用 **334 毫秒**最短間隔。背景觀察不占用操作額度。
- **選取工人。** 單獨用 `select_at(gathering="mineral")` 或 `select_at(gathering="gas")` 可隨機選取畫面內一名符合條件的己方工人。一般點擊和框選仍按實體實際位置判定。路過的工人可能被框入，下令前先核對所選成員。
- **選取幼蟲。** `select_at(larva_of=base_token)` 只從指定的畫面內己方基地隨機單選一隻可選幼蟲。用該基地的 Select Larva 按鈕選取同一窩。`select_same_type(larva=True)` 在目前畫面跨基地選取至多 12 隻，包括仍可選的孤立幼蟲。拿到新選取結果和命令卡後，再單獨下生產命令。
- **核對身分。** 使用 `select_at(entity_token=token)` 時，若回傳 `expected_selection_unconfirmed` 和 `command_sent=True`，表示點擊已發生，選取對象尚未確認。先核對選取結果再繼續。
- **防過期的工作階段操作憑證（`*Ticket`）** —— `SelectionTicket`、`ButtonTicket`、`TargetTicket`、`ProductionTicket` 與 `CargoTicket` 綁定了 `pid`、64 位元處理程序建立時間 `process_creation`（跨 JSON 時由 `scapi.wire_identity` 無損編碼為十進位字串）、`epoch` 及面板序號，防止延遲指令在選取變化或換局後誤觸發。
- **明確的執行狀態與面板保護** —— 傳回 `enqueued` 代表指令已送入介面，後續移動、建造或生產結果透過觀察與事件確認；若無法確認執行結果則傳回 `outcome_unknown`（`automatic_retry: False`），避免宿主盲目重送導致重複操作。HUD 重繪未穩時，依賴命令卡的請求最多等待 120 ms 後傳回 `observation_pending` 且不扣減操作冷卻；處於待指定目標狀態（`pending_target`）時會攔截無關命令卡按鈕，直到完成點選或確認取消；對不支援排隊的按鈕傳入 `queued=True` 會直接拒絕（公開層 `queue_not_supported_on_button` / 原生碼 `SC_QUEUE_NOT_SUPPORTED`）。
- **選址查詢、附屬建築探測與網格繪製** —— 提供唯讀選址輔助：`build_sites` 查詢目前合法建造起點與飛行建築降落起點；`placement_preview` 傳回待放置建築的錨點、Addon 佔地、水晶供電狀態與 `engine_click_point`；需要單獨探測時可呼叫 `AddonPlacementSearch`，每次最多探測 4 個候選位置。自動回饋提供主建築與附屬建築共同占地的完整網格，不指定優先位置。宿主也可用 `Stage5.placement_grid(ticket)` 讀取視野放置網格（`G` = 可見可造，`R` = 受阻，`F` = 已探索迷霧、隱藏阻擋待核實），並傳給 `placement_raster(grid)` 產生 base64 PNG 圖片。
- **區分迷霧的空間記憶** —— `BuildingMemory` 記錄迷霧中最後見到的建築，`TerrainReference` 以 `cells` 或單次最多 1,024 格的 16×16 像素 `grid` 儲存已探索地形，未探索區域保持未知。

### 4. 自動戰況推送與可靠投遞佇列

- **接收資訊。** `AutomaticInformation` 推送快照和 JSON Pointer 修補資料。透過 `ReadyRuntime.handle` 請求 `INFORMATION_OPS` 會回傳 `information_is_automatic`。宿主應依序接收和套用修補資料。`ObservationDelivery` 可以合併中間位置變化，保留事件和狀態變化的順序。
- **更新節奏。** 活躍期間，`ObservationSchedule` 以 100 毫秒為間隔檢查變化線索，以 300 毫秒為間隔排程位置更新。平靜時按設定執行。實際送達時間可能更晚。變化線索本身不構成觀察結果。
- **視野即時地形與蟲苔** —— `screen_terrain` 與 `screen_terrain_creep` 以每個 16×16 像素格一個字元描述目前鏡頭地形，並區分目前可見蟲苔與迷霧中記憶的蟲苔。
- **可見陣亡。** `visible_death` 只回報畫面內確認受到致命傷害的己方或敵方單位和建築。除幼蟲外會附可見位置。裝載、進入迷霧或消失本身都不能確認陣亡。
- **單位特效。** `visible_states` 可含鎖定 `locked_down`、輻射 `irradiated`、防禦矩陣 `defensive_matrix`、靜止 `stasis_field` 和瘟疫 `plagued`。輻射的危險會隨攜帶者移動，影響附近單位。介面不提供隱藏計時和傷害半徑。
- **地面殘骸。** `ground_remains` 只回報目前畫面內可見的殘骸外觀及地圖像素位置。建築廢墟分大小兩種。殘骸不擋路、不可點選。建築的目前觀察與敵方建築最後目擊位置和玩家編號分開提供。
- **區域特效。** `visible_effects` 分別列出黑暗蜂群 `dark_swarm`、心靈風暴 `psionic_storm` 和仲裁者召回 `recall`，空地和重疊區域也能回報。`visible_bounds_px` 是可見圖像在目前畫面內的外接矩形，使用地圖像素，包含邊緣。不能據此判斷精確傷害範圍。召回兩端可出現相同圖像，無法據此確定施法者、陣營或是否傳送成功。短暫特效可能出現在兩次觀察之間。
- **高速單位。** 甲蟲彈 `projectile:"scarab"` 隨一般位置變化更新，短暫飛行可能落在兩次取樣之間。出擊的艦載機不逐架回報座標。兩者均免學。

#### 艦載機九宮格讀法

`interceptors` 按陣營關係彙整畫面內可見且已出擊的艦載機。例如 `{"enemy":{"count":4,"cells":[1,5,9],"cell_counts":[1,0,0,0,2,0,0,0,1],"trend":"W"}}` 表示左上 1 架、中央 2 架、右下 1 架。近期連續可見且有位移的艦載機中過半向西。自動觀察中沒有多數方向時標 `mixed`，無法判斷方向時省略 `trend`。同格多架全部計數，格號升冪排列並去除重複。機庫內的艦載機不計入。

```text
1  2  3
4  5  6
7  8  9
```

#### 事件與投遞回執
- **持久化遊戲事件（`EventLog` / `Journal`）** —— 擷取劇情字幕/任務目標、關卡結算、核彈警報、介面錯誤提示（`ui_error`）與瓦斯礦枯竭提示（`vespene_geyser_depleted`），內建序號游標與溢位/斷檔偵測，且不佔用動作指令通道。
- **畫面內受擊。** 己方單位在畫面內可見地受擊時，`own_under_attack` 透過 `weapon.name` 提供武器名稱，不透露攻擊者身分。新擷取的技能名稱會去除已核實的快速鍵前綴，例如 `Psionic Storm`。
- **畫面外接觸。** 敵情需持續 `contact_wait_ms`（通常為五秒）。`offscreen_non_enemy_contact` 區分友軍 `allied`、可救援 `rescuable` 和中立 `neutral`。畫面外 `own_under_attack` 提供小地圖像素、切換鏡頭的參考點及可用的受擊類型，隱去受擊個體編號和未見的攻擊者，同一受擊目標至少間隔兩秒才會再報。
- **提示。** `TipsRuntime` 根據已觀察到的證據解鎖提示。`reference_read(query=...)` 只搜尋已提供的提示。首次看見出擊的艦載機才會提示飛行位置的限制。只看到航母不會觸發這條提示。
- **回執。** `DeliveryOutbox` 的處理順序是 `enqueue` → `receive` → `processed`。接收方處理完資訊後再確認，重新連線時保留回執。

### 5. 依 AI 角色隔離的雙作用域經驗筆記

- **嚴分 AI 筆記與客觀事實** —— 各 AI 角色可記錄、修訂、反駁、晉升、刪除和查詢自己的戰術/互動總結，API 統一標上 `player_authored_not_api_verified`，防止模型自寫推測與 API 核實的遊戲事實混淆。
- **儲存範圍。** `ExperienceStore` 和 `execute_role_experience` 分開儲存 `interaction`、`tactics` 和 `operator` 的筆記。各角色有自己的單局筆記本 `episode`。接入共用資料庫時，`promote` 將最新修訂移到 `global` 並刪除單局副本，作者及驗證狀態不變。未接共用資料庫的 `isolated_scope` 不提供全域操作。
- **離線存取。** 透過 `list(scope='global', author_role=...)` 或指定 ID 按需讀取跨局筆記。[`tools/role_experience_cli.py`](../tools/role_experience_cli.py) 從標準輸入讀取單筆 JSON 請求，無需啟動遊戲即可檢視或維護全域筆記。

### 6. 原生橋接安全、生命週期與無損卸載還原

- **遊戲路徑。** 移動遊戲後，重新選取原版 1.05 x86 的 `StarCraft.exe`。優先使用明確指定的路徑，其次為 `SCAPI_GAME_EXE`，最後回退到 `D:/Starcraft/starcraft.exe`。`scapi.game_install.NATIVE_LOADER_SUPPORTS_SELECTED_PATH` 為真。`inspect_game_install(...).version_matches` 僅作提示。
- **建置。** `tools/build_native.py` 使用本機 32 位元 TinyCC，鎖定輸出目錄並拒絕覆寫。每個載入器綁定對應 DLL 的完整路徑。`build_episode_candidate` 為後續關卡產生新的一對檔案。Python 套件與原生工具應配套使用。目前預設建置為 **v69 / ABI 27**。部分舊版 **v63 / ABI 27** 可能缺少 `SCAPI_HarvestV1`、`SCAPI_LarvaV1` 或 `SCAPI_VisibleEffectsV1`。
- **安裝。** `prepare_loader_runtime` 預先檢查身分與存取權限。v69 載入器接受 `PID ABSOLUTE_BUILT_DLL SELECTED_GAME_EXE`，核對兩個路徑。橋接檢查映像基底位址 `0x400000`、呼叫點、唯一相符的 `SWarClass` 視窗和預期匯入表。安裝後期失敗時，橋接可能仍駐留且停用操作。結果不明時先檢查目前工作階段。禁止重複載入。
- **選單與退出。** `Lifecycle` 核對工作階段歸屬和待處理動作，選單操作間隔 334 毫秒，存檔冷卻 300 秒。須尊重玩家暫停。若游標監視器啟動成功，遊戲程序結束時會嘗試一次 Windows `SPI_SETCURSORS` 重設。
- **撤回。** 使用 `NativeCleanupAttempt` 和 `verify_native_cleanup` 核對掛鉤、匯入表項及狀態標記。確認 `fully_withdrawn=True` 後才能回報已恢復。預設協定使用 676 位元組的 `ScapiState`。驗證器檢查 74 段原始程式碼與 5 段小地圖訊號 ABI，識別 v69 及早期的 v49、v51–v68 候選。v50 / ABI 28 診斷版不在驗證範圍內。
- **授權。** 專案程式碼採用 AGPL-3.0-only。詳見 [NOTICE.md](../NOTICE.md)。
