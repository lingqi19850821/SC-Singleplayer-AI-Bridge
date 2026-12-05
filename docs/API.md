# API integration

## Layers

| Layer | Entry | Responsibility |
| --- | --- | --- |
| Restricted game API | `scapi.stage5.Stage5` | Lawful observations, tickets, selected-unit actions and scoped static knowledge. |
| Public dispatch | `scapi.player_runtime.ReadyRuntime` | Validate requests and tickets, then dispatch API operations. |
| Automatic information | `AutomaticInformation`, `DeliveryOutbox` | Sample allowed sources, persist notifications, track delivery and publish snapshots/patches. |
| Events | `scapi.events.EventLog`, `tools.stage4_event_journal.Journal` | Read and persist an explicitly bound native capture run. |
| Knowledge/history | `PanelKnowledge`, `TerrainReference`, `ExperienceStore`, `TipsRuntime` | Preserve lawful observations, provenance, learned facts, terrain history and gated Tips. |
| Lifecycle | `scapi.lifecycle.Lifecycle` | Persist save/load/restart requests, cooldowns and trusted-host receipts. |
| Native internals | `tools.stage5_client.Client` | Fixed mailbox and process transport for the trusted host. |

The source-derived [reference](API_REFERENCE.md) lists constructors and public methods. `Stage5` inherits the action and observation methods of `Stage4` and `Actions`.

## Construction and dispatch

After an external trusted host has verified the exact game process and prepared the bridge/capture/lifecycle, construct:

```python
Stage5(pid, *, knowledge_path=None, bookmark_path=None, building_memory_path=None,
       shared_knowledge_path=None, knowledge_mode='official_standard')
```

Set the path arguments to writable profile databases controlled by the host. Bind the PID together with the exact process creation time, current epoch and run identity.

With `knowledge_mode='official_standard'` and an explicit `shared_knowledge_path`, `Stage5` attaches a shared library of previously verified static unit, weapon, skill and supply facts, including lawfully learned `detector: True`. Use current observations for the live unit roster and state. Set `knowledge_mode='isolated_scope'` to keep learning in the supplied episode database.

Detailed selected-panel learning waits for the legal two-second HUD panel dwell. The interval continues through camera movement and restarts when the selection or visible rule set changes. A homogeneous selected own group of 2–12 units may learn shared command-card labels after its two-second dwell. This records only visible labels. Use a current, eligible single-unit observation for unit stats and visible cargo or production details. Check the current card and tickets before issuing actions.

`ReadyRuntime(api, events, log, *, profile_id, lifecycle, run_ref, capabilities=(), tutorial_depot_limit=None, tutorial_new_depot_intents=None, diagnostics='full', role_experience_paths=None, shared_experience_paths=None, shared_experience_profile='official_standard')` accepts already-bound objects. `handle(request)` takes `{op, args, id?, purpose?}` and returns a public result. For the internal `dispatch(op, args)` entry, the host applies the same initialization, ownership, lifecycle and authorization conditions. Only advertise lifecycle capabilities the host actually implements.

`role_experience_paths` and `shared_experience_paths` are role-keyed mappings using `operator`, `tactics` or `interaction`. Each role receives its own episode notebook and, when mapped, its own persistent global notebook. The underlying store is:

```python
ExperienceStore(store, *, profile_id, shared_store=None, shared_profile_id=None)
```

The primary store holds the episode scope. Configure a separate `shared_store` and profile to enable the global scope. To retrieve global notes, call that role's `ExperienceStore.list(author_role=<role>, scope='global')` or `read(...)` for a selected note. Promotion requires the configured shared store.

`execute_role_experience(store, *, role, args, runtime_run_ref, offline=False)` is the validated role boundary supporting `record`, `revise`, `refute`, `promote`, `delete` and `list`. The offline helper [tools/role_experience_cli.py](../tools/role_experience_cli.py) reads one JSON request from standard input for offline listing and maintenance of global notes. In `official_standard` mode, supply an explicit absolute `--shared-experience-dir`. Pass `scope='global'` for an offline `record`. Episode writes and promotion require a connected episode.

Before accepting player operations, call `startup_page(...)`, completely deliver and flush the returned startup content, then acknowledge the delivered Tip IDs with `delivered_startup(ids)`. Repeat for remaining pages until `startup_complete` is true. Until startup is complete, gated gameplay requests return `startup_tips_not_delivered`.

The embedding application supplies the transport, reference adapter and any GUI/CU session tools. `player_context.startup_context` names `scapi_reference` as the reference adapter and points to the interface reference. Map advertised adapter names such as `scapi_action`, `scapi_reference` and `scapi_context_ready` to supported host endpoints.

Automatic information uses `AutomaticInformation(runtime, outbox, publish)`. The host owns sampling, output delivery and receipts. The trusted host records receipt with `DeliveryOutbox.receive(id, ...)` and marks a delivery processed with `processed(id)` after consumption. Apply patches within the same run and source, preserve original observation times, and use current observations and tickets to authorize actions.

