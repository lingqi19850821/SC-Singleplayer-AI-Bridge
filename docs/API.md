# API Integration Guide (For Host Developers)

Use this guide to connect a trusted Windows host to the restricted StarCraft 1.05 API. This checkout supplies the Python package, native bridge and integration helpers. Your application owns game selection, process and session checks, delivery to a player, menu execution and shutdown.

- **Start here.** From the checkout root, use Windows x64 Python 3.12 and x86 TinyCC. Run the [import check and build](AI_INTEGRATION_GUIDE.md#3-build-and-perform-a-non-attaching-import-check), then follow the [host setup](AI_INTEGRATION_GUIDE.md#4-implement-or-locate-the-trusted-host). Importing the package leaves the game alone.
- Looking for exact class constructors and method signatures? See [API_REFERENCE.md](API_REFERENCE.md).

> **Naming convention:** In `scapi` modules (`player_runtime`, `player_context`, `player_authored_not_api_verified`), **"player"** refers to the AI agent/role playing *StarCraft* through the API. **"Trusted host"** refers to your embedding application that owns process verification, model transport, and menu/session lifecycle.

---

## 1. Architecture Overview

```text
+-----------------------------------------------------------------------+
| StarCraft 1.05 x86 (host-selected local StarCraft.exe path)           |
|   +-- Injected Native Bridge (v69 / ABI 27)                           |
+------------------+-------------------------------+--------------------+
                   | Action/Observe Mailbox        | Native Event Ring
                   v                               v
      +-------------------------+     +---------------------------------+
      | scapi.stage5.Stage5     |     | tools.stage4_event_collector    |
      | (Viewport, HUD, Actions)|     | -> Journal -> scapi.events      |
      +------------+------------+     +----------------+----------------+
                   |                                   |
                   +-----------------+-----------------+
                                     v
                     +-------------------------------+
                     | scapi.player_runtime          |
                     |   ReadyRuntime.handle(...)    |
                     +---------------+---------------+
                                     |
          +--------------------------+--------------------------+
          v                                                     v
+-----------------------------------+   +-----------------------------------+
| AutomaticInformation              |   | Your Host Application             |
| + DeliveryOutbox (push snapshots, |-->| (Model transport, GUI/menu CU,    |
|   patches, terrain, events, Tips) |   |  adapter routing & native cleanup)|
+-----------------------------------+   +-----------------------------------+
```

### Package Layers

| Layer | Primary Entrypoints | Responsibility |
| --- | --- | --- |
| Game API | `scapi.stage5.Stage5` (inherits `Stage4`, `Actions`) | Human-equivalent viewport/HUD observations, tickets, UI actions, and static knowledge learning. |
| Request dispatch | `scapi.player_runtime.ReadyRuntime` | Gates requests on startup and lifecycle state and routes typed tickets. The host checks the sender, run and authorization. |
| Automatic push stream | `AutomaticInformation`, `DeliveryOutbox` | Samples allowed state, persists notifications, tracks 3-step delivery, and emits snapshots/patches. |
| Event capture | `scapi.events.EventLog`, `tools.stage4_event_journal.Journal` | Persists and reads events from an explicitly bound native capture run. |
| Knowledge & memory | `PanelKnowledge`, `TerrainReference`, `BuildingMemory`, `ExperienceStore`, `TipsRuntime` | Stores learned HUD facts, scouted terrain/buildings, role-separated agent notes, and unlocked Tips. |
| Session lifecycle | `scapi.lifecycle.Lifecycle` | Tracks save/load/restart permits, menu rate limits, cooldowns, and host receipts. |
| Native host tools | `tools.stage5_client.Client`, `tools.native_loader_runtime`, `tools.session_native_cleanup` | Low-level mailbox transport, loader preflight, per-episode builds, and verified hook/IAT restoration. |

---

## 2. Session Lifecycle in Five Steps

### Step 1 — Verify the Process and Construct `Stage5`

Select the original x86 `StarCraft.exe` on a local drive using an absolute path shorter than 260 characters. Spaces and Chinese directories are supported. After moving the installation, select the executable again. Propagate the same path to the loader and all host workers, for example through `SCAPI_GAME_EXE` for Python and an explicit loader argument. The Python fallback is `D:/Starcraft/starcraft.exe`. [Inspection](../scapi/game_install.py) returns an advisory `version_matches` flag. A negative flag alone does not block attachment. Verify the actual process and supported layout independently.

Use one matching set of v69 / ABI 27 files throughout the session. The first installation uses the `selected_path` DLL and loader. A new installation in that process after verified withdrawal needs an unused pair, such as `next_episode`. [Rebind every client](AI_INTEGRATION_GUIDE.md#42-establish-capture-and-session-ownership) to the chosen DLL. A menu resume with a healthy installed bridge can reuse it.

Verify the game PID, exact 64-bit creation FILETIME, path and bridge health. With the mailbox idle and capture stopped, configure attention. Start capture and verify its handshake before constructing the API on the owning worker. This example uses the first pair and host-supplied paths.

```python
from scapi import Stage5

api = Stage5(
    pid,
    knowledge_path=knowledge_db,
    bookmark_path=bookmark_db,
    building_memory_path=building_memory_db,
    shared_knowledge_path=shared_knowledge_db,  # optional
    knowledge_mode='official_standard', # or 'isolated_scope'
)
```

- Pass host-controlled, writable SQLite paths for the profile databases. Bind `pid` together with the exact process creation time, current `epoch`, and run identity.
- **`knowledge_mode='official_standard'`** (with an explicit `shared_knowledge_path`) attaches a verified cross-mission static library of previously learned unit stats, weapons, skills, supply facts, building footprints, and `detector: True` flags. Live unit counts, upgrades, and mission `build_options` still come from the current episode.
- **`knowledge_mode='isolated_scope'`** disables the shared static library. Use episode-specific databases for isolation and configure role notebooks separately.
- **HUD learning.** For the two-second detail interval, configure `detail_ms=2000`. The single-selection timer follows the configured `details_wait_ms` and can continue while the camera moves if the same lawful panel stays visible. Selection, session or relevant panel-rule changes restart it. A stable, ordinary card for 2–12 own units of one type can teach shared labels after at least two seconds without teaching individual stats.

### Step 2 — Construct `ReadyRuntime` and Optional Role Notebooks

Wrap the bound `Stage5`, `EventLog`, and `Lifecycle` instances in `ReadyRuntime`:

```python
from scapi.player_runtime import ReadyRuntime

runtime = ReadyRuntime(
    api,
    events,
    log,
    profile_id=profile_id,
    lifecycle=lifecycle,
    run_ref=run_ref,
    capabilities=(), # advertise only lifecycle capabilities your host actually implements
    tutorial_depot_limit=None,
    tutorial_new_depot_intents=None,
    diagnostics='full',
    role_experience_paths=None,
    shared_experience_paths=None,
    shared_experience_profile='official_standard',
)
```

- **Role experience notebooks (`ExperienceStore`):** `role_experience_paths` and `shared_experience_paths` map role names (`'operator'`, `'tactics'`, `'interaction'`) to per-role SQLite files. Underlying storage uses `ExperienceStore(store, *, profile_id, shared_store=None, shared_profile_id=None)`, keeping `episode` notes separate from optional cross-episode `global` notes. Roles retrieve notes explicitly. Automatic observations do not search notes by unit name or repeat a note after a write.
- **Notebook operations.** Route requests through [`execute_role_experience`](../scapi/experience.py) with a host-bound role and run. It accepts `record`, `revise`, `refute`, `promote`, `delete` and `list`. Promotion moves the latest episode revision to a configured shared store. Keep player-authored notes separate from observed facts. See [scope and recovery rules](AI_INTEGRATION_GUIDE.md#55-keep-role-experience-in-explicit-episode-and-global-scopes).
- **Offline notebook CLI:** [tools/role_experience_cli.py](../tools/role_experience_cli.py) reads one JSON request on stdin to list or maintain `global` notes without a running game (pass an explicit absolute `--shared-experience-dir` in `official_standard` mode, and `scope='global'` for offline `record`; episode writes and `promote` require a live episode).

### Step 3 — Complete the Startup Tips Handshake (Required Gate)

**Gameplay operations are gated until startup delivery completes.** Before dispatching agent actions:

1. Deliver the verified session context and actual settings. While `runtime.startup_complete` is false, fetch a page of startup Tips with `runtime.startup_page(limit=..., text_budget_bytes=...)`.
2. Deliver and flush that content to the agent session.
3. Acknowledge the delivered Tip IDs with `delivered_startup(ids)`.
4. Repeat until `startup_complete` is `True`.

Any gated gameplay request sent before `startup_complete` is `True` will be rejected with `startup_tips_not_delivered`.

The host implements the tools it advertises, including the reference adapter named by `player_context.startup_context`. Completing startup Tips only clears this gate. Verify player authorization, readiness, armed settings and current control separately [before enabling play](AI_INTEGRATION_GUIDE.md#44-deliver-startup-context-and-tips-then-enable-actions).

### Step 4 — Stream `AutomaticInformation` and Dispatch Actions

Run `AutomaticInformation(runtime, outbox, publish)` alongside `ReadyRuntime.handle(request)`:

- **Delivery.** Persist each batch with `outbox.enqueue(...)`. Deliver pending messages in order, record actual receipt with `outbox.receive(identifier, ...)`, apply delivered effects once and mark `outbox.processed(identifier)`. Preserve per-source timestamps, patch order and the correct run.
- **Sampling.** Serialize `dynamic_wait`, `dynamic_step` and `step` with actions on one owner. Change hints trigger reads. Only unsent, eligible updates can be folded against a durable base. Preserve ordered events, learning, visibility transitions and receipts. Follow the [publisher and recovery sequence](AI_INTEGRATION_GUIDE.md#52-implement-the-publisher-and-receipts).
- **Action requests (`ReadyRuntime.handle`):** Pass `{"op": ..., "args": ..., "id": ..., "purpose": ...}` to execute public gameplay operations (for internal `dispatch(op, args)` calls, enforce the same initialization, ownership, lifecycle, and authorization checks). At most one request owns the native mailbox at a time.

### Step 5 — Clean Shutdown and Native Withdrawal Verification

1. Freeze admission, settle outstanding requests without replay, disarm actions, then stop and durably drain the owned collector. Resolve any uncertain execution before detaching.
2. Keep a verified native client open. Use [`NativeCleanupAttempt`](../tools/session_native_cleanup.py) with the original pre-installation evidence and a callback to close and flush building work and drain completed observations. Require `fully_withdrawn=True`. A timeout calls for fresh read-only verification.
3. Finish closing owned runtime, events, workers and stores. Check each result. `Stage5.close()` alone gives no proof of native withdrawal. An inert image may remain resident until game exit. See the [shutdown sequence](AI_INTEGRATION_GUIDE.md#8-stop-and-release-ownership).

#### Native Host Helpers (`tools/`)

- [`prepare_loader_runtime`](../tools/native_loader_runtime.py) prepares a private loader copy and probes execution tokens. Pass `PID ABSOLUTE_BUILT_DLL SELECTED_GAME_EXE` to the prepared v69 loader. It checks the embedded DLL path and the target process path. [`SCAPI_Start`](../native/stage3_bridge.c) checks the image base, expected call site, game window and IAT before installing the hook. The [loader](../native/stage3_loader.c) can report an uncertain outcome or an unhealthy resident hook. Never assume a failure unloaded the image. Follow the [installation checks](AI_INTEGRATION_GUIDE.md#41-prepare-and-install-the-native-bridge).
- **`tools.native_episode_artifacts.build_episode_candidate(*, compiler=None)`** — Offline helper that copies unchanged bridge bytes and compiles a unique next-episode loader in a fresh auto-generated directory (pass `compiler=...` or set `SCAPI_TCC`; reparse paths are validated).
- **`tools.stage4_event_collector`** (`StreamReader` and `main(client_factory=...)`) — Reads native events into `Journal` before advancing the native cursor, holding a single writer lease independent of the action mailbox. Note that the module CLI defaults to a Stage4 client; supply `tools.stage5_client.Client` for **v69 / ABI 27** (or `stage5_visible_phase_client.Client` for a `v50` diagnostic build). Use a read-only reader when inspecting events without advancing the native cursor.
- **`tools.session_native_cleanup`** — Verifies active bindings, original code bytes, event drain, hook removal, and IAT restoration for **v69 / ABI 27** and recognized prior `v49` and `v51`–`v68` builds. **Note:** If an action returned `outcome_unknown`, preserve the active bridge rather than forcing cleanup mid-uncertainty. Also note that the optional **v50 / ABI 28** diagnostic candidate is not supported by `verify_native_cleanup`.

---

## 3. Tickets, Coordinates, and Action Responses

### Ticket & Coordinate Rules

- **Preserve tickets losslessly:** Keep complete `SelectionTicket`, `ButtonTicket`, `TargetTicket`, `ProductionTicket`, and `CargoTicket` fields intact. Across JSON boundaries, use `scapi.wire_identity` so 64-bit `process_creation` timestamps stay exact decimal strings.
- **Coordinate domains.** Select actors in the operable viewport. A current selection can survive camera movement and receive permitted orders while its members are off-screen. Ground clicks require a valid viewport point. Use dedicated minimap operations for minimap pixels. Keep world pixels, tile coordinates and placement anchors distinct.
- **Control.** Respect human pauses and open menus. Save, load and restart require host execution and verified resumption. A changed session invalidates old tickets.

### Common Action & Command-Card Statuses

| Public Result / Reason | Native Code (if applicable) | Meaning & Recommended Host/Agent Handling |
| --- | --- | --- |
| `selected` / `applied` | — | Inspect the returned selection, card or camera result. A new selection supersedes older tickets. |
| `target_required` | — | Retain the complete `target` ticket for `target_at` or cancel the pending mode. |
| `enqueued` | — | Confirm movement, construction or production from later observations or events. |
| `expected_selection_unconfirmed` | — | The token-based click occurred, but the intended member was not confirmed. Stop dependent actions and inspect the actual selection. |
| `not_applied` (may include `error_text`) | — | Game rejected the command; `error_text` carries any newly displayed HUD error string. |
| `observation_pending` | `SC_OBSERVATION_PENDING` | HUD rows are mid-redraw. Card/cargo requests wait up to 120 ms without charging action cadence, persist any completed automatic observation, and resubmit a definite non-execution at most once; if still unsettled (or if the runtime's current-card probe hits transient `busy`), re-observe the command card before retrying. |
| `queue_not_supported_on_button` | `SC_QUEUE_NOT_SUPPORTED` (`31`) | `queued=True` was passed for a button whose native handler does not support shift-queuing. |
| `target_mode_not_cancelled` (with `pending_button_name` when known) | `SC_PENDING_TARGET` | Another command-card button was pressed while target/placement mode is still active. Complete the target click or issue a verified Cancel first. |
| `outcome_unknown` (`automatic_retry: False`) | — | Execution state could not be confirmed. **Stop automatic retries** and inspect fresh game observations before acting again. |
| `startup_tips_not_delivered` | — | Gameplay operation was called before completing the `startup_page` / `delivered_startup` handshake. |
| `information_is_automatic` | — | A background stream operation (`INFORMATION_OPS`) was sent to `ReadyRuntime.handle` instead of reading `AutomaticInformation`. |

---

## 4. Working with Specific Capabilities

### Command-Card Details, Capabilities, and Footprints

- **Button costs & disabled reasons:** Enabled `command_card` buttons include `cost` (`minerals`, `gas`, `supply`, `energy` when positive); disabled buttons include `disabled_text` when the HUD displays a requirement. Omitted fields mean absent or unknown. Targeting/placing cards report `target_action: "target_at"`.
- **Production vs. research & cross-mission union:** `PanelKnowledge` groups production and construction (categories 1 and 5) as `production_options` and upgrades and research (categories 2 and 4) as `research_options`. With an `official_standard` shared store, persistent skills and cross-mission capability unions appear under `learned_capabilities`: each unit has `status` `'current_mission'` or `'prior_mission'` (current-mission facts take precedence), plus sparse `unavailable_in_current_mission` markers for other capability classes. A busy card with a progress bar or a research or upgrade cancel control cannot replace an idle card. Research and upgrade buttons may disappear during work and after completion. Options already learned on an idle card in this mission stay in its history. When only an earlier mission supplied a research option, a current-mission row preserves it under `unverified_in_current_mission.research_options`. A missing button alone proves neither a mission restriction nor completion. Check current work, completion notices and the live command card for the corresponding facts.
- **Static footprints:** Legally observed building and Addon dimensions appear under `footprint` (pixel size, tile size, and 16 px terrain-grid size when known) and can be reused across missions via `official_standard`. Check live `build_sites`, `placement_preview`, or `placement_grid` before placing.

### Building Placement, Addons, Landing, and Placement Grids

- **Terran Addon search (`AddonPlacementSearch`):** This standalone helper is available to hosts that explicitly call it. Automatic feedback uses the full placement grid for the combined building and addon footprints, without assigning a preferred site. Each scan previews up to four candidate sites (trying the aligned parent-building origin first). Place the addon with a separate action. Sites that hit transient `busy` remain eligible on the next scan; `outcome_unknown` halts the search immediately; changing selection, target, or camera cancels the preview with `placement_changed_during_preview`.
- **Viewport placement grid (`Stage5.placement_grid(ticket)`):** Trusted-host read requiring an active `TargetTicket`. Returns 32 px `grid` rows (`G` = visibly valid, `R` = blocked, `F` = explored fog where a direct attempt is permitted while hidden blockers remain unknown), `grid_origin`, viewport/generation metadata, `terrain_grid`, optional `creep_grid`, footprint geometry, and `engine_click_offset` (combine `grid_origin`, row/column, and `engine_click_offset` to compute the click point). Selection, target, or camera changes invalidate the grid.
- **PNG rendering (`placement_raster(grid)`):** Pass the **entire dict** returned by `Stage5.placement_grid(ticket)` to `scapi.placement_grid_image.placement_raster(grid)` to receive `{"encoding": "png_base64", "width": ..., "height": ..., "data": ...}`. Hosts calling `AutomaticInformation.action_feedback(...)` automatically receive text rows and optional `raster` under `placement_grid` upon entering placement mode or moving the camera during active placement (text rows remain available even if image rendering fails).
- **Flying-building landing (`build_sites`):** During a verified pending Land order, `build_sites` returns `placement: "land"`, the target generation, and a `landing` summary containing visible-legal and explored-fog counts plus `first_legal_start` and `engine_click_point` when visible legal sites exist.

### Terrain Grids, Own-Unit Overview, and Frame Clues

- **Viewport & remembered terrain:** `AutomaticInformation` publishes `screen_terrain` and `screen_terrain_creep` (one character per 16×16 px cell, with origin, camera, ramp/no-build/blocking overlays, and live vs. remembered creep). `TerrainReference.read(args)` supports `format='cells'` (default) or `format='grid'` (`?` marks unstored tiles; remembered creep appears as fog creep).
- **Geometry**. Visible rows for every relation and own roster rows carry `bounds_px` (left, top, right, bottom distances in pixels, or null). Use the inclusive center rectangle only with a confirmed unit center. Buildings use separate placement footprints.
- **Nydus Canal.** In `own_units`, `nydus_peer` gives the reciprocal own `entity_token` for two linked, completed canals, or `null` when no such pair exists. Both ends must belong to the local player in the same sample. Foreign observations and older bridges omit the field. No peer position is included.

- **Gathering.** `SCAPI_HarvestV1` supplies worker jobs. Ordinary clicks and boxes use actual bodies. `select_at` accepts a `gathering` filter alone. With `SCAPI_DepotSightV1`, offscreen jobs and resource markers can be historical. An eligible receiving building reports `gatherers` only to the precision earned by continuous centered observation. The initial combined count determines the delay in whole seconds, one per ten workers. A longer observation can yield a combined lower bound after one second. See [field and timing rules](API_REFERENCE.md#depot-sight). Legacy HarvestV1 alone supplies untimed assignment totals. Without either table the bridge keeps normal coordinates and rejects the filter.
- **Transport areas.** A receiving base may also report `harvest_zones` in `own_units`. Its optional `mineral` and `gas` fields are lists of polygons. Each polygon is an ordered list of world-pixel `[x,y]` vertices, closed by joining the last vertex to the first. Mineral areas connect the base to a group of touching mineral footprints. Gas strips connect it to individual gas buildings. These estimates use the latest observed resource geometry, confirmed return destinations and worker size. Missing areas are unknown. They are informational only. You decide where to build, including inside an area.
- **Stationarity and carried items.** Eligible `own_units` entries may include `stationary_s` (15, 30, 60, 120, 180, 300 or 600 seconds). Gaps add zero time. Movement or disappearance resets it. `carried_by` and `carrying_mission_item` describe eligible worker-carried items, including observed transport tracking. Visible buildings can separately show `building_appearance.damage_effect_count`.
- **Frame-based minimap & fog clues:** `scapi.minimap_display.read_minimap_display(target, geometry, capture=..., viewport=...)` takes current HUD geometry and a synchronous 640×480 RGB capture callback (verifying authorization, process identity, and foreground ownership before and after capture) to return a text grid, PNG raster, and color-region markers. Optional `viewport_appearance` uses the same frame and lawful fog evidence; persistent appearance matching additionally requires an appearance store and a fresh `confirm_current` callback, and should be treated only as possible visual resemblance.
- **Operator viewport clues.** `scapi.minimap_display.read_viewport_candidates` takes the same capture and geometry with a required `viewport` containing `camera` and `confirm_current`. It returns structured clues without image bytes or writes to the appearance store. Even one world pixel shared by a displayed marker rectangle and the camera gives a candidate. An unknown center tile or a center outside the camera does not hide the marker. Keep these clues separate from the live entity list. Neither a marker nor a learned visual resemblance confirms a building's current presence, identity, owner or health. Restrict these clues and the optional main view to recipients with viewport access.

Screen units and the single-selection panel can expose a one-based `player_slot`. When available, the minimap's separate `player_colors` legend pairs each slot in `slots[]` with exact `map_rgb` and `minimap_rgb` and approximate `map_color_name` and `minimap_color_name`. `display_rules` explains normal green for own units, light blue for neutral units (including defeated neutrals and abandoned Terran add-ons), and possible overlaps. The raster and marks describe pixel appearance and geometry. Keep building history and viewport clues separate. Colors give no sight under fog.

`locked_down`, `irradiated`, `defensive_matrix`, `stasis_field` and `plagued` in `visible_states` describe the affected unit’s visible overlay in the current viewport. These states have no hidden timers or remaining points and are withheld for offscreen selections. Ordinary weapon impacts and area damage are separate events. A host may project the unit identity and these states from the lawful view to a tactics consumer.

### Campaign observations

Use matching native and Python sources. The optional tables supplement the unchanged `SCAPI_State` layout. On an older image, missing extensions leave the corresponding facts unknown. A stale or inconsistent read cannot be used to carry those facts forward.

- **Workers.** An actively building own SCV reports `constructing:true` and uses the building position with `position_basis:"construction_site"`. In the own roster, `construction_target` and `builder` join the two entity tokens. Real bodies still control clicks and boxes. An individual SCV has `repairing:true` only during active repair. Its removal on a fresh observation gives no reason or final health. These jobs do not accrue `stationary_s`.
- **Broods.** `SCAPI_LarvaV1` adds `larva_count` to visible own Hatchery, Lair and Hive rows. The count follows actual mother links, including children outside the viewport. Zero is meaningful. Omission means unknown. A production order does not deduct a larva until morph. See [single, brood and screen selection](AI_INTEGRATION_GUIDE.md#6-instructions-for-the-game-playing-ai).
- **Own upgrade levels.** For an identified own type, use the knowledge lookup by name or token. `entry.own_upgrades` carries the current `owner_token` and confirmed `armor_upgrade`, `ground_attack_upgrade` and `air_attack_upgrade` when applicable. A completed level of zero is valid. Its optional `details` include only already learned values for that type, channel, level and compatible rules. A new level changes the reference revision even before its bonus is known. `sources` retains observations. Within those records, `details.<channel>.upgrade` labels the learned number, which may be from a different level. Never apply that number to a new level. Active event polling updates recognized types before reporting a confirmed completion, including while they are off screen. A new run requires its own grade sample. Opponents do not receive this automatic refresh.
- **Learning.** Larva and ordinary Egg are separate types. The live own Egg panel can carry `hatching_target` and `work_progress.percent`. A foreign panel can exhaust available stats while the ordinary own card remains unknown. A `temporary_card` cannot replace normal capabilities. Revisit an unpowered first encounter after power returns and allow a fresh dwell. `building_appearance.construction_stage` values `in_progress` and `finishing` describe artwork. Verify the result of an upgrade independently.
- **Visible remains.** With the optional `SCAPI_GroundRemainsV1` export, `observe_view.ground_remains` contains `{kind,x,y}` for each visible ground trace, including overlapping traces on empty ground. Coordinates are map pixels on the current screen. A partially clipped shape may supply a visible point. The list excludes death flashes, ownership, private handles, collision and click targets. Treat an empty list as clear and a missing field as unsupported. Do not replay it as history or count it as another death.
- **Buildings.** Within one run, camera changes or fog alone do not change a building’s observation identity on any side. A matching site cannot identify a replacement. `building:true` marks structures in the own roster, including those without work details, and visible allied or neutral structures in supported views. Natural mineral patches and natural geysers are excluded. `remembered_buildings` returns legally observed enemy structures and includes their recorded `relation` and available `player_slot`. Hidden rows retain the last observation only.
- **Areas.** The optional `SCAPI_VisibleEffectsV1` table supplies `visible_effects` for visible `dark_swarm`, `psionic_storm` and `recall` graphics. Each `visible_bounds_px` is a clipped, inclusive world-pixel rectangle. Overlapping instances stay separate. These are visual bounds only. An Arbiter Recall graphic can appear at either end. Each visible graphic has its own row, even at identical coordinates. The row provides no caster, allegiance, other endpoint, unit count or confirmation of travel. A short effect can disappear between samples. Replace the list on every fresh observation and clear it on `[]`. The field is absent when the table is unsupported. Irradiation signals a hazard near the moving carrier. No collision radius, target, countdown or inferred damage is supplied.
- **Fast entities.** `projectile:"scarab"` uses ordinary visible position updates. Short flights may be missed. `interceptors` groups visible launched fighters by relation. Each group has total `count`, sorted unique occupied `cells`, and nine `cell_counts` in viewport reading order (1–3 top, 4–6 middle, 7–9 bottom). Automatic observations may add a group `trend` from two comparable samples. A strict majority of matched moving fighters gives an eight-way heading, otherwise `mixed`. Omission leaves direction unknown. Redistribution at constant total uses normal position delivery. Per-fighter positions would flood the stream and become stale. Seeing a flight is evidence of a Carrier, possibly out of view. Visible Carriers keep ordinary legal unit positions. The aggregate reveals no parent link or attack target. Neither type requires learning. Never infer a launch from the carrier, a hangar count from the group, or a hit from disappearance.

### Events, Off-Screen Alerts, and Unlocked Tips

- **Visible deaths.** `visible_death` reports a qualified lethal damage event with `relation` (`own` or `enemy`), `category` (`unit` or `building`) and `appearance_token`. The visible point uses `position_basis:"observed_visible_point"`. Larvae omit the position. Bound observation knowledge adds entity and type tokens and a name when known. Preserve distinct events even at the same tick. A roster change or ordinary hit proves no death.
- **HUD feedback events:** `EventLog` records local `ui_error` and `vespene_geyser_depleted` strings independently of any command-card button `error_text` (story dialogue and nuclear alerts keep their dedicated event types).
- **Visible impacts.** For a visible hit on an own unit, `own_under_attack` carries `feedback="visible_weapon_impact"` and `weapon.name`. New captures omit the verified command hotkey from spell captions such as `Psionic Storm`. Historical journal text stays unchanged. The weapon gives no attacker identity.
- **Off-screen contacts and alerts.** `offscreen_non_enemy_contact` reports `allied`, `rescuable` or `neutral`. An off-screen `own_under_attack` alert carries `minimap_pixel`. When the victim lies wholly outside the viewport, a location alert can add `camera_target` and a known `victim_type_name` or an opaque `victim_type_token` when type information is available. The alert omits the individual victim ID and repeats at most once per two real seconds per victim. Use the alert to orient the camera. Acquire a current view before any point selection or ground click.
- **Unit Tips.** A delivered name must match a unit keyword on first learning. Both `partial_learned` and `fully_known` in the existing catalog prevent repeat offers. Command cards cannot trigger a unit Tip. Acknowledged unit Tips are shared across official missions using the same knowledge store. An unacknowledged offer can be retried on its original profile. `isolated_scope` disables in-game Tips. Startup delivery is independent.
- **Searching unlocked Tips (`TipsRuntime.reference_read`):** Searches or pages through local offers and unit Tips acknowledged through the same shared store (`tip_id` for exact lookup; `query` as sole selector for case-insensitive substring or multi-token match across IDs, text, unit names, and button names; `limit` and `cursor` / `next_cursor` for pagination). Mission-objective extraction strips leading bullets and ignores empty, `S`, `MISSION OBJECTIVES`, or `OBJECTIVES` header lines.

---

## 5. Supported Builds

- **Default build (`v69 / ABI 27`).** The 676-byte `ScapiState` and 68-byte `ScapiOwnUnit` have the same sizes as in v63. Some v63 builds shared filenames despite differences in supported features. Build the DLL and loader together and use the matching Python decoder, collector and cleanup inventory. Worker job variants, panel text, optional tables and the visible-death hook need the corresponding revision. This targets original StarCraft 1.05 x86 at the selected local path. Modified layouts are unsupported.
- **Optional diagnostic build (`v50 / ABI 28`):** Built via `tools/build_native.py --visible-phase-diagnostic` and paired with `tools.stage5_visible_phase_client` for visible-phase diagnostics only (not covered by `session_native_cleanup` withdrawal verification). Supporting any other executable binary layout requires a dedicated native adapter.
