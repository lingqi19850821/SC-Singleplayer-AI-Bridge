# Instructions for an AI integrating or using SC Singleplayer AI Bridge

Audience: an AI agent helping a user set up this repository, implement an integration, or control a game through an already integrated API.

Read this file before proposing commands or generating an adapter. Use the current source for signatures and behavior. `MUST` marks an integration requirement. Execute commands only within the user's current authorization.

## 1. Identify the task and the available layer

This repository provides a Windows Python API and an x86 native bridge. The integration supplies the application host, model backend and any client or transport it uses.

Choose the workflow for the user's task.

| User task | Workflow |
| --- | --- |
| Understand the API | Read this guide, the interface reference and relevant source for entry points and prerequisites. |
| Prepare/build the repository | Locate an existing compatible Python and compiler, run the import check and build the default native artifacts. |
| Connect this API to an AI/application | Reuse a compatible host or implement the host responsibilities in section 4. |
| Play through an existing integration | Use the host's advertised action and information channels and honor the user's stop conditions. |

Investigate and configure within the user's authorization. Ask for any user-specific prerequisite you cannot obtain when it is needed.

Use these sources in order:

1. [Repository overview](../README.md) and [integration contract](API.md).
2. [Interface signatures](API_REFERENCE.md). Inherited methods are listed under their base classes.
3. The implementation for the operation you will expose. Use the player-request boundary in section 5.1 to choose model-facing operations.
4. [License and source notices](../NOTICE.md) when redistributing an integration.

## 2. Resolve configuration before execution

Use explicit configuration owned by the host. Model action requests must not supply executable paths, database paths, arbitrary native addresses, or a replacement game identity.

| Value | Current requirement |
| --- | --- |
| `repo_root` | The absolute root of this checkout, discovered on the user's machine. Run Python with this root on the module search path. |
| `python_exe` | Windows **64-bit Python 3.12**. Reuse an existing suitable environment. The API uses the Python standard library. |
| `tcc_exe` | An existing **32-bit x86 TinyCC** executable with its accompanying headers and libraries. Compiler architecture differs from Python architecture. |
| `game_exe` | StarCraft **1.05 x86** with the supported layout at **`D:/Starcraft/starcraft.exe`**. |
| `profile_id` | A nonempty, stable identifier for this user's legitimate knowledge/profile stores. |
| profile database paths | Explicit writable paths for knowledge, optional shared knowledge, bookmarks, building memory, lifecycle, durable delivery and per-role episode/global experience. Preserve the intended profile; do not erase learning to make startup succeed. |
| `save_dir` | The existing save directory for the actual game installation, verified by the host. `Lifecycle` requires it even when no optional menu capability is advertised. |
| session identity | Fresh PID, exact process creation FILETIME and current native epoch. |
| action interval | Explicit integer milliseconds, at least **334**, less than `2**31`. Camera, selection and commands share the action budget. |
| attention intervals | Explicit positive integers for view, dynamic, detail and contact attention, each less than `2**31`. Preserve and deliver the actual configured values. |
| text encoding | Automatic sampling uses `cp1252`. Pass the encoding explicitly to `EventLog`. Review the integration before using a different localization. |

If the game path, version or layout differs, stop setup and report the compatibility mismatch.

## 3. Build and perform a non-attaching import check

These commands are for a future setup task authorized by the user. `$Python` and `$Tcc` below mean the absolute executable paths you have actually discovered; resolve them before running the commands. The working directory is `repo_root`.

```powershell
& $Python -B -c "from scapi import Stage5, SelectionTicket, ButtonTicket, TargetTicket, ProductionTicket, CargoTicket; from scapi.player_runtime import ReadyRuntime; from scapi.experience import ExperienceStore, execute_role_experience; print('API imports OK; no game attachment attempted')"
```

```powershell
& $Python -B tools/build_native.py --tcc $Tcc
```

The default build creates:

- `build/stage5/scapi_stage5_v61_gas_depletion.dll`
- the byte-identical `build/stage5/scapi_stage5_v61_next_episode.dll`
- `build/stage5/stage5_loader_v61_gas_depletion.exe`
- `build/stage5/stage5_loader_v61_next_episode.exe`

[The builder](../tools/build_native.py) compiles PE32/x86 output and verifies each loader's embedded DLL path. It refuses existing outputs and competing build ownership. Before retrying, identify the lock owner and preserve any image that may still be resident. Use `--output-dir` for isolated compilation and the approved paths for default clients and loader preparation.