## Tickets, actions and information

- Preserve complete `SelectionTicket`, `ButtonTicket`, `TargetTicket`, `ProductionTicket` and `CargoTicket` values. Preserve JSON `process_creation` as an exact decimal string through `scapi.wire_identity`.
- Start a selection in the operable viewport outside UI elements. Already-selected own units can receive allowed offscreen orders. Point/world targets, minimap integer pixels, anchors and footprints are distinct coordinate domains.
- Use the public API for player observations. Its results reflect visibility, lawful observation, actual selection and configured attention. Keep internal native fields within the trusted host.
- An accepted or enqueued result records command admission. Observe the resulting game state to confirm movement, construction or production. Stop automatic retries when the outcome is unknown. At most one request owns the mailbox.
- Observation budgets, pagination limits and legal intervals remain part of the exact method contracts. Retain provenance for learned facts and remembered terrain. Treat absent or unknown values as unresolved.
- Existing human pauses must remain human-owned. Save/load/restart capabilities require a trusted external executor and fresh binding after a session change.

### Command-card and pending-action fields

An enabled `command_card` button can include `cost` with any positive `minerals`, `gas`, `supply` or `energy` values. A disabled button can include `disabled_text` for its displayed requirement. Omitted fields indicate absence or unknown values. A targeting or placing card reports `target_action: "target_at"`, and a rejected `not_applied` may include the newly displayed native `error_text`. Panel knowledge keeps loaded category 5 `production_options` separate from category 4 `research_options`. Persistent skills and the cross-mission union available with an `official_standard` shared store appear in the automatic `learned_capabilities` record. Each unit entry has `status` `current_mission` or `prior_mission`, with current-mission facts taking precedence. `unavailable_in_current_mission` is sparse. Use current observations to determine button enablement and action permission.

Legally observed building dimensions and optional Addon geometry appear as `footprint` in unit capabilities and the static knowledge reference. The footprint includes pixel and tile dimensions and the corresponding 16-pixel terrain grid size when those dimensions are known. An explicitly configured `official_standard` shared store can reuse the static geometry across missions. Current placement comes from a fresh `build_sites`, `placement_preview` or `placement_grid`.

While native redraw suppression `0x68c9dc` is set, card and cargo requests may be held for up to 120 ms before returning `SC_OBSERVATION_PENDING` / `observation_pending` without charging action cadence. The API persists any completed automatic observation and resubmits that definite non-execution at most once. A second pending result rejects the request. A transient `busy` during the runtime's current-card probe for this selection rejects the request. Use a current card observation to resolve the button for a subsequent request. `queued=True` on a non-queueable button returns `SC_QUEUE_NOT_SUPPORTED` (`31`) / `queue_not_supported_on_button`. Pressing an unrelated button while a target mode is active returns `target_mode_not_cancelled`, with `pending_button_name` when known. Native `SC_PENDING_TARGET` blocks unrelated card button commands until a verified Cancel.

## Automatic terrain, stationarity and contacts

`AutomaticInformation` publishes `screen_terrain` and `screen_terrain_creep` records from lawful view samples. The projection uses one character per 16×16-pixel cell in the sampled view. It includes rows, origin, camera, and ramp, no-build and blocking overlays, with separate current and last-observed creep. Missing cells remain unknown.

`TerrainReference.read(args)` accepts `format='cells'` (default) or `format='grid'` for source terrain. The grid form renders stored terrain history within an aligned rectangle. `?` marks an unstored tile, and remembered creep is reported as fog creep.

Eligible own-unit rows may carry a derived coarse `stationary_s` value in `15`, `30`, `60`, `120`, `180`, `300` or `600` seconds. The bucket represents observed stationary time from fresh, unpaused own-unit samples. Sampling gaps contribute zero time. Movement or disappearance clears the bucket.

The own-unit overview can link an eligible carried mission item to its worker using `carried_by` and can follow the observed carrier or transport for its position. A worker carrying an eligible item without an own item row may expose `carrying_mission_item` with its name and knowledge token. The visible building projection can include `building_appearance.damage_effect_count` when legally visible.

`offscreen_non_enemy_contact` reports `relation` as `allied`, `rescuable` or `neutral`. To act on a reported entity, obtain the current observation and applicable tickets.

### Placement, map clues and captured events

`AutomaticInformation` uses `scapi.addon_placement.AddonPlacementSearch` for a pending addon placement. Each scan previews up to four sites, starting with the parent-site origin when available. Place the addon through a separate action. On `busy`, the site stays eligible for the next scan and remains outside `tried`. On `outcome_unknown`, the search ends immediately. Changes to selection, target or camera cancel the preview and return `placement_changed_during_preview`.

