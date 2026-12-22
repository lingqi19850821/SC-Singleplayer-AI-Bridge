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
| `game_exe` | Original **StarCraft 1.05 x86** at any local drive-absolute path to **`StarCraft.exe`** (spaces and Chinese directories supported; full path length < 260). MODs are not guaranteed. |
| `profile_id` | A nonempty, stable identifier for this user's legitimate knowledge/profile stores. |
| profile database paths | Explicit writable paths for knowledge, optional shared knowledge, bookmarks, building memory, lifecycle, durable delivery and per-role episode/global experience. Preserve the intended profile; do not erase learning to make startup succeed. |
| `save_dir` | The existing save directory for the actual game installation, verified by the host. `Lifecycle` requires it even when no optional menu capability is advertised. |
| session identity | Fresh PID, exact process creation FILETIME and current native epoch. |
| action interval | Explicit integer milliseconds, at least **334**, less than `2**31`. Camera, selection and commands share the action budget. |
| attention intervals | Explicit positive integers for view, dynamic, detail and contact attention, each less than `2**31`. Preserve and deliver the actual configured values. |
| text encoding | Automatic sampling uses `cp1252`. Pass the encoding explicitly to `EventLog`. Review the integration before using a different localization. |

Before starting the game runtime, verify the selected target path and supported layout. Report any mismatch in these runtime prerequisites.

Use [`inspect_game_install(executable=None)`](../scapi/game_install.py) for settings and diagnostics. An explicit game path takes precedence over `SCAPI_GAME_EXE`. The fallback is `D:/Starcraft/starcraft.exe`. The result contains `executable` and the adjacent `save_dir`. Inspection does not change the runtime selection. After a move, reselect `StarCraft.exe` once. Propagate its exact path to the host, collector and cleanup workers and supply it as the loader's final argument.

The inspector reads the executable's headers and version resource. `version_matches` is advisory: it is `True` only when the inspected PE32/x86 executable and base address match known 1.05 features and either its file or product version matches a known 1.05 version. `False` means the version could not be confirmed automatically; it is not a modal or blocking condition and must not stop attachment. These fields can be reported while the host is idle.

`native_loader_path_matches` only compares the selection with the fallback path. A different drive or directory is supported (`NATIVE_LOADER_SUPPORTS_SELECTED_PATH=True`). A simple way to keep Python defaults consistent is to set `SCAPI_GAME_EXE` in the host's environment before starting any workers. Check the observed [process identity](../tools/stage3_client.py) again for [cleanup](../tools/session_native_cleanup.py).

## 3. Build and perform a non-attaching import check

For an authorized build, open PowerShell in the **final checkout root**. With a compatible `python.exe` and x86 `tcc.exe` on PATH, resolve them as below. Otherwise assign their absolute paths to `$Python` and `$Tcc`. Keep the compiler's accompanying headers and libraries in place.

```powershell
$Python = (Get-Command python.exe -CommandType Application | Select-Object -First 1).Source
& $Python -B -c "import sys, struct; assert sys.version_info[:2] == (3, 12) and struct.calcsize('P') == 8; from scapi import Stage5, SelectionTicket, ButtonTicket, TargetTicket, ProductionTicket, CargoTicket; from scapi.player_runtime import ReadyRuntime; from scapi.experience import ExperienceStore, execute_role_experience; print('API imports OK')"
if ($LASTEXITCODE -ne 0) { throw 'Check the Python environment and checkout' }
```

```powershell
$Tcc = (Get-Command tcc.exe -CommandType Application | Select-Object -First 1).Source
& $Python -B tools/build_native.py --tcc $Tcc
if ($LASTEXITCODE -ne 0) { throw 'Inspect the build error before proceeding' }
```

The default build creates:

- `build/stage5/scapi_stage5_v69_selected_path.dll`
- the byte-identical `build/stage5/scapi_stage5_v69_next_episode.dll`
- `build/stage5/stage5_loader_v69_selected_path.exe`
- `build/stage5/stage5_loader_v69_next_episode.exe`

For loads, restarts and mission changes, the default build also checks the paths of future episode files. If the usual names would reach 260 UTF-16 code units, the episode builder uses shorter names with the same unique identity. Use the paths returned by the builder. If you see an episode path warning, the fixed pair can still build, but a new episode would fail. Rebuild in a shorter final API directory before playing.

[The builder](../tools/build_native.py) checks PE32/x86 output, refuses existing targets or a competing lock and verifies the exact DLL path embedded in each loader. A successful import and build leave the game untouched. Preserve existing files and identify the lock owner before retrying. For a clean build, use a fresh checkout at its intended location. `--output-dir` can isolate a build but does not reconfigure the default client, approved loader paths or cleanup inventory. Moving the output files breaks the path pairing.

Use **v69 / ABI 27**. The two pairs share a 676-byte `ScapiState` and a 68-byte `ScapiOwnUnit`. Older v63 builds can share filenames and these same structure sizes despite differences in supported features. Build from the same source as the Python package, event decoder and cleanup verifier. This revision includes worker records for construction and repair, extra panel text roles, optional larva and area tables, and a visible-death capture site. An older decoder may reject new records. An older image can omit observations.

`--visible-phase-diagnostic` builds the optional **v50 / ABI 28** diagnostic transport. Keep it outside this gameplay and withdrawal procedure. The [cleanup helper](../tools/session_native_cleanup.py) recognizes v69 and earlier v49 and v51–v68 candidates for restoration checks.