Use **v61 / ABI 27** for this integration. The gas-depletion and next-episode images pair a 676-byte `ScapiState` with a 68-byte `ScapiOwnUnit`. `--visible-phase-diagnostic` builds the **v50 / ABI 28** candidate for the diagnostic transport described in section 4.2. `NativeCleanupAttempt` supports v61 / ABI 27 and recognizes v60/v59/v58/v57/v56/v55/v54/v53/v52/v51/v49 for legacy cleanup.

Construct `Stage5(pid, ...)` after host preparation. Construction opens the bridge connection, creates or opens stores, and starts owned workers, including the game-exit cursor reset waiter.

## 4. Implement or locate the trusted host

There are two distinct roles:

- **Integration AI / trusted host:** owns process verification, installation, capture, persistence, sampling, delivery, readiness, menu execution and cleanup.
- **Game-playing AI:** receives only lawful public observations and current tickets; submits allowed intentions through the host's player-request boundary.

Do not expose `tools.*`, `_client`, `reader`, `peek()`, raw native snapshots, arbitrary `getattr` dispatch or arbitrary Python evaluation as game-playing tools.

Implement these responsibilities in the host or verify that the existing host provides them.

| Responsibility | Repository primitive | Host work still required |
| --- | --- | --- |
| Prepare native execution | [`prepare_loader_runtime`](../tools/native_loader_runtime.py) | Verify game identity/layout and installation state; preserve pre-install originals; launch and own the actual loader process. |
| Capture events | [`StreamReader`, collector `main`](../tools/stage4_event_collector.py), [`Journal`](../tools/stage4_event_journal.py) | Match the v61 client. Manage collector startup, handshake and exit, and persist before native ACK. |
| Public API | [`Stage5`](../scapi/stage5.py) | Choose stores, preserve identity and serialize access on its owning worker. |
| Request boundary | [`ReadyRuntime`](../scapi/player_runtime.py) | Supply bound API/events/lifecycle, log, profile and run; implement model/tool transport. |
| Automatic information | [`AutomaticInformation`, `DeliveryOutbox`](../scapi/automatic_information.py) | Schedule sampling and implement durable publisher, transport receipts and delivery effects. |
| Menu/session changes | [`Lifecycle`](../scapi/lifecycle.py) | Execute actual permitted menu input, observe outcomes and rebind changed sessions. |
| Stop | [`NativeCleanupAttempt`, `verify_native_cleanup`](../tools/session_native_cleanup.py) | Freeze new work, establish real quiescence, drain owned workers and verify restoration. |

The host implements adapters for any `scapi_action`, `scapi_reference`, `scapi_context_ready` or GUI/CU tools it advertises, and supplies `PlayerSession` if its application uses that abstraction. If you use the optional reference-tool naming convention in `player_context.startup_context`, provide the corresponding reference tool.

### 4.1 Prepare and install the native bridge

1. Verify the actual game path, PID, creation time, supported layout, existing resident images and absence of an unresolved previous installation attempt.
2. Capture the restoration baseline before installation. The host snapshot must satisfy `validate_original_snapshot` in the cleanup module, including the current identity/run/candidate, protocol 27, state size 676, the complete 73-span historical code inventory, five ping ABI spans, IAT/system-module evidence and resident inventory.
3. Call `prepare_loader_runtime(source_loader)` with the approved loader path. It returns a `LoaderRuntime`, creates a private execution copy and probes the token of a suspended child. If its `receipt` has `status="ready"` and `game_access_verified=False`, continue with the game identity and bridge health checks below.
4. Use `LoaderRuntime.execution_path` for execution, call `mark_execution_started()` before attempting launch, and preserve exact argv, stdout/stderr, exit and child identity. The [loader CLI](../native/stage3_loader.c) takes `PID ABSOLUTE_BUILT_DLL` and validates the compiled DLL path and fixed game path. Verify the game's creation time around execution.
5. Call `close(completed=True)` after confirming execution exit. If the exit remains unknown, use `close()` and retain the attempt and its receipt. `NativeLoaderRuntimeError.receipt` records preparation or cleanup failures.
6. Inspect the fresh matching bridge through the host's native client, initially with gameplay actions disabled. Confirm ABI, epoch, hooks and actual settings before continuing. Do not retry an unknown installation or install the same image twice.

