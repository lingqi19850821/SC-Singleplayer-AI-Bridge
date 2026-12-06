# API Integration Guide (For Host Developers)

This guide explains how an external host application connects to `scapi`, runs a gameplay session from startup handshake through clean native shutdown, and handles action tickets, observations, and events.

- Want an AI coding assistant to wire up the setup and host loop for you? Point your assistant to [AI_INTEGRATION_GUIDE.md](AI_INTEGRATION_GUIDE.md).
- Looking for exact class constructors and method signatures? See [API_REFERENCE.md](API_REFERENCE.md).

> **Naming convention:** In `scapi` modules (`player_runtime`, `player_context`, `player_authored_not_api_verified`), **"player"** refers to the AI agent/role playing *StarCraft* through the API. **"Trusted host"** refers to your embedding application that owns process verification, model transport, and menu/session lifecycle.

---

## 1. Architecture Overview

```text
+-----------------------------------------------------------------------+
| StarCraft 1.05 x86 (D:/Starcraft/starcraft.exe)                       |
|   +-- Injected Native Bridge (v61 / ABI 27)                           |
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
| Request dispatch | `scapi.player_runtime.ReadyRuntime` | Validates startup completion, ownership, and tickets, then dispatches agent requests. |
| Automatic push stream | `AutomaticInformation`, `DeliveryOutbox` | Samples allowed state, persists notifications, tracks 3-step delivery, and emits snapshots/patches. |
| Event capture | `scapi.events.EventLog`, `tools.stage4_event_journal.Journal` | Persists and reads events from an explicitly bound native capture run. |
| Knowledge & memory | `PanelKnowledge`, `TerrainReference`, `BuildingMemory`, `ExperienceStore`, `TipsRuntime` | Stores learned HUD facts, scouted terrain/buildings, role-separated agent notes, and unlocked Tips. |
| Session lifecycle | `scapi.lifecycle.Lifecycle` | Tracks save/load/restart permits, menu rate limits, cooldowns, and host receipts. |
| Native host tools | `tools.stage5_client.Client`, `tools.native_loader_runtime`, `tools.session_native_cleanup` | Low-level mailbox transport, loader preflight, per-episode builds, and verified hook/IAT restoration. |

---

## 2. Session Lifecycle in Five Steps

### Step 1 — Verify the Process and Construct `Stage5`

After your host has verified the exact *StarCraft* 1.05 process (`pid`, 64-bit `process_creation` time, executable path, and single resident bridge installation) and started event capture, attach `Stage5`:

```python
api = Stage5(
    pid,
    knowledge_path=...,
    bookmark_path=...,
    building_memory_path=...,
    shared_knowledge_path=...,          # optional, used with 'official_standard'
    knowledge_mode='official_standard', # or 'isolated_scope'
)
```

- Pass host-controlled, writable SQLite paths for the profile databases. Bind `pid` together with the exact process creation time, current `epoch`, and run identity.
- **`knowledge_mode='official_standard'`** (with an explicit `shared_knowledge_path`) attaches a verified cross-mission static library of previously learned unit stats, weapons, skills, supply facts, building footprints, and `detector: True` flags. Live unit counts, upgrades, and mission `build_options` still come from the current episode.
- **`knowledge_mode='isolated_scope'`** keeps all learning strictly inside the current episode database without attaching any shared store.
- **Two-second HUD learning rule:** Detailed single-unit stats and skills require keeping one selected unit or building visible for two seconds (the timer survives camera movement, and resets if the selection or visibility rules change). Keeping 2–12 owned units of the same type selected for two seconds learns their shared visible command-card labels without creating a single-unit stat signature.

### Step 2 — Construct `ReadyRuntime` and Optional Role Notebooks

Wrap the bound `Stage5`, `EventLog`, and `Lifecycle` instances in `ReadyRuntime`:

```python
runtime = ReadyRuntime(
    api,
    events,
    log,
    profile_id=...,
    lifecycle=...,
    run_ref=...,
    capabilities=(), # advertise only lifecycle capabilities your host actually implements
    tutorial_depot_limit=None,
    tutorial_new_depot_intents=None,
    diagnostics='full',
    role_experience_paths=None,
    shared_experience_paths=None,
    shared_experience_profile='official_standard',
)
```

- **Role experience notebooks (`ExperienceStore`):** `role_experience_paths` and `shared_experience_paths` map role names (`'operator'`, `'tactics'`, `'interaction'`) to per-role SQLite files. Underlying storage uses `ExperienceStore(store, *, profile_id, shared_store=None, shared_profile_id=None)`, keeping `episode` notes separate from optional cross-episode `global` notes.
- **Notebook operations:** `execute_role_experience(store, *, role, args, runtime_run_ref, offline=False)` validates `record`, `revise`, `refute`, `promote` (requires a configured `shared_store`), `delete`, and `list`. Global notes are recalled via `ExperienceStore.list(author_role=<role>, scope='global')` or `read(...)`.
- **Offline notebook CLI:** [tools/role_experience_cli.py](../tools/role_experience_cli.py) reads one JSON request on stdin to list or maintain `global` notes without a running game (pass an explicit absolute `--shared-experience-dir` in `official_standard` mode, and `scope='global'` for offline `record`; episode writes and `promote` require a live episode).

### Step 3 — Complete the Startup Tips Handshake (Required Gate)

**Gameplay operations are gated until startup delivery completes.** Before dispatching agent actions:

1. Call `startup_page(...)` to fetch a page of startup context and initial Tips.
2. Deliver and flush that content to the agent session.
3. Acknowledge the delivered Tip IDs with `delivered_startup(ids)`.
4. Repeat until `startup_complete` is `True`.

Any gated gameplay request sent before `startup_complete` is `True` will be rejected with `startup_tips_not_delivered`.

Your embedding host also maps advertised tool/adapter names (`scapi_action`, `scapi_reference`, `scapi_context_ready`; see `player_context.startup_context`) to your model transport endpoints.

### Step 4 — Stream `AutomaticInformation` and Dispatch Actions

Run `AutomaticInformation(runtime, outbox, publish)` alongside `ReadyRuntime.handle(request)`:

- **Push delivery (`DeliveryOutbox`):** Your host drives periodic sampling, records message receipt via `DeliveryOutbox.receive(id, ...)`, and marks items `processed(id)` once consumed. Apply RFC 6901 patches only within the same run and source, and preserve original observation timestamps.
- **Action requests (`ReadyRuntime.handle`):** Pass `{"op": ..., "args": ..., "id": ..., "purpose": ...}` to execute public gameplay operations (for internal `dispatch(op, args)` calls, enforce the same initialization, ownership, lifecycle, and authorization checks). At most one request owns the native mailbox at a time.

### Step 5 — Clean Shutdown and Native Withdrawal Verification

1. Call `Stage5.close()` to close Python connections and database handles.
2. For full native bridge withdrawal: disarm actions, let any in-flight mailbox request finish, stop and drain the event collector, and run `tools.session_native_cleanup` (`NativeCleanupAttempt` / `verify_native_cleanup`) to obtain fresh verification that hooks and IAT entries are restored (`fully_withdrawn=True`). Inert DLL memory may remain allocated until normal game exit.

#### Native Host Helpers (`tools/`)

- **`tools.native_loader_runtime.prepare_loader_runtime`** — Copies an approved loader to a private runtime path and validates process tokens before execution; verify game access again after loader completion before enabling actions.
- **`tools.native_episode_artifacts.build_episode_candidate(*, compiler=None)`** — Offline helper that copies unchanged bridge bytes and compiles a unique next-episode loader in a fresh auto-generated directory (pass `compiler=...` or set `SCAPI_TCC`; reparse paths are validated).
- **`tools.stage4_event_collector`** (`StreamReader` and `main(client_factory=...)`) — Reads native events into `Journal` before advancing the native cursor, holding a single writer lease independent of the action mailbox. Note that the module CLI defaults to a Stage4 client; supply `tools.stage5_client.Client` for **v61 / ABI 27** (or `stage5_visible_phase_client.Client` for a `v50` diagnostic build). Use a read-only reader when inspecting events without advancing the native cursor.
- **`tools.session_native_cleanup`** — Verifies active bindings, original code bytes, event drain, hook removal, and IAT restoration for **v61 / ABI 27** and recognized prior `v49` and `v51`–`v60` builds. **Note:** If an action returned `outcome_unknown`, preserve the active bridge rather than forcing cleanup mid-uncertainty. Also note that the optional **v50 / ABI 28** diagnostic candidate is not supported by `verify_native_cleanup`.

---

## 3. Tickets, Coordinates, and Action Responses

### Ticket & Coordinate Rules

- **Preserve tickets losslessly:** Keep complete `SelectionTicket`, `ButtonTicket`, `TargetTicket`, `ProductionTicket`, and `CargoTicket` fields intact. Across JSON boundaries, use `scapi.wire_identity` so 64-bit `process_creation` timestamps stay exact decimal strings.
- **Distinct coordinate domains:** Screen selections must start inside the playable viewport (outside HUD elements), whereas already-selected own units may receive allowed off-screen target orders. Do not mix viewport pixels, world coordinates, integer minimap pixels, tile coordinates, and placement anchors/footprints.
- **Respect human pauses:** Existing human pauses and `menu_open` states remain human-owned. Save, load, and restart actions require an external host executor and fresh process/session rebinding afterward.

### Common Action & Command-Card Statuses

| Public Result / Reason | Native Code (if applicable) | Meaning & Recommended Host/Agent Handling |
| --- | --- | --- |
| `enqueued` | — | Order was admitted into the game UI. Confirm actual movement, construction, or production from subsequent observations/events. |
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
- **Production vs. research & cross-mission union:** `PanelKnowledge` separates category 5 `production_options` from category 4 `research_options`. With an `official_standard` shared store, persistent skills and cross-mission capability unions appear under `learned_capabilities`: each unit has `status` `'current_mission'` or `'prior_mission'` (current-mission facts take precedence), plus sparse `unavailable_in_current_mission` markers. Always check the live command card for current button enablement.
- **Static footprints:** Legally observed building and Addon dimensions appear under `footprint` (pixel size, tile size, and 16 px terrain-grid size when known) and can be reused across missions via `official_standard`. Check live `build_sites`, `placement_preview`, or `placement_grid` before placing.

### Building Placement, Addons, Landing, and Placement Grids

- **Terran Addon search (`AddonPlacementSearch`):** Used by `AutomaticInformation` during pending addon placement. Each scan previews up to four candidate sites (trying the aligned parent-building origin first). Place the addon with a separate action. Sites that hit transient `busy` remain eligible on the next scan; `outcome_unknown` halts the search immediately; changing selection, target, or camera cancels the preview with `placement_changed_during_preview`.
- **Viewport placement grid (`Stage5.placement_grid(ticket)`):** Trusted-host read requiring an active `TargetTicket`. Returns 32 px `grid` rows (`G` = visibly valid, `R` = blocked, `F` = explored fog where a direct attempt is permitted while hidden blockers remain unknown), `grid_origin`, viewport/generation metadata, `terrain_grid`, optional `creep_grid`, footprint geometry, and `engine_click_offset` (combine `grid_origin`, row/column, and `engine_click_offset` to compute the click point). Selection, target, or camera changes invalidate the grid.
- **PNG rendering (`placement_raster(grid)`):** Pass the **entire dict** returned by `Stage5.placement_grid(ticket)` to `scapi.placement_grid_image.placement_raster(grid)` to receive `{"encoding": "png_base64", "width": ..., "height": ..., "data": ...}`. Hosts calling `AutomaticInformation.action_feedback(...)` automatically receive text rows and optional `raster` under `placement_grid` upon entering placement mode or moving the camera during active placement (text rows remain available even if image rendering fails).
- **Flying-building landing (`build_sites`):** During a verified pending Land order, `build_sites` returns `placement: "land"`, the target generation, and a `landing` summary containing visible-legal and explored-fog counts plus `first_legal_start` and `engine_click_point` when visible legal sites exist.

### Terrain Grids, Own-Unit Overview, and Frame Clues

- **Viewport & remembered terrain:** `AutomaticInformation` publishes `screen_terrain` and `screen_terrain_creep` (one character per 16×16 px cell, with origin, camera, ramp/no-build/blocking overlays, and live vs. remembered creep). `TerrainReference.read(args)` supports `format='cells'` (default) or `format='grid'` (`?` marks unstored tiles; remembered creep appears as fog creep).
- **Stationarity, carried items & building damage:** Eligible `own_units` entries may include `stationary_s` (`15`, `30`, `60`, `120`, `180`, `300`, `600` seconds; sampling gaps add zero time, and movement or disappearance resets it), `carried_by` / `carrying_mission_item` for worker-carried mission items (including transport tracking), and `building_appearance.damage_effect_count` on visible buildings.
- **Frame-based minimap & fog clues:** `scapi.minimap_display.read_minimap_display(target, geometry, capture=..., viewport=...)` takes current HUD geometry and a synchronous 640×480 RGB capture callback (verifying authorization, process identity, and foreground ownership before and after capture) to return a text grid, PNG raster, and color-region markers. Optional `viewport_appearance` uses the same frame and lawful fog evidence; persistent appearance matching additionally requires an appearance store and a fresh `confirm_current` callback, and should be treated only as possible visual resemblance.

### Events, Off-Screen Alerts, and Unlocked Tips

- **HUD feedback events:** `EventLog` records local `ui_error` and `vespene_geyser_depleted` strings independently of any command-card button `error_text` (story dialogue and nuclear alerts keep their dedicated event types).
- **Off-screen contacts & under-attack alerts:** `offscreen_non_enemy_contact` reports `relation` as `allied`, `rescuable`, or `neutral`. An `own_under_attack` event with `offscreen=True` includes `minimap_pixel`, plus a derived `camera_target` and optional opaque `victim_entity_token` when the victim is wholly outside the viewport (rate-limited to ≥2 real seconds per victim). Move the camera and acquire a fresh viewport observation and ticket before issuing unit orders.
- **Searching unlocked Tips (`TipsRuntime.reference_read`):** Searches or pages through Tips already offered to the profile (`tip_id` for exact lookup; `query` as sole selector for case-insensitive substring or multi-token match across IDs, text, unit names, and button names; `limit` and `cursor` / `next_cursor` for pagination). Mission-objective extraction strips leading bullets and ignores empty, `S`, `MISSION OBJECTIVES`, or `OBJECTIVES` header lines.

---

## 5. Supported Builds

- **Default build (`v61 / ABI 27`):** Uses a 676-byte `ScapiState` and 68-byte `ScapiOwnUnit`, targeting *StarCraft* 1.05 x86 at `D:/Starcraft/starcraft.exe`.
- **Optional diagnostic build (`v50 / ABI 28`):** Built via `tools/build_native.py --visible-phase-diagnostic` and paired with `tools.stage5_visible_phase_client` for visible-phase diagnostics only (not covered by `session_native_cleanup` withdrawal verification). Supporting any other executable binary layout requires a dedicated native adapter.