The next step requires a trusted host. Constructing `Stage5(pid, ...)` connects to an installed bridge, opens stores and starts background work, including a game-exit cursor reset waiter. Keep it out of import and build checks.

## 4. Implement or locate the trusted host

There are two distinct roles:

- **Integration AI / trusted host:** owns process verification, installation, capture, persistence, sampling, delivery, readiness, menu execution and cleanup.
- **Game-playing AI:** receives only lawful public observations and current tickets; submits allowed intentions through the host's player-request boundary.

Do not expose `tools.*`, `_client`, `reader`, `peek()`, raw native snapshots, arbitrary `getattr` dispatch or arbitrary Python evaluation as game-playing tools.

Implement these responsibilities in the host or verify that the existing host provides them.

| Responsibility | Repository primitive | Host work still required |
| --- | --- | --- |
| Prepare native execution | [`prepare_loader_runtime`](../tools/native_loader_runtime.py) | Verify game identity/layout and installation state; preserve pre-install originals; launch and own the actual loader process. |
| Capture events | [`StreamReader`, collector `main`](../tools/stage4_event_collector.py), [`Journal`](../tools/stage4_event_journal.py) | Match the v69 client. Manage collector startup, handshake and exit, and persist before native ACK. |
| Public API | [`Stage5`](../scapi/stage5.py) | Choose stores, preserve identity and serialize access on its owning worker. |
| Request boundary | [`ReadyRuntime`](../scapi/player_runtime.py) | Supply bound API/events/lifecycle, log, profile and run; implement model/tool transport. |
| Automatic information | [`AutomaticInformation`, `DeliveryOutbox`](../scapi/automatic_information.py) | Schedule sampling and implement durable publisher, transport receipts and delivery effects. |
| Menu/session changes | [`Lifecycle`](../scapi/lifecycle.py) | Execute actual permitted menu input, observe outcomes and rebind changed sessions. |
| Stop | [`NativeCleanupAttempt`, `verify_native_cleanup`](../tools/session_native_cleanup.py) | Freeze new work, establish real quiescence, drain owned workers and verify restoration. |

The host implements adapters for any `scapi_action`, `scapi_reference`, `scapi_context_ready` or GUI/CU tools it advertises, and supplies `PlayerSession` if its application uses that abstraction. If you use the optional reference-tool naming convention in `player_context.startup_context`, provide the corresponding reference tool.

### 4.1 Prepare and install the native bridge