The game-exit cursor waiter uses `SPI_SETCURSORS` to reset the system pointer scheme once the exact game process exits. The waiter may outlive the API process. See [cursor recovery](../scapi/cursor_recovery.py).

### 4.2 Establish capture and session ownership

For v61 / ABI 27 use `tools.stage5_client.Client`. Bind the collector explicitly to that client because the CLI defaults to Stage4. For the v50 / ABI 28 diagnostic candidate, use its matching visible-phase transport. Legacy cleanup compatibility is listed in section 3.

Two integration choices exist:

- Embed `tools.stage4_event_collector.main(client_factory=Stage5Client, evidence_stage=..., evidence_root=...)` in a host-owned collector entrypoint. `main` reads `sys.argv`; its `--pid`, `--capacity`, `--batch-limit`, `--poll-ms`, `--journal`, `--status-file`, `--stop-file` are explicit. The existing wrapper restricts its evidence root and output paths to a checkout-local tree. Use unused status/stop paths for each actual attempt.
- Implement equivalent ownership using `StreamReader` and `Journal`. This requires the same generation checks, durable writes, ACK order and cleanup as the existing collector.

The host must serialize capture ownership within each exact game process. Before a new `capture-start`, verify the prior generation's successful `capture-stop`, final durable drain, closed journal and collector exit. The game process reuses its native event ring across generations. Keep actions closed if any prior result is unclear and inspect the original binding.

The initial sequence is `capture-start` → fresh `events_generation` → `StreamReader(client, generation, acknowledger=True)` → `Journal.start_run(reader.epoch)` → verified open journal/native capture binding. The collector persists each batch before advancing the native cursor and holds a single writer lease for that capture binding. The writer advances the event header independently of the game action mailbox. A read-only reader leaves the cursor alone. Use `Journal.append(..., ack=reader.acknowledge)`. After the final drain, close the writer on its owning thread to release its lease. Wait for and validate the actual running handshake, including process creation time, epoch, capacity and capture generation.

Keep these identifiers distinct:

| Identifier | Representation / meaning |
| --- | --- |
| `journal_run_id` | Integer returned by `Journal.start_run`; used by `EventLog`. |
| `run_ref` | Nonempty host string passed to `ReadyRuntime` and public frame provenance. |
| cleanup `binding.run_id` | Nonempty host string identifying the cleanup ownership scope. |
| `capture_generation` | Positive native generation bound to this collector. |
| `process_creation` | Exact FILETIME integer inside Python; canonical decimal string at the public JSON boundary. |

Collector recovery requires both `--resume-run` and `--attach-generation`, the same capacity/generation and a matching still-open journal epoch. Use `--drain-only` with an existing run. Resolve an earlier collector before opening a fresh run.

### 4.3 Construct the bound API/runtime

Construct these objects on their owning worker using real, verified values:

```python
api = Stage5(
    verified_pid,
    knowledge_path=knowledge_db,
    bookmark_path=bookmark_db,
    building_memory_path=building_memory_db,
    shared_knowledge_path=shared_knowledge_db,
    knowledge_mode="official_standard",
)
events = EventLog(journal_path, journal_run_id, encoding="cp1252")
lifecycle = Lifecycle(lifecycle_db, profile_id=profile_id, save_dir=verified_save_dir)
lifecycle.bind_session(verified_session)
runtime = ReadyRuntime(
    api, events, private_log,
    profile_id=profile_id,
    lifecycle=lifecycle,
    run_ref=run_ref,
    capabilities=implemented_menu_capabilities,
    diagnostics="minimal",
    role_experience_paths=role_episode_dbs,
    shared_experience_paths=role_shared_dbs,
    shared_experience_profile="official_standard",
)
```

Supply the host-owned values shown above. Import `Stage5` from `scapi`, `EventLog` from `scapi.events`, `Lifecycle` from `scapi.lifecycle`, and `ReadyRuntime` from `scapi.player_runtime`. Give `private_log` a private writable text stream with `write()` and `flush()`. Pass the menu capabilities implemented by the host, or an empty tuple. Add Tutorial-specific budgets only for that requested scenario.