`Stage5.placement_grid(ticket)` is a trusted-host read for an active placement with a complete current `TargetTicket`. An observed result contains `grid` rows at 32-pixel origins, viewport and generation fields, `terrain_grid`, optional `creep_grid`, footprint geometry and `engine_click_offset`. `G` is visibly valid, `R` is blocked and `F` is explored fog where a direct attempt is allowed and hidden conditions remain unknown. Use `grid_origin` with the row and column to locate the building's top-left. Use the click offset to derive the engine click point. A changed selection, target or camera invalidates the observation.

Pass the whole observed result to `scapi.placement_grid_image.placement_raster(grid)` to obtain `{encoding: "png_base64", width, height, data}`. A host that already calls `AutomaticInformation.action_feedback(...)` can receive these rows and optional `raster` under `placement_grid` after an action enters real placement mode or an applied camera-changing action while placement is still pending. The text rows remain usable if rendering fails.

During a verified pending Land operation, `build_sites` can return `placement: "land"`, the current target generation and a `landing` summary for the selected flying building. The summary contains observed legal and explored-fog counts. When a visible legal start is available it also includes `first_legal_start` and `engine_click_point`. Use a separate action to land at an observed site.

The trusted host can call `scapi.minimap_display.read_minimap_display(target, geometry, capture=..., viewport=...)` with current HUD geometry and a synchronous capture callback. The callback verifies authorization, exact process identity and foreground ownership before and after sampling fresh 640×480 packed RGB pixels. The helper crops the visible minimap and returns a text grid, a PNG raster and color-region markers. Marker regions are visual evidence. Optional `viewport_appearance` uses the same frame, lawful current viewport and fog evidence. Persistent samples and name matches additionally require an appearance store and a successful fresh `confirm_current` callback. Treat a match as a possible visual resemblance.

`EventLog` exposes original local display text as `ui_error` and `vespene_geyser_depleted`. Ordinary story text and the separate nuclear event retain their own types. These journal records are independent of a button response's `error_text`.

An `own_under_attack` alert with `offscreen=True` provides a `minimap_pixel`. A location alert for a victim wholly outside the visible viewport also provides a derived `camera_target` and may include an opaque `victim_entity_token`. Repeated location alerts are at least two real seconds apart per victim. Use the supplied location to orient the camera. Obtain a current observation and applicable tickets before acting on the entity. Qualifying visible weapon impacts keep their existing on-screen feedback.

`TipsRuntime.reference_read(...)` reads Tips already offered to the profile. For search, pass `query` as the sole selector. Search matches the complete query as a case-insensitive substring, or matches every whitespace-separated token across IDs, text, unit names and button names. Read a specific Tip with `tip_id`. Page through deliveries with `limit` and pass `next_cursor` as `cursor` for the next page. Objective evidence strips leading bullets and rejects empty, `S`, `MISSION OBJECTIVES` or `OBJECTIVES` residue.

## Trusted native host and shutdown

The embedding host manages startup, roles and GUI/CU sessions. Use these helpers for native startup, capture and shutdown.

- `tools.native_loader_runtime.prepare_loader_runtime` prepares a private execution copy and checks the token. Call it before starting the loader, then verify game access before enabling actions.
- `tools.native_episode_artifacts` prepares unique next-episode images and validates the exact loader path. Supply `compiler=...` or `SCAPI_TCC` and an unused output path. The builder validates reparse paths. v61 images are current. Prior v60/v59/v58/v57/v56/v55/v54/v53/v52/v51/v49 episode names remain recognized for cleanup.
- `tools.stage4_event_collector.StreamReader` and `main(client_factory=...)` provide capture and journal transport. For v61 / ABI 27 supply the matching `tools.stage5_client.Client`. The module CLI defaults to a Stage4 client. A v50 diagnostic build requires its matching visible-phase client. The collector persists each batch before advancing the native cursor and holds a single writer lease for that capture binding. The writer advances the event header independently of the game action mailbox. Use a read-only reader to inspect events while preserving the native cursor.
- `tools.session_native_cleanup.NativeCleanupAttempt` and `verify_native_cleanup` check the current binding, original bytes, capture drain, native withdrawal and restoration evidence. The verifier supports v61 / ABI 27 and the recognized prior v60/v59/v58/v57/v56/v55/v54/v53/v52/v51/v49 candidates. Use the signatures in the reference to verify native withdrawal and restoration.

The external host must verify the exact process creation time, supported executable/layout, single installation, current ABI, original code/IAT, capture generation, writable profile ownership and ready state before enabling actions. A resident bridge blocks a second installation. Preserve the active bridge when an outcome is unknown.

`Stage5.close()` closes its connections and stores. For native shutdown, disarm actions, settle the in-flight request, stop and drain capture, and obtain fresh evidence of hook and IAT restoration. DLL memory can remain resident and inert until normal game exit.

## Supported builds

Default transport is **v61 / ABI 27** with a 676-byte `ScapiState` and a 68-byte `ScapiOwnUnit`. Use the **v50 / ABI 28** visible-phase subclass and header with the matching diagnostic build. The supported target is the 1.05 x86 adapter for `D:/Starcraft/starcraft.exe`. Using a different executable layout requires a corresponding adapter.