1. Verify the game path, PID, creation time, supported layout, existing resident images and absence of unresolved attempts. For the first installation use the `selected_path` pair. For another installation in the same process, follow [section 8](#8-stop-and-release-ownership) before selecting an unused pair.
2. Capture a restoration baseline **before installation**. Follow `validate_original_snapshot` in [session_native_cleanup.py](../tools/session_native_cleanup.py). Include identity, run, candidate, protocol 27, state size 676, every original code span in `V49_SPANS` (currently 74), the five separate `PING_ABI` spans, IAT and system-module evidence and resident inventory. These are restoration requirements.
3. Call `prepare_loader_runtime(source_loader)` with the approved loader path. It returns a `LoaderRuntime`, creates a private execution copy and probes the token of a suspended child. If its `receipt` has `status="ready"` and `game_access_verified=False`, continue with the game identity and bridge health checks below.
4. Call `mark_execution_started()` before attempting launch. Run `LoaderRuntime.execution_path` with three separate arguments, `PID`, `ABSOLUTE_BUILT_DLL` and `SELECTED_GAME_EXE`. Retain argv, child identity, stdout, stderr and exit result. Check process creation time around execution. The [loader](../native/stage3_loader.c) validates its compiled DLL path and the selected process path. For a fresh install, [`SCAPI_Start`](../native/stage3_bridge.c) checks the performance counter, image base `0x400000`, one expected six-byte call at `0x446c27`, one visible unowned `SWarClass` window and the expected `GetTickCount` IAT entry before replacing it.
5. Call `close(completed=True)` after confirming execution exit. If the exit remains unknown, use `close()` and retain the attempt and its receipt. `NativeLoaderRuntimeError.receipt` records preparation or cleanup failures.
6. Inspect the actual matching bridge with actions disabled. Confirm ABI, epoch, hooks and settings. A confirmed pre-hook rejection causes an attempted unload. Check its result. A load or install timeout may leave work in progress, and a protection-restore failure may leave an unhealthy resident hook. Keep admission closed on uncertainty. Inspect the original attempt and mailbox without forcing an unload, retrying automatically or reinstalling a resident image.

The game-exit cursor waiter uses `SPI_SETCURSORS` to reset the system pointer scheme once the exact game process exits. The waiter may outlive the API process. See [cursor recovery](../scapi/cursor_recovery.py).

### 4.2 Establish capture and session ownership

For v69 / ABI 27, explicitly give the collector the same client class used for actions. Its standalone entry defaults to Stage4. [`tools.stage5_client.Client`](../tools/stage5_client.py) defaults to the first `selected_path` DLL. For a fixed next-episode or uniquely built candidate, bind the exact approved DLL path in each worker. Here `verified_dll` is the path used at installation, and `SCAPI_GAME_EXE` is already set to the selected game.

```python
from pathlib import Path
from scapi import Stage5
from tools.stage5_client import Client

class Stage5Client(Client):
    dll_path = Path(verified_dll).resolve(strict=True)

class SessionAPI(Stage5):
    client_factory = Stage5Client
```

Use this `Stage5Client` for capture and cleanup, and `SessionAPI` for gameplay. A different loader does not switch the default client. For the separate diagnostic v50 / ABI 28 case, use `tools.stage5_visible_phase_client.Client`.

Before `capture-start`, configure attention on the verified client with actions off, an **idle mailbox and stopped capture**. The [attention setter](../tools/stage4_client.py) rejects an active capture. For a two-second HUD dwell use `client.configure_attention(view_ms=view_ms, dynamic_ms=dynamic_ms, detail_ms=2000, contact_ms=contact_ms)`. Read back the settings and retain them for startup.

Choose one capture owner.

- Embed `tools.stage4_event_collector.main(client_factory=Stage5Client, evidence_root=session_root)` in a host-owned collector entry point. It parses `sys.argv` and requires `--pid`, `--capacity`, `--batch-limit`, `--poll-ms`, `--journal`, `--status-file` and `--stop-file`. Use an API-local directory under `evidence/` or an absolute session directory directly under `<SCAPI_STATE_ROOT>/evidence/player-sessions/` with the absolute state root configured in the environment. Keep all three file paths under the chosen root. Choose unused status and stop paths.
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
from scapi.events import EventLog
from scapi.lifecycle import Lifecycle
from scapi.player_runtime import ReadyRuntime

api = SessionAPI(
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

Use `SessionAPI` from section 4.2, or `Stage5` for the default installation. All values in the example come from the host. Give `private_log` a private writable text stream with `write()` and `flush()`. Supply implemented menu capabilities or `()`. Use `None` for both role-path mappings when no notebooks are configured. Add Tutorial budgets only for that scenario.

An optional `shared_knowledge_path` in `official_standard` mode attaches previously verified static facts about units, weapons, skills, supply and detectors. Use `isolated_scope` to disable this sharing. Keep knowledge scope, experience databases and live session identity separate. See [HUD learning](#57-apply-command-card-and-placement-feedback) for the difference between learned labels and an actionable card.

`verified_session` must contain **exactly** `pid`, `process_creation`, `epoch`, each a positive Python integer. Call `bind_session` after verifying the live process, epoch and capture handshake. Use the same value for `lifecycle.profile`, runtime `profile_id` and the episode experience profile. Configure the shared experience profile separately. Before a later `runtime.attach(...)`, suspend the previous API/events, verify the bridge and rebind the lifecycle.

### 4.4 Deliver startup context and Tips, then enable actions

1. Keep actions disabled. Verify the attention settings written before capture and choose the action interval explicitly. Require a healthy hook with observed site calls on the expected UI thread and an idle mailbox before arming.
2. Use a current verified health snapshot. When providing the advertised reference adapter, build `context = startup_context(snapshot, runtime, lifecycle, configured_interval_ms=interval_ms)` from [player_context.py](../scapi/player_context.py). Deliver settings, capabilities and current identity, and retain `context["settings"]` for comparison after arming.
3. While `runtime.startup_complete` is false, call `runtime.startup_page(limit=..., text_budget_bytes=...)`. On `budget_required`, retry the read with `required_text_budget_bytes` as the text budget. Fully deliver and flush each successful page before `runtime.delivered_startup([item["id"] for item in page["items"]])`. Repeat until startup is complete.
4. Check user authorization, readiness for the verified candidate and session, and current game control conditions.
5. Call `client.arm(True, interval_ms=interval_ms)` on a verified client for this binding. Read fresh settings and call `validate_armed_settings(armed_snapshot, context["settings"])` or compare against the equivalent delivered settings. Require an observed `api.control_state()` result with `control["actions_allowed"] is True`. Hold actions on a menu, human pause, script lock, stale session or uncertain control. Disarm if verification fails.

## 5. Supply automatic information and a player action channel

### 5.1 Route information through the host

`ReadyRuntime.handle(request)` is the player-request boundary. It deliberately rejects every operation in `INFORMATION_OPS` with `information_is_automatic`, including `observe_view`, `resources`, `current_selection`, `command_card`, `events`, `tips_pending` and lifecycle status queries.

Use automatic sampling and, where required, `runtime.dispatch(...)` or typed `Stage5` reads inside the trusted host. Expose the player action schema through `ReadyRuntime.handle(request)`.

### 5.2 Implement the publisher and receipts

Create `DeliveryOutbox(db, profile_id)` on an owned SQLite connection and `information = AutomaticInformation(runtime, outbox, publish)`. Call `information.configure(verified_native_snapshot)`. Run the scheduler, foreground commands and database work on one owner. The scheduler uses the verified view interval. Optional `calm_interval_ms` and `combat_hold_seconds` adjust its pacing.

[The scheduler](../scapi/observation_schedule.py) checks change hints about every 100 ms and targets a 300 ms position interval during bursts. These are scheduling opportunities. Actual delivery still depends on attention, control, mailbox availability and receipts.

1. Prioritize control and journal work. Pass `outbox.has_pending_non_learning()` as `blocked` to `information.dynamic_wait(blocked=...)` to obtain a wait in seconds.
2. On wake, refresh the backlog and call `information.dynamic_step(blocked=..., allow_scan=...)`. Use `outbox.has_pending_world_barrier()` when deciding whether ordinary sampling is allowed. A changed worker job can trigger a census even while a receipt is outstanding.
3. If no dynamic job ran and ordinary sampling is allowed, advance `information.step()`. A hint alone never establishes a new observation or a receipt.

[Delivery](../scapi/observation_delivery.py) can coalesce unsent position-only changes against the last durably enqueued state. Do not coalesce journal events, learned facts, job or visibility transitions. Keep the accepted source state even if a model receives shorter input.

For each run and source, start with the complete snapshot. Apply `update:"patch"` in order. `result.set` maps RFC 6901 pointers to replacement values, and `result.remove` lists absent keys. A replacement array supersedes the entire old array. Discard an invalid base and recover a complete snapshot before applying dependent updates. Never reuse a prior run's base.

`publish` is a **host callback you must implement**, with this calling contract:

```text
publish(records, advances=None, handoff_receipts=None)
```

Durably enqueue the batch before returning. This callback assumes the outbox and runtime are bound to the same session. Keep the complete result in the private effects for each patch, and put only the delta in the public record. Leave `_reference_notices` for the outbox to process.

```python
def publish(records, advances=None, handoff_receipts=None):
    rows, results = [], []
    for record in records:
        row = dict(record)
        complete = row.pop("_delivery_result", row["result"])
        rows.append(row)
        results.append({"op": row["source"], "result": complete})
    message = {"type": "information", "run_ref": runtime.run_ref, "records": rows}
    return outbox.enqueue(
        message, effects={"public_results": results},
        advances=advances, handoff_receipts=handoff_receipts,
    )
```

Preserve record order, source identity, observation timestamps, patch metadata and handoff identities. `enqueue` handles reference-notice metadata and may normalize or suppress a batch. Transmit the persisted pending message from `outbox.pending()`. Keep `effects` and internal receipt metadata private. Retain the source run when recovering historical knowledge notices.

For each pending item `(identifier, message, effects, received)`:

1. If `received` is false, transmit the persisted public message with its delivery identifier. If already received, recover its recorded effects without sending the message again.
2. On a trusted receipt, unpack `effects, already_processed = outbox.receive(identifier, omitted_records=...)`. Skip completed effects. A repeated receipt must use exactly the original omission mask.
3. Apply the returned, actually delivered `public_results` using `runtime.after_public_delivery(result, op)` and the corresponding Tip effects. Preserve recovery/idempotence if a crash occurred between receipt and effects.
4. After applying the effects, call `outbox.processed(identifier)` to release the payload and retain receipt bookkeeping.

Use `omitted_records` only for omitted `current_selection` or `command_card` records with exact `index`, `source` and `feedback_revision` matches and aligned effects. Keep paging, read budgets and receipt processing in the host.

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

Run preparation reads only on a ready binding. If feedback fails after a successful action, preserve the result and recover the missing information without replay. `action_feedback` returns a revision and `non_atomic=True`. Treat selection, card, resources, units and placement as separately dated observations. A cached field or an older automatic update cannot replace newer ticket evidence. For post-action freshness, compare the matched native completion tick with a **later** observation tick using the wrapping millisecond clock. Dispatch time, delivery time and a same-tick sample cannot establish the effect.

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

For example, call `store.list(author_role="operator", scope="global")` on the configured Operator store, or use `read(..., scope="global")` with a limit and byte budget. Select startup notes explicitly. Promotion moves the latest episode revision into the configured global notebook. Notes remain player-authored, even after promotion.

[`execute_role_experience(store, *, role, args, runtime_run_ref, offline=False)`](../scapi/experience.py) accepts `record`, `revise`, `refute`, `promote`, `delete` and `list`. Call it through a host-owned adapter with the authenticated role and current run. Online writes reject a supplied `run_ref` that differs from the current one. `list` defaults to `scope:"all"`. The [offline CLI](../tools/role_experience_cli.py) reads one JSON object from standard input. Set `$SharedDir` to the intended absolute shared directory before use.

```powershell
'{"operation":"list","scope":"global","limit":16}' | & $Python -B tools/role_experience_cli.py --role operator --shared-experience-dir $SharedDir
```

The CLI's default `official_standard` mode uses `<shared directory>/<role>.sqlite3` and the `official_standard` profile. Its episode store is in memory. Use `global` or `all` for offline lists and specify `scope:"global"` for an offline `record`. Offline changes require the configured shared notebook. Episode writes and promotion require a connected episode. `isolated_scope` disables the global notebook.

### 5.6 Interpret automatic terrain, stationarity and contacts

`AutomaticInformation` publishes `screen_terrain` and `screen_terrain_creep` from lawful view samples. The screen projection uses one character per 16x16px cell with an origin, rows, camera and overlays. Keep current creep separate from last-observed fog creep and treat missing cells as unknown.

For `TerrainReference.read(args)`, set `source:"terrain"`. Use `format:"cells"` (default) or `format:"grid"` for stored terrain. A grid renders a bounded rectangle of history. Unstored tiles stay `?` and remembered creep remains fog creep. Use the cells format for `layer:"resources"`.

If `terrain.placement_power_observation` is present, use its cells only with the corresponding `selection_generation`, `target_generation` and `observed_tick_ms`. A unit refresh can replace or remove this placement information even when the full terrain grid is unchanged. Recheck placement against the live preview.

An observed `Stage5.own_units(unit_budget=..., text_budget_bytes=..., encoding="cp1252")` result contains a `units` list, including own units outside the viewport. The automatic `own_units` snapshot keys the roster by `entity_token` and adds `count` and `counts_by_name`. Apply roster removals without inferring a death. An off-screen entry supplies no click point. `positions_observed_tick_ms` dates roster positions separately from selected vitals.

`observe_view` and `own_units` entries carry `bounds_px`, either null or pixel distances `[left,top,right,bottom]`. At a confirmed center the width is `left + right + 1` and height is `top + bottom + 1`. Never center that rectangle on a visible fragment, carrier, resource marker or construction site. Placement footprints stay in building interfaces. Enemy `motion` uses displacement and elapsed milliseconds between compatible observations. Clear it when removed.

A retained snapshot with `temporal:"last_observed_not_current"` is history. Keep its original observation time and never act on a stale hit point or treat a gap as stationary time. A missing optional table leaves the fact unknown. Apply empty live results and patch removals even when a previous observation had values.

Consume the [campaign fields](API.md#campaign-observations) before shortening player input. Keep API guidance separate from startup Tips. Apply `runtime.after_public_delivery(result, op)` only for delivered public content. The receiver needs the reconstructed observation when interpreting a patch.

With a matching `SCAPI_HarvestV1` export, an own worker approaching, waiting at, extracting from or returning from a mineral or gas site carries `gathering:"mineral"` or `gathering:"gas"` and `position_basis:"gathering_site"`. The reported `position` is the observed resource center or null. Do not use it as a worker track, tile or click point. Several assigned workers can wait or redirect while a mineral patch has one active extractor.

With `SCAPI_DepotSightV1`, a worker's offscreen assignment and resource marker may be historical. Each receiving base has an independent `gatherers` reading. Keep its original observation time. The initial number of workers assigned by actual return destination sets a fixed delay of one second per full ten workers while the base remains centered. Below ten the split is immediate. For longer observations the first second can reveal only a combined lower bound. See [exact, approximate and unknown readings](API_REFERENCE.md#depot-sight). A queued command alone changes no count. A Host digest can combine the latest observation of each building by ID without restarting these timers. Only legacy bridges with the worker table alone publish `unassigned_gatherers`. A bridge without worker support retains its previous coordinate behavior.

A receiving base may also report `harvest_zones` in `own_units`. Its optional `mineral` and `gas` fields are lists of polygons. Each polygon is an ordered list of world-pixel `[x,y]` vertices, closed by joining the last vertex to the first. Mineral areas connect the base to a group of touching mineral footprints. Gas strips connect it to individual gas buildings. These estimates use the latest observed resource geometry, confirmed return destinations and worker size. Missing areas are unknown. They are informational only. You decide where to build, including inside an area. For direct reads, obtain a successful `resource_sites` census before `own_units`. The automatic feed already does this. Apply removals and changes in the usual roster patch order. Keep the areas separate from placement validity.

During active SCV construction, `constructing:true` and `position_basis:"construction_site"` place the marker at the building. In the own roster the SCV's `construction_target` is the building's entity token, and the building's `builder` points back to the SCV. Neither gathering nor construction markers expose a worker's `tile_position`. Ordinary point and box selection still test the body. During an active repair, each SCV reports its own `repairing:true`. On a fresh update, clear a removed flag without inferring the reason, target health or completion. Gathering, construction and repair do not accrue `stationary_s`.

Eligible own-unit rows can carry a derived coarse `stationary_s` of `15`, `30`, `60`, `120`, `180`, `300` or `600` seconds. The API accumulates time from fresh, unpaused own observations, excludes gaps, and clears the bucket on movement or disappearance.

A captured `offscreen_non_enemy_contact` event reports `relation` as `allied`, `rescuable` or `neutral`.

### 5.7 Apply command-card and placement feedback

Enabled `command_card` buttons can carry positive `cost` fields (`minerals`, `gas`, `supply`, `energy`). Disabled rows can carry `disabled_text`. A targeting or placing card includes `target_action:"target_at"`. A rejection with reason `not_applied` can carry a newly displayed native `error_text`.

- **Single selection.** Keep the same legal HUD panel through `details_wait_ms`. Camera motion alone can leave that panel intact. A changed selection, session or relevant visible detail restarts the dwell. Repeated reads provide no shortcut. A foreign observation can exhaust visible stats and clear its `unlearned` marker without satisfying the own-card requirement for `fully_known`.
- **Temporary cards.** `temporary_card:true` can describe an incomplete building, disabled or unpowered panel, lifted building, burrowed unit or temporary Cancel-only card. Use the actual live controls while displayed. Do not replace ordinary learned options with them. Revisit the powered, completed or otherwise normal panel for a fresh dwell. A stable group of 2–12 own units of one type can teach shared command labels after at least two seconds. Mixed types, temporary members, targeting and build submenus do not qualify.
- **Eggs and buildings.** Learn Larva and ordinary Egg separately. Cancel is the normal Egg card. A live own Egg can show `panel.hatching_target` and `panel.work_progress.percent`. Read the current egg instead of carrying this target across morphs. Construction and upgrade artwork, including `finishing`, needs independent completion or cancellation evidence.
- **Persistent facts.** Production and construction (categories 1 and 5) stay distinct from upgrades and research (categories 2 and 4). With an `official_standard` shared store, `learned_capabilities` can carry `current_mission` or `prior_mission` status and sparse `unavailable_in_current_mission` markers. Current facts take precedence. A busy panel is temporary. A research option seen on a regular card in this mission stays in learned history even after its button disappears. Historical research options still missing at the first idle observation, including after loading a save, remain under `unverified_in_current_mission.research_options` until observed here. Use the current work name and a completion event to distinguish progress from completion. Always check the enabled button and current ticket before acting.

The v69 bridge recognizes both Zerg Drone mutation menus as construction menus. During a build submenu or placement, `build_sites` can report candidate locations after the normal selection observation interval. Mission permissions, current button availability, and terrain legality are separate checks. A missing or unsupported list gives no information about legal locations. Use the current `feedback.placement_grid` to check a pending placement.

Legally observed building dimensions and optional Addon geometry appear as `footprint` in unit capabilities and the static knowledge reference. The footprint includes pixel and tile dimensions and the corresponding 16-pixel terrain grid size when those dimensions are known. An explicitly configured `official_standard` shared store can reuse the static geometry across missions. Current placement comes from a fresh `build_sites`, `placement_preview` or `placement_grid`.

While the native redraw guard `0x68c9dc` is set, card/cargo requests may be held for up to 120 ms before returning `observation_pending` (native `SC_OBSERVATION_PENDING`). The request remains unexecuted and cadence is unchanged. The API persists any completed automatic observation and resubmits at most once. A second pending reply is a rejection. If the current-card probe for `activate_button` returns a transient `busy`, re-observe the current card before choosing another action. `queued=True` on a non-queueable button returns `queue_not_supported_on_button` (native `SC_QUEUE_NOT_SUPPORTED`, `31`). Pressing an unrelated button while a target mode is active returns `target_mode_not_cancelled`, with `pending_button_name` when known. Native `SC_PENDING_TARGET` blocks unrelated card button commands until a verified `cancel_pending`.

Pending addon placement uses the full placement grid, with both footprints checked and no preferred origin. Hosts can separately call `AddonPlacementSearch`. That optional helper uses at most four previews per scan, parent-site first, transient `busy` re-probed on the next scan without consuming `tried`, and an immediate stop on `outcome_unknown` without switching candidates or retrying. If selection, target or camera identity changes, expect `placement_changed_during_preview` and no command.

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

The host can call `read_minimap_display(target, geometry, capture=..., viewport=..., confirm_player_colors=...)` from [minimap_display.py](../scapi/minimap_display.py). Supply current geometry and an authorized synchronous 640×480 packed RGB capture, verifying the exact game process and foreground ownership before and after sampling. Use the optional color confirmation callback to detect a changed palette during capture. Treat the resulting grid, PNG and markers as visual evidence. Optional `viewport_appearance` uses the same frame, current viewport and fog evidence. Persistent samples and name matches also need an appearance store and a successful `confirm_current` callback. A match suggests visual resemblance.

The own-unit overview can link an eligible carried mission item to its worker using `carried_by` and can follow the observed carrier or transport for its position. A worker carrying an eligible item without an own item row may expose `carrying_mission_item` with its name and knowledge token. The visible building projection can include `building_appearance.damage_effect_count` when legally visible.

Keep each `visible_death` in journal sequence, including distinct victims at the same tick. `ReadyRuntime` binds the API's knowledge to `EventLog` on attachment. This lets the decoder add opaque tokens and a known name to qualified own or enemy deaths. The visible point can differ from the victim's center, and larvae omit it. A missing unit, a hit or a transport's loss supplies no additional deaths. Older v63 bridges can lack type 23 events, and older cleanup inventories do not cover the extra capture site. Counts or routing by downstream role belong to the host.

Keep `ground_remains` in the current Operator view only. Its `kind` and map-pixel `x,y` describe visible graphics. Clear on loss of sight and omit on recovery. Leave pathing, targets, deaths and historical building records independent. For building positions use the own roster's `building:true` rows, lawfully seen allied and neutral structures and the enemy history's last sighting and available `player_slot`. Preserve when a position was observed.

For current viewport effects, keep `visible_states` with the affected unit. Spell overlays on an off-screen selection are unknown. Track irradiation with the affected moving unit. Keep overlapping `visible_effects` entries separate and replace them on a fresh empty list. The clipped inclusive map-pixel rectangle `visible_bounds_px` of `dark_swarm`, `psionic_storm` or `recall` gives no exact area of effect or expiry. The same Recall graphic can appear at either end. Keep each visible instance, including overlaps, and avoid linking it to a caster or inferring how many units moved. Drop transient effects when a view becomes historical. A missing table or a gap between observations can hide a brief effect. Match the v69 bridge with its decoder because earlier decoders reject the added kind.

`projectile:"scarab"` is a visible moving projectile. A short flight can fall between samples. Launched Interceptors use the view's `interceptors` map rather than individual tracks. For example, `{"enemy":{"count":3,"cells":[2,9],"cell_counts":[0,2,0,0,0,0,0,0,1],"trend":"SW"}}` reports two fighters at top center and one at bottom right. The recent majority movement was southwest. Read the current viewport in rows `1 2 3`, `4 5 6`, `7 8 9`. Use `cell_counts` for distribution. On an older API, `count` and `cells` give no exact split. Keep normal patch semantics, including removals. An empty map `{}` clears all groups. Automatic `trend` describes the heading of a strict majority of matched moving fighters in the last two comparable observations, or `mixed` for no majority. Missing direction is unknown. A Carrier can be outside view. Preserve legal Carrier rows and keep the flight summary separate from unit counts and targeting. Do not infer a launch from a Carrier or a hit from disappearance.

`EventLog` exposes original local display text as `ui_error` and `vespene_geyser_depleted`. Ordinary story text and the separate nuclear event retain their own types. These journal records are independent of a button response's `error_text`.

An `own_under_attack` alert with `offscreen=True` provides a `minimap_pixel`. A location alert for a victim wholly outside the visible viewport also provides a derived `camera_target` and may include `victim_type_name` for a known type or `victim_type_token` for an unknown type. The alert omits the individual ID. Older records may lack both type fields. Repeated location alerts are at least two real seconds apart per victim. Use current observations and tickets for actions. A visible weapon impact includes `weapon.name` and can include a knowledge token. Use the captured label as supplied. v69 removes verified command hotkeys during native capture, so a new Psionic Storm hit reads `Psionic Storm`. Older journals can still contain the original hotkey.

When a knowledge revision changes, look up the type by token or name. Read `entry.own_upgrades` for the local player's completed levels. For example, `ground_attack_upgrade: 2` can coexist with a stored observation whose `details.ground_attack.upgrade` is 0. Only the former describes the current level. Use the current record's `details` for learned numbers. If missing, a stable two-second single selection can teach them. Never substitute a per-level estimate. Leave reference notifications on their normal delivery and acknowledgement path.

Bind `ReadyRuntime` to the intended knowledge store before the first observation. Preserve the profile on reconnect and the shared knowledge path across official missions. Deliver unit Tips on first learning only, after successful delivery of the matching name. In `isolated_scope`, skip in-game Tips and keep the separate startup handshake. Fetch role notes explicitly.

`TipsRuntime.reference_read(query=...)` searches local offers and unit Tips acknowledged through the same shared knowledge store. It matches a case-insensitive substring or all whitespace-separated tokens across IDs, text, unit names and button names. A search returns all matches. For exact lookup, pass `tip_id` alone. For a paged list, pass `limit` and the previous `next_cursor` as `cursor` without a query. Objective evidence strips leading bullets and rejects empty, `S`, `MISSION OBJECTIVES` or `OBJECTIVES` residue.

## 6. Instructions for the game-playing AI

Use the integration's advertised transport. Request schema:

```json
{"op":"operation_name","args":{},"id":"request-correlation-id","purpose":"short action intent"}
```

Use `id` to correlate requests and responses. [`ReadyRuntime.handle(request)`](../scapi/player_runtime.py) routes supported operations and reserves `INFORMATION_OPS` for the host. If the host supports multi-step actions, send each operation through its own checks. Stop dependent steps when the expected result, selection or ticket cannot be confirmed.

Consume automatically delivered observations first. Retain their run, timestamps, availability and provenance. Keep the newest complete current tickets from action feedback or information delivery. Never manufacture a ticket from remembered IDs or discard fields to make it fit.

| Intent | Request sequence / argument rule |
| --- | --- |
| Select one larva | Send `select_at` with only `{"larva_of":"entity:…"}` using a visible own Hatchery, Lair or Hive token. The click selects one random eligible larva of that mother in view. A positive `larva_count` can include off-screen children. |
| Select one brood | Select the mother, then `activate_button` with its enabled **Select Larva** button ticket. Inspect the actual resulting members and card. |
| Select larvae across the screen | Send `select_same_type` with only `{"larva":true}`. This uses a native double-click across mothers, up to twelve selectable own larvae. A surviving unparented larva can qualify. |
| Select a gathering worker | Use `select_at` with only `{"gathering":"mineral"}` or `{"gathering":"gas"}` to select one random own worker of that kind currently selectable in view. No match returns `no_matching_gatherer_in_view`. Older native builds return `gathering_selection_unavailable`. |
| Select an observed actor | Use `select_at` with world-pixel `x`, `y` and optional `add`, or supply only the current clickable own `entity_token`. Use `select_same_type` with `x`, `y` for an ordinary double-click or `select_box` with `x1`, `y1`, `x2`, `y2` for a rectangle. Check the actual members. |
| Revisit a selection or group | `focus_selected` takes a selection `ticket`. `assign_group` takes `ticket` and `slot`. `select_group` takes `slot`. Slots range from 0 to 9. |
| Move or interact | `move_selected`, `right_click`, `attack_move`, `patrol`: complete selection `ticket`, world-pixel `x`, `y`, optional boolean `queued`. |
| Use the minimap | `move_minimap`, `attack_move_minimap`, `patrol_minimap` with a selection `ticket`, **minimap** `pixel_x`, `pixel_y` and optional `queued`. |
| Train/build/research/use a skill | Choose an enabled row on the current automatically delivered command card. Pass its complete `button` and optional `queued` to `activate_button`. |
| Supply a target | On `target_required`, pass the full `target` to `target_at` with `x`, `y`. For a current unit-target mode, a clickable own `entity_token` can replace both coordinates. For placement follow the current preview's anchor and footprint contract. Keep `engine_click_point` distinct. |
| Manage construction | `halt_construction` and `cancel_construction` take a current selection `ticket`. `resume_construction` takes the worker's `ticket` and an operable `x`, `y` at the site. Verify the actual job change from new observations. |
| Cancel pending targeting | `cancel_pending` with empty args clears only the pending target mode. |
| Cancel one production item | `cancel_production` with the current `production` ticket and `slot`. Read fresh production feedback for the updated queue. |
| Unload a passenger | `unload_one` with the current enabled cargo row's complete `passenger` ticket. |
| Finish playing | `finish` with empty args requests finishing. The host must still perform verified shutdown. |

Each selection consumes its own action. Issuing production after selecting larvae takes a separate enabled button and action. Never combine `larva_of`, `gathering` or a single-token `select_at` with point coordinates or append mode. `larva_mother_not_in_view`, `no_selectable_larva_in_view` and `larva_selection_unavailable` distinguish an unconfirmed mother, no selectable match and a missing bridge extension.

For example, after the host delivers a valid current selection ticket for the intended actors, build a request like this.

```python
request = {
    "op": "move_selected",
    "args": {"ticket": current_selection_ticket, "x": world_x, "y": world_y},
    "id": unique_request_id,
    "purpose": "Move the selected actors to the observed destination",
}
```

Use the delivered ticket and coordinates and execute the request only for an authorized action.

A selection holds up to twelve units. Point and box selection use actual bodies, including workers passing through the box even when their reported resource is elsewhere. Check the returned members before ordering the group. Moving the camera preserves the selection ticket while the selection stays the same. For example, you can select your Barracks, move the camera elsewhere and train a unit using an enabled button on its current command card. The same rule applies to research, upgrades, skills and entering Addon placement mode. Point and box selection and ground placement clicks still require coordinates inside the current viewport. See [`Stage5.control_guide()`](../scapi/stage5.py). Use the coordinate domain required by each operation: world pixels, 32-pixel tiles, 8-pixel walk cells or minimap pixels. Treat absent or `unavailable` fields, unknown terrain and old sightings as unknown current state. Respect an existing human pause.

### Interpret outcomes before choosing another action

| Result / reason | Required interpretation |
| --- | --- |
| `selected` / `applied` | That operation was accepted at its stated layer; use returned/current feedback and verify the intended visible effect as needed. |
| `enqueued` | The game admitted the command. Check subsequent movement, production, resources or events before assuming success. |
| `not_applied` | Read any new `error_text` and address the failed condition before choosing a new action. |
| `expected_selection_unconfirmed` | A click was sent. Inspect the actual selection before proceeding. Do not chain an order to the intended token. |
| `observation_pending` | The API has already handled a bounded redraw wait. Wait for a fresh card or cargo observation. |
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

On `status:"host_action_required"`, take `operation_id` from the accepted `Lifecycle.request(...)` result. A rejection or unavailable status supplies no permit. The host owns the menu sequence.

1. Quiesce the bound runtime and call `host_begin(op_id, session=..., quiescent=...)` with verified values for exactly `actions_disabled`, `building_closed`, `events_stopped`, `no_request_in_flight`, `native_interval_elapsed`.
2. Before **each** actual menu input call `claim_menu_input(op_id)` and require `status="allowed"`.
3. Collect the [required evidence](../scapi/lifecycle.py) before reporting success. For a load or restart, verify the same PID and creation time, a changed epoch, rejected old tickets and a rebound collector. For a save, verify the dialog and actual new file. For objectives, retain the displayed text.
4. Call `host_finish(op_id, outcome=..., evidence=...)`. On uncertainty use `host_reconcile` with fresh independent evidence, without replaying input. For `rebind_required`, call `bind_session` with the verified expected new session.
5. Before resuming after a resolved operation, including save or objectives, restore and verify capture and API workers. Reuse a healthy installed image. If `runtime.suspend()` was used, create fresh API and EventLog objects and call `runtime.attach(api, events, run_ref)` after the capture handshake and applicable lifecycle binding. Complete startup delivery and readiness and verify settings before re-enabling actions. Preserve the 300-second save cooldown and registered save-slot rules.

Save, restart or enter the next mission only when the user's requested gameplay scope authorizes it.

## 8. Stop and release ownership

Prepare the shutdown sequence before enabling gameplay.

For the current v69 / ABI 27 binding:

1. Freeze new actions and scheduled reads. Resolve or inspect outstanding requests without replay. Disarm the verified binding, preserve any uncertainty and keep the player blocked. `finish` requests a stop. It cannot establish cleanup success.
2. Stop the owned collector through its normal stop mechanism and await actual exit. Require matching identity/generation, successful capture stop, final durable drain, a closed journal and successful cleanup.
3. Preserve a still-valid native client and the pre-install `original` snapshot. Construct one `NativeCleanupAttempt(binding=binding, original=original)` for this ownership scope. Use the actual positive integer identity/generation fields and string run ID described above.
4. Call `attempt.execute(client, quiescence=real_quiescence, drain_after_stop=host_callback)`. The callback is called as `host_callback(client, binding_copy)`: after capture/building producers stop and **before detach**, it must finish building-worker closure/flush and completed observation delivery. It returns the same binding and truthful `building_worker_closed=True`, `building_flushed=True`, `completed_delivery_pending=0`.
5. Accept native withdrawal only when the report has `fully_withdrawn=True`. The verifier checks original code/IAT, hooks, capture/fault/ring state, resident inventory and no player action during cleanup. Complete remaining owned store/stream/worker closure and report any failure.
6. On timeout or unknown publication, preserve the attempt and use `verify_native_cleanup(...)` for read-only verification with current evidence.

Keep a separate verified native client alive through the final check if the API worker will close during the drain. `runtime.suspend()` commits persistence, attempts to disarm and closes the event reader and API workers. The host still owns the collector. `runtime.close()` also closes the configured role notebooks. Check closure failures and close remaining host-owned stores and streams. Neither worker exit nor an inert DLL proves hook restoration. An image may stay resident until normal game exit.

**Later missions.** For a verified menu resume on the same healthy bridge, follow [section 7](#7-menu-operations-and-session-changes). For a new installation in a still-running process, first verify full withdrawal and preserve the prior resident inventory. Use the unused `next_episode` pair if available. Once both fixed images have been used, [`build_episode_candidate(compiler=...)`](../tools/native_episode_artifacts.py) creates a unique DLL path from the fixed template and compiles its matching loader. Supply the compiler explicitly or set `SCAPI_TCC`. The result is `(str(dll), Path(loader))`. Bind all clients to this pair, take a fresh baseline, verify installation and establish a new capture, runtime and delivery scope. Never carry old tickets or baseline snapshots across the boundary. Require separate authorization to continue playing.