`shared_knowledge_path` is optional. With `knowledge_mode="official_standard"` it attaches a caller-supplied shared library of previously verified static unit, weapon, skill and supply facts, including lawfully learned `detector: True`. Use `isolated_scope` to disable shared static learning. The selected-panel two-second HUD dwell continues through camera movement and restarts when the selection or visible rules change. After two seconds, a homogeneous selection of 2–12 own units can learn shared command-card labels. Read the current selection and enabled card for unit details and action permission.

`verified_session` must contain **exactly** `pid`, `process_creation`, `epoch`, each a positive Python integer. Call `bind_session` after verifying the live process, epoch and capture handshake. Use the same value for `lifecycle.profile`, runtime `profile_id` and the episode experience profile. Configure the shared experience profile separately. Before a later `runtime.attach(...)`, suspend the previous API/events, verify the bridge and rebind the lifecycle.

### 4.4 Deliver startup context and Tips, then enable actions

1. Configure actual native attention via the trusted client's `configure_attention(view_ms=..., dynamic_ms=..., detail_ms=..., contact_ms=...)`. Choose the action interval explicitly; keep actions disabled during preparation.
2. Obtain a current verified health/settings snapshot. Use [`startup_context`](../scapi/player_context.py) if its reference adapter is implemented, and deliver the actual settings, capabilities and session identity to the player.
3. While `runtime.startup_complete` is false, call `runtime.startup_page(limit=..., text_budget_bytes=...)`. On `budget_required`, retry the read with `required_text_budget_bytes` as the text budget. Fully deliver and flush each successful page before `runtime.delivered_startup([item["id"] for item in page["items"]])`. Repeat until startup is complete.
4. Check user authorization, readiness for the verified candidate and session, and current game control conditions.
5. Enable actions through the trusted client with `arm(True, interval_ms=...)`, read back current settings and call `validate_armed_settings(snapshot, delivered_settings)`. Admit actions only while `control_state().actions_allowed` is true.

## 5. Supply automatic information and a player action channel

### 5.1 Route information through the host

`ReadyRuntime.handle(request)` is the player-request boundary. It deliberately rejects every operation in `INFORMATION_OPS` with `information_is_automatic`, including `observe_view`, `resources`, `current_selection`, `command_card`, `events`, `tips_pending` and lifecycle status queries.

Use automatic sampling and, where required, `runtime.dispatch(...)` or typed `Stage5` reads inside the trusted host. Expose the player action schema through `ReadyRuntime.handle(request)`.

### 5.2 Implement the publisher and receipts

Create `DeliveryOutbox(db, profile_id)` on an owned SQLite connection, then `AutomaticInformation(runtime, outbox, publish)`. Bind its interval with `information.configure(verified_native_snapshot)`. Schedule `information.step()` on the runtime's owning worker to process one logical read at a time. Keep foreground commands and SQLite operations serialized with this worker.

`publish` is a **host callback you must implement**, with this calling contract:

```text
publish(records, advances=None, handoff_receipts=None)
```

It must durably enqueue the batch before returning. Build an information message with `type="information"`, the correct source `run_ref`, and `records`. Build aligned private effects:

```python
effects = {
    "public_results": [
        {"op": record["source"], "result": record["result"]}
        for record in records
    ]
}
identifier = outbox.enqueue(
    message, effects=effects,
    advances=advances, handoff_receipts=handoff_receipts,
)
```

Preserve record order, source identity, observation timestamps, patch metadata and handoff identities. `enqueue` handles reference-notice metadata and may normalize or suppress a batch. Transmit the persisted pending message from `outbox.pending()`. Keep `effects` and internal receipt metadata private. Retain the source run when recovering historical knowledge notices.

For each pending item `(identifier, message, effects, received)`:

1. Encode and deliver the persisted public message through the host transport with its delivery identifier.
2. Call `outbox.receive(identifier, omitted_records=...)` after a trusted receipt identifies the content delivered.
3. Apply the returned, actually delivered `public_results` using `runtime.after_public_delivery(result, op)` and the corresponding Tip effects. Preserve recovery/idempotence if a crash occurred between receipt and effects.
4. After applying the effects, call `outbox.processed(identifier)` to release the payload and retain receipt bookkeeping.

Use `omitted_records` only with exact index/source/feedback-revision matches and aligned effects. Apply snapshot and patch updates to their correct run/source/base. Use current selection and action tickets for gameplay. The host handles paging and read budgets.

### 5.3 Process a foreground action

