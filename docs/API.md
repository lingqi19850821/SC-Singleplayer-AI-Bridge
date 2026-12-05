# API integration

## Layers

| Layer | Entry | Responsibility |
| --- | --- | --- |
| Restricted game API | `scapi.stage5.Stage5` | Lawful observations, tickets, selected-unit actions and scoped static knowledge. |
| Public dispatch | `scapi.player_runtime.ReadyRuntime` | Validate requests/tickets and dispatch API operations; no model creation or tactical decisions. |
| Automatic information | `AutomaticInformation`, `DeliveryOutbox` | Sample allowed sources, persist notifications, track delivery and publish snapshots/patches. |
| Events | `scapi.events.EventLog`, `tools.stage4_event_journal.Journal` | Read and persist an explicitly bound native capture run. |
| Knowledge/history | `PanelKnowledge`, `TerrainReference`, `ExperienceStore`, `TipsRuntime` | Preserve lawful observations, provenance, learned facts, terrain history and gated Tips. |
| Lifecycle | `scapi.lifecycle.Lifecycle` | Persist save/load/restart requests, cooldowns and trusted-host receipts. |
| Native internals | `tools.stage5_client.Client` | Fixed mailbox and process transport; private fields must not be forwarded as player observations. |

The source-derived [reference](API_REFERENCE.md) lists constructors and public methods. `Stage5` inherits the action and observation methods of `Stage4` and `Actions`.

## Construction and dispatch

After an external trusted host has verified the exact game process and prepared the bridge/capture/lifecycle, construct:

```python
Stage5(pid, *, knowledge_path=None, bookmark_path=None, building_memory_path=None,
       shared_knowledge_path=None, knowledge_mode='official_standard')
```

The path arguments name caller-controlled writable profile databases, not player-supplied tool arguments. A PID alone is not a sufficient identity check; retain the exact process creation time, current epoch and run identity.

With `knowledge_mode='official_standard'` and an explicit `shared_knowledge_path`, `Stage5` attaches a shared library of previously verified static unit/weapon/skill/supply facts, including lawfully learned `detector: True`. It does not preload an encyclopedia, roster or current unit truth. `isolated_scope` keeps all learning in the supplied episode database and never attaches the shared library. A shared database must still be chosen explicitly; there is no private default path.

Detailed selected-panel learning waits for the legal two-second HUD panel dwell. That dwell is camera-independent: moving the camera alone does not restart it, while a changed selection or visible rule set requires a fresh interval. A homogeneous selected own group of 2–12 units may learn shared command-card labels after its two-second dwell. Group-card learning records visible labels only; it does not establish single-unit stats, hidden cargo/production facts, current enabled state or action permission.

`ReadyRuntime(api, events, log, *, profile_id, lifecycle, run_ref, capabilities=(), tutorial_depot_limit=None, tutorial_new_depot_intents=None, diagnostics='full', role_experience_paths=None, shared_experience_paths=None, shared_experience_profile='official_standard')` accepts already-bound objects. `handle(request)` takes `{op, args, id?, purpose?}` and returns a public result. `dispatch(op, args)` is the internal dispatch entry; the host must preserve the same initialization, ownership, lifecycle and authorization conditions. Only advertise lifecycle capabilities the host actually implements.

`role_experience_paths` and `shared_experience_paths` are role-keyed mappings using `operator`, `tactics` or `interaction`. Each role receives its own episode notebook and, when mapped, its own persistent global notebook. The underlying store is:

```python
ExperienceStore(store, *, profile_id, shared_store=None, shared_profile_id=None)
```

The episode scope is the primary store; `shared_store` enables the separate global scope. The two databases and profiles remain distinct. Global notes are not imported or preloaded at session start. Query them explicitly with `list(scope='global')` on that role's `ExperienceStore`, supplying the required `author_role` (for example `list(author_role=<role>, scope='global')`), or use an equivalent selected `read(...)`. Promote only through the configured shared store.