The host action loop must preserve this ordering on its owning worker:

```text
validate current request owner/run and readiness
information.flush_partial(before_action=True)
information.flush_learning()
information.preview_command(request)
result = runtime.handle(request)
information.remember_authoring(result)
information.remember_target(result)
feedback = information.action_feedback(request, result)
encode and deliver the final public response + feedback; flush
apply runtime.after_public_delivery only to the results actually delivered
resume automatic sampling / receipt processing, or enter shutdown on failure
```

Run preparation reads only while the runtime is active. If feedback fails, preserve the successful action result and recover the missing feedback without replaying the action. `action_feedback` returns fresh selection/card information where possible and explicitly dated background fields. When `non_atomic=True`, use each field's observation time.

### 5.4 Serialize identities without precision loss

Use [`decode_request`](../scapi/wire_identity.py) for incoming executable identity arguments and `encode_public_frame` for outgoing **frames**, before JSON serialization. Python ticket fields remain integers internally. On the wire `process_creation` is a canonical decimal string; never round it through a JavaScript `Number` or recursively convert unrelated user/experience text.

```python
public_frame = encode_public_frame({
    "type": "response",
    "id": request.get("id"),
    "result": result,
    "feedback": feedback,
})
```

Pass the full response frame shown above to `encode_public_frame`. Keep private logs, developer snapshots and diagnostic exceptions inside the host.

### 5.5 Keep role experience in explicit episode and global scopes

`role_experience_paths` and `shared_experience_paths` are role-keyed mappings using `operator`, `tactics` or `interaction`. `ReadyRuntime` creates one `ExperienceStore(store, *, profile_id, shared_store=None, shared_profile_id=None)` per configured role. The primary episode notebook is separate from the optional global notebook, with a distinct database and profile. Do not point two roles at one writable notebook or merge the scopes.

Query the global scope explicitly with `list(scope='global')` on that role's `ExperienceStore`, supplying the required `author_role` (for example `list(author_role=<role>, scope='global')`), or use a selected `read(..., scope='global')`. If startup needs global notes, deliver only the selected entries. A promotion moves the latest episode revision into the shared global notebook only when that store is configured.

`execute_role_experience(store, *, role, args, runtime_run_ref, offline=False)` is the validated role boundary for `record`, `revise`, `refute`, `promote`, `delete` and `list`. Keep `author_role` host-owned. The offline [role experience CLI](../tools/role_experience_cli.py) reads one JSON object from standard input.

```powershell
'{"operation":"list","scope":"global","limit":16}' | & $Python -B tools/role_experience_cli.py --role operator --shared-experience-dir "<ABSOLUTE_SHARED_DIR>"
```

In `official_standard` mode the CLI requires the explicit absolute shared directory. Use offline requests to list or maintain global notes and pass `scope='global'` for an offline `record`. Writing episode notes and promotion require a connected episode.

### 5.6 Interpret automatic terrain, stationarity and contacts

`AutomaticInformation` publishes `screen_terrain` and `screen_terrain_creep` from lawful view samples. The screen projection uses one character per 16x16px cell with an origin, rows, camera and overlays. Keep current creep separate from last-observed fog creep and treat missing cells as unknown.

`TerrainReference.read(args)` accepts `format='cells'` (default) or `format='grid'` for source terrain. The grid renders a bounded rectangle of stored history. Unstored tiles stay `?` and remembered creep remains fog creep.

Eligible own-unit rows can carry a derived coarse `stationary_s` of `15`, `30`, `60`, `120`, `180`, `300` or `600` seconds. The API accumulates time from fresh, unpaused own observations, excludes gaps, and clears the bucket on movement or disappearance.

A captured `offscreen_non_enemy_contact` event reports `relation` as `allied`, `rescuable` or `neutral`.

### 5.7 Apply command-card and placement feedback

Enabled `command_card` button rows can carry `cost` (`minerals`, `gas`, `supply`, `energy`; zero fields omitted); disabled rows can carry `disabled_text`. A targeting or placing card includes `target_action: "target_at"`. A rejected `not_applied` can add the newly displayed native `error_text`. Selected-panel knowledge separates loaded category 5 `production_options` from category 4 `research_options`. Persistent skills and the cross-mission union available with an `official_standard` shared store are automatic `learned_capabilities` entries with `status` `current_mission` or `prior_mission` and current-mission precedence; `unavailable_in_current_mission` is sparse. Capability entries are learned facts. Determine current button enablement and action permission from current observations.