`execute_role_experience(store, *, role, args, runtime_run_ref, offline=False)` is the validated role boundary supporting `record`, `revise`, `refute`, `promote`, `delete` and `list`. The offline helper [tools/role_experience_cli.py](../tools/role_experience_cli.py) reads one JSON request from standard input and never attaches to a game. In `official_standard` mode it requires an explicit absolute `--shared-experience-dir`. Offline operations can list or maintain global notes, but they cannot write episode notes or promote without a connected episode; pass `scope='global'` explicitly for an offline `record`.

Before accepting player operations, call `startup_page(...)`, completely deliver and flush the returned startup content, then acknowledge the delivered Tip IDs with `delivered_startup(ids)`. Repeat for remaining pages until `startup_complete` is true. Acknowledgement belongs after actual delivery; without it, `handle()` remains blocked with `startup_tips_not_delivered`.

`scapi_action`, `scapi_reference`, `scapi_context_ready` and GUI/CU session tools from an embedding application are not top-level functions in this repository. An integrator supplies its own transport and reference adapter. `player_context.startup_context` retains the optional adapter naming convention and points to this repository's interface reference; the host must map it to supported endpoints before advertising it.

Automatic information uses `AutomaticInformation(runtime, outbox, publish)`. The host owns sampling, output delivery and receipts. `DeliveryOutbox.receive(id, ...)` and `processed(id)` are trusted delivery operations; a sent message or queued request does not prove a model consumed it. Apply patches within the same run/source, retain original observation times, and never treat historical observations as current action permission.

## Tickets, actions and information

- Preserve complete `SelectionTicket`, `ButtonTicket`, `TargetTicket`, `ProductionTicket` and `CargoTicket` values. JSON `process_creation` is an exact decimal string through `scapi.wire_identity`; do not round it through a JavaScript number.
- Initial selection must be in the operable viewport, excluding UI. Already-selected own units can receive allowed offscreen orders. Point/world targets, minimap integer pixels, anchors and footprints are distinct coordinate domains.
- Data returned by the public API is constrained by visibility, lawful observation, actual selection and configured attention. Internal native structures are not a player-facing query API.
- A command accepted/enqueued is not proof of movement, construction or production completion. An unknown command outcome must not be automatically retried. At most one request owns the mailbox.
- Observation budgets, pagination limits and legal intervals remain part of the exact method contracts. Learned facts and remembered terrain retain their provenance; absence/unknown is not zero or proof of safety.
- Existing human pauses must remain human-owned. Save/load/restart capabilities require a trusted external executor and fresh binding after a session change.

### Command-card and pending-action fields

An enabled `command_card` button can include `cost` with any positive `minerals`, `gas`, `supply` or `energy` values; a disabled button can include `disabled_text` for its displayed requirement. Absent fields mean none or unknown, not zero. A targeting or placing card reports `target_action: "target_at"`, and a rejected `not_applied` may include the newly displayed native `error_text`. Panel knowledge keeps loaded category 5 `production_options` separate from category 4 `research_options`. Persistent skills and the cross-mission union available with an `official_standard` shared store are published in the automatic `learned_capabilities` record; each unit entry has `status` `current_mission` or `prior_mission` with current-mission facts taking precedence, and `unavailable_in_current_mission` is sparse. Capability entries are learned evidence. Determine current button enablement and action permission from current observations.

Legally observed building dimensions and optional Addon geometry appear as `footprint` in unit capabilities and the static knowledge reference. The footprint includes pixel and tile dimensions and the corresponding 16-pixel terrain grid size when those dimensions are known. An explicitly configured `official_standard` shared store can reuse the static geometry across missions. Current placement comes from a fresh `build_sites`, `placement_preview` or `placement_grid`.

While native redraw suppression `0x68c9dc` is set, card and cargo requests may be held for up to 120 ms before returning `SC_OBSERVATION_PENDING` / `observation_pending` without charging action cadence. The API persists any completed automatic observation and resubmits that definite non-execution at most once; a second pending result is a rejection. A transient `busy` during the runtime's current-card probe for this selection rejects without executing a stale cached button identity. `queued=True` on a non-queueable button returns `SC_QUEUE_NOT_SUPPORTED` (`31`) / `queue_not_supported_on_button`. Pressing an unrelated button while a target mode is active returns `target_mode_not_cancelled`, with `pending_button_name` when known; native `SC_PENDING_TARGET` blocks unrelated card button commands until a verified Cancel.

## Automatic terrain, stationarity and contacts

`AutomaticInformation` publishes `screen_terrain` and `screen_terrain_creep` records from lawful view samples. The screen projection is compact: one character per 16x16px cell, with rows, origin, camera, ramp/no-build/blocking overlays and current versus last-observed creep separated. It is a screen view, not a complete map; missing cells remain unknown.

`TerrainReference.read(args)` accepts `format='cells'` (default) or `format='grid'` for source terrain. The grid form is rendered from stored history and is bounded to an aligned rectangle; it is not a live screen read. An unstored tile remains `?`, and remembered creep in that history is fog creep.

Eligible own-unit rows may carry a derived coarse `stationary_s` value in `15`, `30`, `60`, `120`, `180`, `300` or `600` seconds. It is computed only from fresh, unpaused own observations; observation gaps do not add time, and movement or disappearance removes the bucket. It is not a wall-clock claim, an order history, or proof that a unit is uncontrolled.

The own-unit overview can link an eligible carried mission item to its worker using `carried_by` and can follow the observed carrier or transport for its position. A worker carrying an eligible item without an own item row may expose `carrying_mission_item` with its name and knowledge token. The visible building projection can include `building_appearance.damage_effect_count` when legally visible.

Captured event type `offscreen_non_enemy_contact` reports `relation` as `allied`, `rescuable` or `neutral`. It is informational: it is not an enemy threat, does not identify an attacker and grants no action permission.

### Placement, map clues and captured events

`AutomaticInformation` uses `scapi.addon_placement.AddonPlacementSearch` for a pending addon placement. A scan performs at most four previews, prefers the parent-site origin, and does not place the addon. A transient `busy` site is re-probed on the next scan without entering `tried`; `outcome_unknown` stops the search immediately with no candidate switch or retry. Selection, target or camera changes surface `placement_changed_during_preview` with no command issued.

`Stage5.placement_grid(ticket)` is a trusted-host read for an active placement with a complete current `TargetTicket`. An observed result contains `grid` rows at 32-pixel origins, viewport and generation fields, `terrain_grid`, optional `creep_grid`, footprint geometry and `engine_click_offset`. `G` is visibly valid, `R` is blocked and `F` is explored fog where a direct attempt is allowed and hidden conditions remain unknown. Use `grid_origin` with the row and column to locate the building's top-left. Use the click offset to derive the engine click point. A changed selection, target or camera invalidates the observation.

Pass the whole observed result to `scapi.placement_grid_image.placement_raster(grid)` to obtain `{encoding: "png_base64", width, height, data}`. A host that already calls `AutomaticInformation.action_feedback(...)` can receive these rows and optional `raster` under `placement_grid` after an action enters real placement mode or an applied camera-changing action while placement is still pending. The text rows remain usable if rendering fails.

During a verified pending Land operation, `build_sites` can return `placement: "land"`, the current target generation and a `landing` summary for the selected flying building. The summary contains observed legal and explored-fog counts. When a visible legal start is available it also includes `first_legal_start` and `engine_click_point`. Sampling a site or grid does not issue a command.

The trusted host can call `scapi.minimap_display.read_minimap_display(target, geometry, capture=..., viewport=...)` with current HUD geometry and a synchronous capture callback. The callback verifies authorization, exact process identity and foreground ownership before and after sampling fresh 640×480 packed RGB pixels. The helper crops the visible minimap and returns a text grid, a PNG raster and color-region markers. Marker regions are visual evidence. Optional `viewport_appearance` uses the same frame, lawful current viewport and fog evidence. Persistent samples and name matches additionally require an appearance store and a successful fresh `confirm_current` callback. Treat a match as a possible visual resemblance.