Legally observed building dimensions and optional Addon geometry appear as `footprint` in unit capabilities and the static knowledge reference. The footprint includes pixel and tile dimensions and the corresponding 16-pixel terrain grid size when those dimensions are known. An explicitly configured `official_standard` shared store can reuse the static geometry across missions. Current placement comes from a fresh `build_sites`, `placement_preview` or `placement_grid`.

While the native redraw guard `0x68c9dc` is set, card/cargo requests may be held for up to 120 ms before returning `observation_pending` (native `SC_OBSERVATION_PENDING`). The request remains unexecuted and cadence is unchanged. The API persists any completed automatic observation and resubmits at most once. A second pending reply is a rejection. If the current-card probe for `activate_button` returns a transient `busy`, re-observe the current card before choosing another action. `queued=True` on a non-queueable button returns `queue_not_supported_on_button` (native `SC_QUEUE_NOT_SUPPORTED`, `31`). Pressing an unrelated button while a target mode is active returns `target_mode_not_cancelled`, with `pending_button_name` when known. Native `SC_PENDING_TARGET` blocks unrelated card button commands until a verified `cancel_pending`.

Pending addon placement uses `AddonPlacementSearch`: at most four previews per scan, parent-site first, transient `busy` re-probed on the next scan without consuming `tried`, and an immediate stop on `outcome_unknown` without switching candidates or retrying. If selection, target or camera identity changes, expect `placement_changed_during_preview` and no command.

`Stage5.placement_grid(ticket)` is a trusted-host read for an active placement with a complete current `TargetTicket`. An observed result contains `grid` rows at 32-pixel origins, viewport and generation fields, `terrain_grid`, optional `creep_grid`, footprint geometry and `engine_click_offset`. `G` is visibly valid, `R` is blocked and `F` is explored fog where a direct attempt is allowed and hidden conditions remain unknown. Use `grid_origin` with the row and column to locate the building's top-left. Use the click offset to derive the engine click point. A changed selection, target or camera invalidates the observation.

Pass the whole observed result to `scapi.placement_grid_image.placement_raster(grid)` to obtain `{encoding: "png_base64", width, height, data}`. A host that already calls `AutomaticInformation.action_feedback(...)` can receive these rows and optional `raster` under `placement_grid` after an action enters real placement mode or an applied camera-changing action while placement is still pending. The text rows remain usable if rendering fails. When a host needs to render its own observed grid, use:

```python
from scapi.placement_grid_image import placement_raster

placement = api.placement_grid(current_target_ticket)
if placement["status"] == "observed":
    rows = placement["grid"]
    png = placement_raster(placement)
```

Use the current `TargetTicket` supplied by the verified placement. `rows` carries the text grid and `png["data"]` carries the base64-encoded image.

During a verified pending Land operation, `build_sites` can return `placement: "land"`, the current target generation and a `landing` summary for the selected flying building. The summary contains observed legal and explored-fog counts. When a visible legal start is available it also includes `first_legal_start` and `engine_click_point`.

### 5.8 Interpret map clues, events and offered Tips

The trusted host can call `scapi.minimap_display.read_minimap_display(target, geometry, capture=..., viewport=...)` with current HUD geometry and a synchronous capture callback. The callback verifies authorization, exact process identity and foreground ownership before and after sampling fresh 640×480 packed RGB pixels. The helper crops the visible minimap and returns a text grid, a PNG raster and color-region markers. Marker regions are visual evidence. Optional `viewport_appearance` uses the same frame, lawful current viewport and fog evidence. Persistent samples and name matches additionally require an appearance store and a successful fresh `confirm_current` callback. Treat a match as a possible visual resemblance.

The own-unit overview can link an eligible carried mission item to its worker using `carried_by` and can follow the observed carrier or transport for its position. A worker carrying an eligible item without an own item row may expose `carrying_mission_item` with its name and knowledge token. The visible building projection can include `building_appearance.damage_effect_count` when legally visible.

`EventLog` exposes original local display text as `ui_error` and `vespene_geyser_depleted`. Ordinary story text and the separate nuclear event retain their own types. These journal records are independent of a button response's `error_text`.