`EventLog` exposes original local display text as `ui_error` and `vespene_geyser_depleted`. Ordinary story text and the separate nuclear event retain their own types. These journal records are independent of a button response's `error_text`.

An `own_under_attack` alert with `offscreen=True` provides a `minimap_pixel`. A location alert for a victim wholly outside the visible viewport also provides a derived `camera_target` and may include an opaque `victim_entity_token`. Repeated location alerts are at least two real seconds apart per victim. The alert grants no action permission and does not expose the attacker, weapon, HP or precise victim world position. Qualifying visible weapon impacts keep their existing on-screen feedback.

`TipsRuntime.reference_read(query=..., limit=..., cursor=...)` searches only Tips already offered to the profile. It case-insensitively matches the complete query as a substring, or every whitespace-separated token, across id, text, unit names and button names. `query` cannot be combined with `tip_id` or `cursor`, and `next_cursor` paginates deliveries. Objective evidence strips leading bullets and rejects empty, `S`, `MISSION OBJECTIVES` or `OBJECTIVES` residue.

## Trusted native host and shutdown

This repository does not include the removed desktop application's startup/role/CU supervisor. It provides its API-facing safety primitives:

- `tools.native_loader_runtime.prepare_loader_runtime`: the original private execution-copy and token checks. A successful preparation explicitly does not prove access to the game. Do not bypass it by treating direct raw-loader execution as an equivalent startup path.
- `tools.native_episode_artifacts`: unique next-episode images and exact-path loader validation. Building requires `compiler=...` or `SCAPI_TCC`; the original no-overwrite and reparse-path checks remain. v61 images are current. Prior v60/v59/v58/v57/v56/v55/v54/v53/v52/v51/v49 episode names remain recognized for cleanup.
- `tools.stage4_event_collector.StreamReader` and `main(client_factory=...)`: capture/journal transport. For v61 / ABI 27 supply the matching `tools.stage5_client.Client`; the module CLI defaults to a Stage4 client. A v50 diagnostic build requires its matching visible-phase client. The collector persists each batch before advancing the native cursor and holds a single writer lease for that capture binding. The writer advances the event header independently of the game action mailbox. A read-only reader leaves the cursor alone.
- `tools.session_native_cleanup.NativeCleanupAttempt` / `verify_native_cleanup`: current binding, original bytes, capture drain, native withdrawal and restoration evidence. The verifier supports v61 / ABI 27 and the recognized prior v60/v59/v58/v57/v56/v55/v54/v53/v52/v51/v49 candidates. See the exact signatures in the reference; do not substitute process exit for these checks.

The external host must verify the exact process creation time, supported executable/layout, single installation, current ABI, original code/IAT, capture generation, writable profile ownership and ready state before enabling actions. The loader refuses a second install into an already resident image. It does not unload an active bridge to retry an unknown operation.

`Stage5.close()` closes its connections and stores; it is not a complete native uninstall. The host must disarm actions, settle the in-flight request, stop/drain capture and verify hook/IAT restoration with fresh evidence. DLL memory can remain resident and inert until normal game exit. Stop cannot be inferred from an empty queue, a closed Python object or a loader exit code alone.

## Supported scope and limitations

Default transport is **v61 / ABI 27** with a 676-byte `ScapiState` and a 68-byte `ScapiOwnUnit`. The v50 visible-phase subclass/header is retained only as an explicit **v50 / ABI 28** diagnostic candidate and requires its matching build; it is not the default and does not establish general victory detection. Exact supported target remains the 1.05 x86 adapter and `D:/Starcraft/starcraft.exe`; changing that string alone does not port the binary layout.

This extraction was checked offline only. Live attach, game actions, complete stop, full missions and cross-mission continuation have not been verified from this standalone checkout. Excluding the application is intentional; no standalone ready-to-play application is claimed.