An `own_under_attack` alert with `offscreen=True` provides a `minimap_pixel`. A location alert for a victim wholly outside the visible viewport also provides a derived `camera_target` and may include an opaque `victim_entity_token`. Repeated location alerts are at least two real seconds apart per victim. Use current observations and tickets for actions. Qualifying visible weapon impacts keep their existing on-screen feedback.

`TipsRuntime.reference_read(query=..., limit=..., cursor=...)` searches only Tips already offered to this profile. It case-insensitively matches the complete query as a substring, or every whitespace-separated token, across id, text, unit names and button names. `query` cannot be combined with `tip_id` or `cursor`; use `next_cursor` for pagination. Objective evidence strips leading bullets and rejects empty, `S`, `MISSION OBJECTIVES` or `OBJECTIVES` residue.

## 6. Instructions for the game-playing AI

Use the integration's advertised transport. Request schema:

```json
{"op":"operation_name","args":{},"id":"request-correlation-id","purpose":"short action intent"}
```

Use `id` to correlate requests and responses. `ReadyRuntime.handle(request)` routes allowed operations to `ReadyRuntime.dispatch` and reserves `INFORMATION_OPS` for the host.

Consume automatically delivered observations first. Retain their run, timestamps, availability and provenance. Keep the newest complete current tickets from action feedback or information delivery. Never manufacture a ticket from remembered IDs or discard fields to make it fit.

| Intent | Request sequence / argument rule |
| --- | --- |
| Select an observed actor | `select_at` with world-pixel `x`, `y`, optional `add`; or `select_box` with world-pixel `x1`, `y1`, `x2`, `y2`. Require an actual operable point/rectangle in the current view. Use the returned `selection` or newer feedback ticket. |
| Move or interact | `move_selected`, `right_click`, `attack_move`, `patrol`: complete selection `ticket`, world-pixel `x`, `y`, optional boolean `queued`. |
| Use the minimap | `move_minimap`, `attack_move_minimap`, `patrol_minimap` with a selection `ticket`, **minimap** `pixel_x`, `pixel_y` and optional `queued`. |
| Train/build/research/use a skill | Choose an enabled row on the current automatically delivered command card. Pass its complete `button` and optional `queued` to `activate_button`. |
| Supply a target | If activation returns `target_required`, use its complete `target` in `target_at` with `x`, `y`. For placement use the automatic preview's coordinate/footprint contract; distinguish anchor coordinates from `engine_click_point`. |
| Cancel pending targeting | `cancel_pending` with empty args clears only the pending target mode. |
| Cancel one production item | `cancel_production` with the current `production` ticket and `slot`. Read fresh production feedback for the updated queue. |
| Unload a passenger | `unload_one` with the current enabled cargo row's complete `passenger` ticket. |
| Finish playing | `finish` with empty args requests finishing. The host must still perform verified shutdown. |

For example, after the host has delivered a valid current selection ticket and a lawful destination, the request template is:

```python
request = {
    "op": "move_selected",
    "args": {"ticket": current_selection_ticket, "x": world_x, "y": world_y},
    "id": unique_request_id,
    "purpose": "Move the selected actors to the observed destination",
}
```

Use the delivered ticket and coordinates and execute the request only for an authorized action.

A selection holds up to twelve units. Moving the camera preserves the selection ticket while the selection stays the same. For example, you can select your Barracks, move the camera elsewhere and train a unit using an enabled button on its current command card. The same rule applies to research, upgrades, skills and entering Addon placement mode. Point and box selection and ground placement clicks still require coordinates inside the current viewport. See [`Stage5.control_guide()`](../scapi/stage5.py). Use the coordinate domain required by each operation: world pixels, 32-pixel tiles, 8-pixel walk cells or minimap pixels. Treat absent or `unavailable` fields, unknown terrain and old sightings as unknown current state. Respect an existing human pause.

### Interpret outcomes before choosing another action

| Result / reason | Required interpretation |
| --- | --- |
| `selected` / `applied` | That operation was accepted at its stated layer; use returned/current feedback and verify the intended visible effect as needed. |
| `enqueued` | The game queued the command. Wait for current feedback on movement, construction or training. |
| `target_required` | The operation needs another target step with the returned target ticket and `target_action: "target_at"`. |
| `busy` | The operation remains unexecuted. Re-observe the selection and command card before choosing another action. |
| `queue_not_supported_on_button` | If the action is still intended, submit a fresh unqueued request using the current card. |
| `target_mode_not_cancelled` | A pending target still owns the next UI action. Only a verified `cancel_pending` clears it; unrelated card buttons remain blocked. |
| `rejected` with stale ticket/generation/epoch or different process | Use fresh context and tickets. If the session changed, wait for the host to rebind. |
| `read_current_enabled_command_card` | Wait for a current automatically delivered enabled card and use its button ticket. |
| `information_is_automatic` | Read the automatic information channel for this operation. |
| `startup_tips_not_delivered` | Let the host complete Tips delivery and record its receipts. |
| `outcome_unknown`, timeout, uncertain installation or `automatic_retry=False` | Preserve the attempt, keep automatic retry disabled and use fresh independent observation to resolve its outcome. |
| `runtime_stopped`, `runtime_suspended`, menu/session pending | Let the host complete the applicable stop, rebind or permit flow. |

## 7. Menu operations and session changes

Optional player requests `save_game`, `load_game`, `restart_mission` require actual host capabilities `save`, `load`, `restart`. `objectives` is also a lifecycle capability, but its information path is host-owned. Advertise only capabilities you have implemented.

`Lifecycle.request(...)` creates a permit. The host executes the menu operation in this order.

1. Quiesce the bound runtime and call `host_begin(op_id, session=..., quiescent=...)` with verified values for exactly `actions_disabled`, `building_closed`, `events_stopped`, `no_request_in_flight`, `native_interval_elapsed`.
2. Before **each** actual menu input call `claim_menu_input(op_id)` and require `status="allowed"`.
3. Observe the result and call `host_finish(op_id, outcome=..., evidence=...)` with all required evidence fields in [lifecycle.py](../scapi/lifecycle.py).
4. For load/restart, retain same-process identity, verify the new epoch and capture binding, reject old tickets, then `bind_session` to the receipt's expected new session. On `rebind_required`, wait for the new session binding before using the API.
5. Before resuming after any resolved menu operation, including save/objectives, restore and verify capture and owned API workers. If `runtime.suspend()` was used, construct fresh API/EventLog objects and call `runtime.attach(...)` after the verified capture handshake and applicable lifecycle binding. Reuse a healthy resident image. Complete startup delivery and readiness and restore the delivered settings before re-enabling actions.
6. Reconcile an unknown outcome through `host_reconcile` with fresh independent evidence. Preserve the 300-second save cooldown and registered save-slot rules.

Save, restart or enter the next mission only when the user's requested gameplay scope authorizes it.

## 8. Stop and release ownership

Prepare the shutdown sequence before enabling gameplay.

For the current v61 / ABI 27 binding:

1. Freeze new player actions and stop scheduling new reads; disable action admission and settle/inspect in-flight work without replaying unknown operations.
2. Stop the owned collector through its normal stop mechanism and await actual exit. Require matching identity/generation, successful capture stop, final durable drain, a closed journal and successful cleanup.
3. Preserve a still-valid native client and the pre-install `original` snapshot. Construct one `NativeCleanupAttempt(binding=binding, original=original)` for this ownership scope. Use the actual positive integer identity/generation fields and string run ID described above.
4. Call `attempt.execute(client, quiescence=real_quiescence, drain_after_stop=host_callback)`. The callback is called as `host_callback(client, binding_copy)`: after capture/building producers stop and **before detach**, it must finish building-worker closure/flush and completed observation delivery. It returns the same binding and truthful `building_worker_closed=True`, `building_flushed=True`, `completed_delivery_pending=0`.
5. Accept native withdrawal only when the report has `fully_withdrawn=True`. The verifier checks original code/IAT, hooks, capture/fault/ring state, resident inventory and no player action during cleanup. Complete remaining owned store/stream/worker closure and report any failure.
6. On timeout or unknown publication, preserve the attempt and use `verify_native_cleanup(...)` for read-only verification with current evidence.

Keep the native client needed for restoration verification open through cleanup. Inspect `Stage5.close()` and `ReadyRuntime.suspend()` when wiring their worker, store and disarm effects into shutdown. Native images may remain inert until ordinary game exit.

For a later mission, `build_episode_candidate(compiler=...)` builds a unique v61 image/loader pair and returns `(str(dll), Path(loader))`. Verify full withdrawal of the previous image, preserve old resident identities, bind all transports to the approved candidate, and establish a fresh installation, capture and runtime scope.
