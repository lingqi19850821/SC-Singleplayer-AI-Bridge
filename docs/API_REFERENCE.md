# Python Interface Reference

This reference covers the **v69 / ABI 27** Python source in `scapi` and the non-test modules in `tools`. Start with [API.md](API.md) for the session lifecycle and [the integration guide](AI_INTEGRATION_GUIDE.md) for host wiring.

| Caller | Entry point and scope |
| --- | --- |
| Operator | Submit the gameplay operations the host permits for the current role and phase. Use the current selection and action tickets. |
| Trusted host | Bind [Stage5](#scapistage5), route requests through [ReadyRuntime](#scapiplayer_runtime), collect observations and manage delivery, permissions and shutdown. |
| Internal helpers | Readers, projections, storage methods and `tools.*` utilities support the host. A Python signature alone grants no player permission. Underscore-prefixed classes are implementation details. |

Signatures show the defining class and include `self` or `cls` where declared. Module functions precede class sections. Record fields are listed in constructor order, including defaults. Properties are marked explicitly. [Stage5](#scapistage5) inherits from [Stage4](#scapistage4) and [Actions](#scapiactions). When a subclass overrides a method, use the subclass signature.

## Quick Jump — Core Entrypoints

| Area | Module Section | Key Symbols |
| --- | --- | --- |
| Main game API & placement | [`scapi.stage5`](#scapistage5), [`scapi.stage4`](#scapistage4), [`scapi.actions`](#scapiactions) | `Stage5`, `Stage4`, `Actions`, `SelectionTicket`, `ButtonTicket`, `TargetTicket`, `ProductionTicket`, `CargoTicket` |
| Host request dispatch | [`scapi.player_runtime`](#scapiplayer_runtime), [`scapi.player_context`](#scapiplayer_context) | `ReadyRuntime`, `startup_context` |
| Automatic push stream | [`scapi.automatic_information`](#scapiautomatic_information), [`scapi.observation_delivery`](#scapiobservation_delivery), [`scapi.observation_schedule`](#scapiobservation_schedule) | `AutomaticInformation`, `DeliveryOutbox`, `ObservationDelivery`, `ObservationSchedule` |
| Worker and brood observations | [`scapi.harvesting`](#scapiharvesting), [`scapi.larva`](#scapilarva), [`scapi.panel_card`](#scapipanel_card) | `Assignment`, `attach_broods`, `visible_egg_hatch` |
| View and minimap projections | [`scapi.high_speed`](#scapihigh_speed), [`scapi.visible_effects`](#scapivisible_effects), [`scapi.unit_bounds`](#scapiunit_bounds), [`scapi.player_slots`](#scapiplayer_slots) | `interceptor_summary`, `read_visible_effects`, `UnitBounds`, `public_player_slot` |
| Selected game installation | [`scapi.game_install`](#scapigame_install), [`scapi.cursor_recovery`](#scapicursor_recovery) | `GameInstall`, `inspect_game_install`, `resolve_game_executable` |
| Events & journals | [`scapi.events`](#scapievents), [`tools.stage4_event_collector`](#toolsstage4_event_collector), [`tools.stage4_event_journal`](#toolsstage4_event_journal) | `EventLog`, `StreamReader`, `Journal` |
| HUD learning, memory & Tips | [`scapi.panel_knowledge`](#scapipanel_knowledge), [`scapi.terrain_reference`](#scapiterrain_reference), [`scapi.building_memory`](#scapibuilding_memory), [`scapi.tips`](#scapitips) | `PanelKnowledge`, `TerrainReference`, `BuildingMemory`, `TipsRuntime` |
| Agent experience notebooks | [`scapi.experience`](#scapiexperience), [`tools.role_experience_cli`](#toolsrole_experience_cli) | `ExperienceStore`, `execute_role_experience` |
| Visual grids & minimap helpers | [`scapi.placement_grid_image`](#scapiplacement_grid_image), [`scapi.minimap_display`](#scapiminimap_display), [`scapi.addon_placement`](#scapiaddon_placement) | `placement_raster`, `read_minimap_display`, `AddonPlacementSearch` |
| Lifecycle, build & cleanup | [`scapi.lifecycle`](#scapilifecycle), [`tools.build_native`](#toolsbuild_native), [`tools.native_episode_artifacts`](#toolsnative_episode_artifacts), [`tools.session_native_cleanup`](#toolssession_native_cleanup) | `Lifecycle`, `build_episode_candidate`, `NativeCleanupAttempt`, `verify_native_cleanup` |

## All Modules

- **`scapi`** [`__init__`](#scapiinit) · [`actions`](#scapiactions) · [`addon_placement`](#scapiaddon_placement) · [`automatic_information`](#scapiautomatic_information) · [`automatic_panel`](#scapiautomatic_panel) · [`build_sites`](#scapibuild_sites) · [`building_memory`](#scapibuilding_memory) · [`building_source`](#scapibuilding_source) · [`cursor_recovery`](#scapicursor_recovery) · [`events`](#scapievents) · [`experience`](#scapiexperience) · [`fog_appearance`](#scapifog_appearance) · [`game_install`](#scapigame_install) · [`harvesting`](#scapiharvesting) · [`high_speed`](#scapihigh_speed) · [`larva`](#scapilarva) · [`lifecycle`](#scapilifecycle) · [`minimap_display`](#scapiminimap_display) · [`nuclear_observation`](#scapinuclear_observation) · [`observation_budget`](#scapiobservation_budget) · [`observation_delivery`](#scapiobservation_delivery) · [`observation_schedule`](#scapiobservation_schedule) · [`panel_card`](#scapipanel_card) · [`panel_knowledge`](#scapipanel_knowledge) · [`panel_rules`](#scapipanel_rules) · [`placement_grid_image`](#scapiplacement_grid_image) · [`player_context`](#scapiplayer_context) · [`player_runtime`](#scapiplayer_runtime) · [`player_slots`](#scapiplayer_slots) · [`png`](#scapipng) · [`resource_sites`](#scapiresource_sites) · [`resources`](#scapiresources) · [`selection_values`](#scapiselection_values) · [`stage4`](#scapistage4) · [`stage5`](#scapistage5) · [`supply_knowledge`](#scapisupply_knowledge) · [`terrain`](#scapiterrain) · [`terrain_reference`](#scapiterrain_reference) · [`terrain_semantics`](#scapiterrain_semantics) · [`tips`](#scapitips) · [`ui_counters`](#scapiui_counters) · [`unit_bounds`](#scapiunit_bounds) · [`view_bookmarks`](#scapiview_bookmarks) · [`visible_effects`](#scapivisible_effects) · [`visible_phase`](#scapivisible_phase) · [`visible_status`](#scapivisible_status) · [`weapon_names`](#scapiweapon_names) · [`wire_identity`](#scapiwire_identity)
- **`tools`** [`__init__`](#toolsinit) · [`build_native`](#toolsbuild_native) · [`native_episode_artifacts`](#toolsnative_episode_artifacts) · [`native_loader_runtime`](#toolsnative_loader_runtime) · [`role_experience_cli`](#toolsrole_experience_cli) · [`session_native_cleanup`](#toolssession_native_cleanup) · [`stage2_readprobe`](#toolsstage2_readprobe) · [`stage3_client`](#toolsstage3_client) · [`stage4_client`](#toolsstage4_client) · [`stage4_event_collector`](#toolsstage4_event_collector) · [`stage4_event_journal`](#toolsstage4_event_journal) · [`stage5_client`](#toolsstage5_client) · [`stage5_visible_phase_client`](#toolsstage5_visible_phase_client)

---

## scapi.__init__

[Source](../scapi/__init__.py)

The package exports the following entry points and ticket types. Importing the package does not attach to the game.

```python
__all__ = ['Stage5', 'Actions', 'SelectionTicket', 'ButtonTicket', 'TargetTicket', 'ProductionTicket', 'CargoTicket']
```

## scapi.actions

[Source](../scapi/actions.py)

Base action interface. Use the overrides under [Stage5](#scapistage5) for the current selection and queue options.

```python
action_result(reply)
```

Explicit allowlist; never forward a developer response wholesale.

### SelectionTicket

Frozen dataclass fields

```python
pid: int
process_creation: int
epoch: int
generation: int
count: int
```

### Actions

```python
__init__(self, pid)
```

```python
close(self)
```

```python
session(self)
```

```python
camera(self, x, y)
```

```python
select_at(self, x, y, *, add=False)
```

Shift-add/toggle when add=True; otherwise ordinary point selection.

```python
select_box(self, x1, y1, x2, y2)
```

```python
select_same_type(self, x, y)
```

Native screen same-type semantics, at most twelve actual units.

```python
current_selection(self)
```

```python
move_selected(self, ticket, x, y)
```

## scapi.addon_placement

[Source](../scapi/addon_placement.py)

### AddonPlacementSearch

```python
__init__(self)
```

```python
scan(self, terrain, target, center, preview_at, is_current)
```

## scapi.automatic_information

[Source](../scapi/automatic_information.py)

Trusted host worker. The outbox distinguishes durable enqueue, receipt and processing. Keep those steps separate when retrying a handoff.

```python
public_page(value)
```

```python
text_read(method, **args)
```

Complete a host-internal text read; never truncate or publish budgets.

### DeliveryOutbox

```python
__init__(self, db, profile)
```

```python
cursor(self, source)
```

```python
advance(self, values)
```

Empty source pages carry no undelivered public data.

```python
enqueue(self, message, effects=None, advances=None, handoff_receipts=None)
```

```python
pending(self)
```

```python
has_pending(self)
```

```python
has_pending_non_learning(self, *, for_world_scan=False)
```

By default reports pending non-learning batches. The world-scan variant allows sampling past position-only and journal batches without changing their delivery or receipt state.

```python
has_pending_world_barrier(self)
```

```python
high_water(self)
```

```python
public_high_water(self)
```

Only model deliveries can participate in a model receipt barrier.

```python
pending_tips(self, phase=None)
```

```python
receive(self, identifier, omitted_records=None)
```

```python
processed(self, identifier)
```

### AutomaticInformation

```python
__init__(self, runtime, outbox, publish)
```

```python
configure(self, snapshot, *, calm_interval_ms=None, combat_hold_seconds=10.0, screen_terrain_same_origin_interval_s=None, screen_terrain_diff_cells_threshold=None)
```

Reconfiguring observation intervals updates both sampling and position delivery on the next poll. It preserves the delivery queue and pending positions. An invalid setting leaves the prior policy in place.

```python
mark_action_completed(self)
```

Force fresh continuous state on the next scan after an action/wait.

```python
dynamic_wait(self, *, blocked)
```

Return the host worker’s suggested wait in seconds, accounting for pending observations and delivery.

```python
dynamic_step(self, *, blocked, allow_scan=False)
```

Perform at most one logical read on the existing worker. `allow_scan` permits a due scan to share this schedule.

If publishing new view, roster or selection records raises an exception, the error propagates to the host. When that worker continues, the next observation of each affected source supplies a complete replacement. Recover durable receipts separately and never replay a game action to restore an observation.

```python
action_observation(self, request_id, remaining, *, tail)
```

Use the same mailbox without probing a command card or changing a ticket. The remaining budget is in seconds. The completed action must match the request and epoch. Only a sample strictly later than its finish tick qualifies as `after_action`.

```python
remember_authoring(self, result)
```

```python
remember_experience(self, result, role=None)
```

Both authoring hooks accept calls from older hosts and do nothing. Retrieve role notes explicitly. Automatic information does not search notes by unit name or repeat an entry after a write.

```python
remember_target(self, result)
```

```python
preview_command(self, request)
```

```python
flush_learning(self)
```

Before a command: persist completion, without a second full scan.

```python
flush_reference_notices(self, publish=None)
```

Recover committed knowledge even when its source is not observed again.

```python
tick(self, *, force=False)
```

Complete a scan for startup/offline callers; live workers use step.

```python
flush_partial(self, *, before_action=False)
```

Publish earlier slices before a foreground action changes tickets.

Keep the same list/dict objects: the suspended generator owns them too.
Source cursors only advance with this durable information handoff.

`@property`

```python
scan_pending(self)
```

```python
step(self)
```

Advance one logical read on the owning worker, never a second thread.

```python
pump_events_only(self, *, refresh_grades=False)
```

Drain journal records using the ordinary durable cursor. Held sessions leave `refresh_grades=False` for text-only delivery. Active polling may set it to refresh confirmed own levels on upgrade completion before the next view. This does not submit a gameplay action.

`@staticmethod`

```python
is_attack_location_alert(event)
```

`@staticmethod`

```python
event_page(page)
```

Reproject older v59 journal packets while preserving original weapon feedback. This compatibility path can suppress a redundant location alert for an on-screen attack.

```python
publish_location_alert_page(self, page, *, drain_backlog=False)
```

Publish an alert-bearing journal page once, before slower world reads.

```python
poll_attack_locations(self, can_publish)
```

Check only the journal header unless its sequence changed.

```python
action_feedback(self, request, result, *, enrich_selection=False)
```

Fresh next-action tickets, plus explicitly dated background state.

The placement cursor supplies one current viewport grid. Each read
has its own observation time.

## scapi.automatic_panel

[Source](../scapi/automatic_panel.py)

The host decodes the original completed observation even if the current selection has changed. The campaign bridge adds private text roles for the hatching target and disabled status. Use a matching Python decoder. An older decoder can reject these packets even though the mailbox remains ABI 27.

```python
decode_completed(raw, *, encoding)
```

Decode the immutable native completion without rereading a current unit or its tables. A selected own Egg may include `hatching_target` and `work_progress`. Both describe this observation only.

```python
drain_completed(api, *, encoding)
```

Commit before ack. Retain a public result until the host takes delivery.

## scapi.build_sites

[Source](../scapi/build_sites.py)

```python
decode_sites(raw, *, encoding, text_budget_bytes, token)
```

```python
build_sites(api, *, text_budget_bytes, encoding, notice_run_ref=None)
```

## scapi.building_memory

[Source](../scapi/building_memory.py)

### BuildingMemory

```python
__init__(self, source, path, session_key, *, poll_interval=0.05)
```

```python
status(self)
```

```python
query(self, *, limit, text_budget_bytes, cursor=None, name_for_kind=None)
```

Bound the complete UTF-8 JSON response; never truncate a row or name.

Names are resolved by the caller thread through its existing legitimate
knowledge source. Pagination is stable insertion order, with latest facts
at query time; appends and reobservations do not invalidate a cursor.

```python
query_changes(self, *, after_sequence, limit, text_budget_bytes, name_for_kind=None)
```

Host-only incremental current facts; no event log or native reads.

A checkpoint means included current rows, not deletion or survival.
Updates can repeat a token across pages; consumers upsert by token.
Failed reads/budgets leave the checkpoint unchanged. Original public
offset cursors and full historical query remain independent.

```python
query_kind(self, *, kind, after_sequence=0, limit, text_budget_bytes, name_for_kind=None)
```

Host-only selective name enrichment, ordered by first observation.

Here checkpoint is the stable first_sequence, not the change sequence.
A newly learned kind name can enrich its old hidden records without
scanning unrelated kinds or retaining historical pages in the host.

```python
flush(self, timeout=2.0)
```

Wait for a fresh source poll and durable ack; return explicit status.

```python
close(self, timeout=2.0)
```

Bounded drain, then stop; failures remain visible in the return value.

Source ownership and close/release belong to the adapter, never this store.
A source must provide bounded read_batch/ack calls for bounded shutdown.

## scapi.building_source

[Source](../scapi/building_source.py)

### BuildingSource

```python
__init__(self, client, *, epoch=None, capacity=3400, refresh_ms=1000, batch_limit=256)
```

```python
read_batch(self)
```

```python
ack(self, next_sequence)
```

```python
stop(self)
```

Stop only this observation producer, leaving the simulation running.

```python
close(self)
```

## scapi.cursor_recovery

[Source](../scapi/cursor_recovery.py)

Trusted host helper for the verified game process. The watcher resets the cursor on game exit. Closing an API session alone does not trigger a reset.

```python
resolve_game_path(value=None)
```

Resolve the explicit game path first, then `SCAPI_GAME_EXE`, then the built-in default.

```python
identity(value, game=None)
```

Validate the process identity against the selected game path.

```python
watch_game_exit(expected, *, platform, ready, record, game=None)
```

No memory access, retries, process discovery, or reset on API shutdown.

```python
arm_game_exit_cursor_reset(expected, *, game=None)
```

Called after an API client has verified its exact game connection.

```python
main(argv=None)
```

Watcher command-line entry point for the trusted host.

### Windows

```python
__init__(self)
```

`@staticmethod`

```python
checked(value)
```

```python
open_process(self, pid)
```

```python
metadata(self, handle, pid)
```

```python
mutex(self, name)
```

```python
event(self, name)
```

```python
wait(self, handle, timeout)
```

```python
release(self, handle)
```

```python
close(self, handle)
```

```python
reset(self)
```

## scapi.events

[Source](../scapi/events.py)

Read recorded events through the bound journal. A historical event retains its observation time and does not establish a current sighting.

For `own_under_attack` with `feedback="visible_weapon_impact"`, `weapon.name` contains the captured caption. A bound knowledge scope adds `weapon.weapon_token`. The v69 bridge recognizes the hotkey header on matching spell labels before writing the event. Existing journal entries retain their recorded text. Off-screen alerts omit the weapon.

### EventLog

```python
__init__(self, path, run_id, *, encoding, weapon_knowledge=None)
```

```python
bind_weapon_knowledge(self, knowledge)
```

Use the player's existing knowledge scope for event/panel joins.

```python
close(self)
```

```python
head(self)
```

```python
read(self, *, limit, cursor=None)
```

A `visible_death` row carries `sequence`, `observed_tick_ms`, `received_monotonic_ns`, `relation` (`own` or `enemy`), `category` (`unit` or `building`) and `appearance_token`. Except for larvae it includes `position` and `position_basis="observed_visible_point"`. With the runtime knowledge binding it includes the same `entity_token` and `type_token` as the view, plus `name` when learned. An unbound journal reader receives no scoped identity or name.

## scapi.experience

[Source](../scapi/experience.py)

```python
execute_role_experience(store, *, role, args, runtime_run_ref, offline=False)
```

One validated, role-owned execution path for host and offline CLI.

Authored notes remain player_authored_not_api_verified in the store. This
boundary adds ergonomic defaults and run_ref handling only; rejection
details are fixed strings so SQL, paths and tracebacks never escape.

### ExperienceStore

```python
__init__(self, store, *, profile_id, shared_store=None, shared_profile_id=None)
```

```python
close(self)
```

```python
read_latest_owned_payload(self, entry_id, *, author_role)
```

Latest validated payload for entry_id's chain, only for its owner.

Returns None when the entry is missing, owned by a different role, or
the stored payload no longer passes byte/field integrity checks.

```python
record(self, *, kind, content, applicability, confidence, provenance, run_ref, tags, text_budget_bytes, author_role=None, scope='episode')
```

```python
revise(self, entry_id, *, kind, content, applicability, confidence, provenance, run_ref, tags, text_budget_bytes, author_role=None, scope=None)
```

```python
refute(self, entry_id, *, content, applicability, confidence, provenance, run_ref, tags, text_budget_bytes, author_role=None, scope=None)
```

Append the counterexample and a refuted status; retain old evidence.

```python
delete(self, entry_id, *, author_role=None, scope=None)
```

Physically remove one root chain, including all tags and revisions.

```python
promote(self, entry_id, *, run_ref, author_role=None, kind=None, content=None, applicability=None, confidence=None, provenance=None, tags=None, text_budget_bytes=65536)
```

Move the latest episode revision into the persistent global notebook.

A durable promotion record (source chain root -> global entry) commits
atomically with the global note. If the episode-chain deletion then
fails, a retry finds that record, finishes the deletion, and returns the
already-promoted note without creating a duplicate.

```python
read(self, *, limit, text_budget_bytes, entry_id=None, keyword=None, tags=None, cursor=None, history=False, author_role=None, scope='all')
```

```python
list(self, *, author_role, limit=32, cursor=None, text_budget_bytes=65536, scope='all')
```

Host-owned GUI page of this role's latest claims, in the same SQLite.

### _RoleExperienceResult

Internal implementation detail.

## scapi.fog_appearance

[Source](../scapi/fog_appearance.py)

```python
learn_visible_buildings(rgb, frame_width, frame_height, viewport)
```

Learn new named sightings from one confirmed frame, with no image encoding or matching.

```python
inspect_viewport(rgb, frame_width, frame_height, minimap, viewport)
```

Build current display evidence. Optional names require a fresh camera confirmation.

### FogAppearanceStore

```python
__init__(self, path, scope='default')
```

```python
samples(self)
```

```python
remember(self, samples)
```

```python
close(self)
```

## scapi.game_install

[Source](../scapi/game_install.py)

Trusted host inspection of a selected local installation. The helpers read file metadata without starting the game or looking for a process.

```python
resolve_game_executable(executable: str | os.PathLike[str] | None=None) -> str
```

Resolve the explicit executable first, then `SCAPI_GAME_EXE`, then the built-in default. The path must be a local, drive-absolute path to `StarCraft.exe`.

```python
game_path_key(value: str | os.PathLike[str]) -> str
```

Normalize a path for a case-insensitive identity comparison.

```python
inspect_game_install(executable: str | os.PathLike[str] | None=None) -> GameInstall
```

Return the executable path, adjacent `save` directory and two advisory flags. `version_matches` checks the PE and version metadata. `native_loader_path_matches` compares with the canonical default path. The v69 loader also supports a selected path.

### GameInstall

Frozen dataclass fields

```python
executable: Path
save_dir: Path
version_matches: bool
native_loader_path_matches: bool
```

## scapi.harvesting

[Source](../scapi/harvesting.py)

Internal projection of the optional `SCAPI_HarvestV1` table. The host matches the epoch, request serial, operation and entity identity before joining worker jobs to a view or roster.

```python
read_assignments(client, state, count, operation)
```

Read the matching worker table. A missing export returns `None`. A changed source or inconsistent row raises `HarvestChanged`.

```python
mark_gatherer(row, assignment)
```

Update one row in place. A gatherer uses its resource marker, a constructing SCV uses its work site, and a repairing SCV keeps its observed position and gains `repairing: true`.

```python
attach_own_assignments(assignments, by_identity, types, eligibility, *, observations=None)
```

Join jobs only within this owned roster. Link `builder` and `construction_target`. [Timed observations](../scapi/depot_observation.py) supply the last legal count for each receiving building. Only legacy rosters derive totals and unassigned counts directly from worker rows.

### HarvestChanged

Inherits from `ValueError`.

### Assignment

Named tuple fields

```python
kind: str
position: dict | None
depot: int
```

## scapi.high_speed

[Source](../scapi/high_speed.py)

Internal reduction of launched Interceptors already visible in the current camera. The public view omits individual fighter rows. Static reads return the grid alone. The automatic sampler uses one previous legal snapshot for the optional direction, discarding private matches on loss of continuity. Older bridges without stable identities still get counts.

```python
interceptor_summary(visible, viewport)
```

Group visible fighters by relation under `interceptors`. Each group has the total `count`, a sorted list of distinct occupied `cells` and `cell_counts`, a nine-element array of nonnegative counts including zeros. The sum equals `count`. Number the current camera’s 3 × 3 grid from left to right and top to bottom, from 1 to 9. An empty view returns `{}`. An out-of-view coordinate returns `None` and the caller rejects the inconsistent observation.

## scapi.larva

[Source](../scapi/larva.py)

The host joins the optional `SCAPI_LarvaV1` table to the same view. The Operator uses [Stage5](#scapistage5) selection operations through the host. These helpers expose no larva coordinates.

```python
read_broods(client, state)
```

Read counts by mother identity for this view. An absent export yields an empty mapping. A missing entry leaves the count unknown. A changed table raises `BroodChanged`.

```python
attach_broods(knowledge, units, broods)
```

Attach `larva_count`, including an observed zero, only to the matching own Hatchery, Lair or Hive. An unmatched or ineligible mother invalidates the join.

```python
select_larva(api, mother_token=None)
```

With a mother token, recheck that exact visible own base and select one eligible larva at random. Without a token, request native same-type selection across the operable view. Neither form issues a production order.

### BroodChanged

Inherits from `ValueError`.

## scapi.lifecycle

[Source](../scapi/lifecycle.py)

Trusted host control of readiness, input authority and recovery. These methods do not grant an agent control of a session.

### Lifecycle

```python
__init__(self, path, *, profile_id, save_dir, wall=time.time, monotonic=time.monotonic)
```

```python
close(self)
```

```python
remaining_seconds(self)
```

```python
status(self)
```

```python
bind_session(self, session)
```

Trusted host only, after current process/epoch and collector handshake.

```python
request(self, kind, *, slot=None)
```

```python
host_begin(self, op_id, *, session, quiescent)
```

Host evidence is private; public dispatch must not expose this method.

```python
claim_menu_input(self, op_id)
```

Host calls once BEFORE every individual CU input. No earned bursts.

```python
host_finish(self, op_id, *, outcome, evidence)
```

```python
host_reconcile(self, op_id, *, outcome, evidence)
```

Resolve an uncertain result from NEW observations; never reissue input.

```python
operation_status(self, op_id, *, text_budget_bytes=None)
```

```python
list_saves(self, *, limit, text_budget_bytes, cursor=0)
```

## scapi.minimap_display

[Source](../scapi/minimap_display.py)

```python
extract_minimap_display(rgb, width, height, geometry)
```

Decode only pixels inside this observation's logical minimap rectangle.

Pixel coordinates are absolute logical screen pixels. Bounds include left/top
and exclude right/bottom. Markers are candidate color regions, not entities.

```python
read_minimap_display(target, geometry, *, capture=None, viewport=None, confirm_player_colors=None)
```

Sample the exact game through the host's synchronous capture callback.

The host verifies authorization, process identity and the foreground game
before and after copying fresh pixels. On success the callback returns a
dictionary with status='captured', width=640, height=480 and packed RGB bytes.
It can also return a failure dictionary with a reason. Saved frames are
outside this contract.

When provided, `confirm_player_colors` checks the palette immediately after capture. A palette change invalidates the legend while leaving the captured pixels available.

```python
read_viewport_candidates(target, geometry, *, capture=None, viewport=None, confirm_player_colors=None)
```

This operator-only query uses the same capture contract with a verified world scale. Supply a `viewport` with `camera` and a `confirm_current` callback that checks the session, foreground ownership and camera before and after the read. The query uses a single frame, encodes no images and does not update the appearance store. A failed read returns `status="unavailable"` and a reason. A successful read with no clues returns `status="observed"` and an empty list.

Both this result and the optional manual `viewport_appearance` include `camera`, `candidates`, `candidate_count`, `candidates_truncated` and `appearance_store_status`. Every displayed marker with a nonempty half-open intersection has a candidate, even in unknown terrain. `pixel` is the marker's minimap pixel. `world_bounds` describes its mapped area and `visible_bounds` the intersection. For a `minimap_region`, the world and screen positions use the region center when in view or the intersection center otherwise. Distinct markers can have the same projected position. A single connected color patch can cover multiple objects. Separate `last_seen_building` positions can share a patch or occur without a marker. They describe earlier observations.

`terrain_observation` describes the reported point. Optional matching can use known explored fog elsewhere in the intersection when the center is unknown. `type_status="unknown"` leaves the clue unnamed. A unique allowed texture match adds `type_status="visual_match"`, `visual_match` and `matched_screen_position`. A resemblance provides no current unit token or action authority.

## scapi.nuclear_observation

[Source](../scapi/nuclear_observation.py)

```python
nuclear_event(kind, *, color, x, y)
```

Return only the allowed public fields of one captured nuclear event.

Marker color encodes a capture-local public serial and an own/not-own bit;
it contains no raw actor identity, player index, pointer or native slot.
A no-longer-current event identifies the previous marker by its token and relation.

## scapi.observation_budget

[Source](../scapi/observation_budget.py)

### ObservationDeadlineExceeded

Inherits from `RuntimeError`.

### ObservationReadBudget

```python
__init__(self, seconds=0.334, *, clock=None)
```

```python
check(self)
```

```python
reader(self, reader)
```

### _BudgetedReader

Internal implementation detail.

```python
__init__(self, reader, budget)
```

```python
read(self, address, size)
```

```python
metadata(self)
```

## scapi.observation_delivery

[Source](../scapi/observation_delivery.py)

The host may combine unsent position changes. Once a record enters the durable outbox, later movement cannot rewrite it.

```python
position_patch(record)
```

Recognize positional, motion and clock changes in `observe_view` and `own_units` patches. A change to identity, membership or another field closes the segment.

### ObservationDelivery

```python
__init__(self, publish, outbox, difference, witness, *, interval, clock=time.monotonic)
```

```python
blocked(self)
```

Check the outbox for pending non-learning deliveries, falling back to its general pending check when needed.

```python
before_action(self)
```

Discard a deferred selection position whose ticket the next action could invalidate.

```python
flush(self, *, boundary=False)
```

Offer pending positions when due. A boundary forces the pending segment to close.

```python
publish(self, records, advances=None, handoff_receipts=None, *, boundary=False)
```

Stage changes against the last durable snapshot. Advance the queued baseline only after a successful handoff. Completed-observation receipts travel separately from deferred movement.

## scapi.observation_schedule

[Source](../scapi/observation_schedule.py)

Scheduling for the single mailbox owner. Periods, deadlines and elapsed costs use seconds on a monotonic clock. Only `later_tick` compares the native millisecond counter.

```python
later_tick(observed, finished)
```

Compare unsigned 32-bit native millisecond ticks across wraparound. Equality and a difference of half the clock range are not later.

### ObservationSchedule

```python
__init__(self, period, calm, hold)
```

```python
wake(self, now, *, action=False)
```

```python
action(self, now)
```

```python
view_interval(self, now)
```

```python
position_interval(self, now)
```

```python
inspect(self, state, now)
```

Check for a map, camera or control change and update sampling eligibility. A free-running tick alone does not trigger a read.

```python
plan(self, now, *, force=False)
```

Return the due flags for static geometry, resources and the own roster, in that order.

```python
choose(self, now, *, selected, blocked, scan_due)
```

Choose a current-selection read, a viewport read or no extra read. A due ordinary scan still gets a turn.

```python
measured(self, elapsed)
```

```python
fits(self, remaining)
```

Require measured comparable work, a timing margin and time for a control poll before using the remaining budget.

```python
wait(self, now, *, blocked, selected)
```

Return the nonnegative delay to the next eligible hint, view or selection deadline.

## scapi.panel_card

[Source](../scapi/panel_card.py)

Internal readers for the real selected HUD and command card. The host retains the current button tickets. Stored labels alone cannot authorize an action.

```python
visible_ammunition(reader, state, *, _budget=None)
```

Read the count actually drawn in the current single-unit stat panel.

Reads only the visible HUD text; if the ammunition icon or label is absent, the value remains unknown rather than defaulting to zero or a remembered count.

```python
selected_own_types(reader, state)
```

Private identity checks for the actual selected own group, even offscreen.

Reads no global unit list and grants no new learned values or skill names.

```python
group_card_temporary(member_stamp)
```

A temporary group card remains actionable. Its labels cannot teach the regular command set.

```python
visible_egg_hatch(reader, state, text, *, _budget=None)
```

Read the target label and visible progress percentage for a single selected own Egg. The icon and progress bar must match the current selection. Missing or stale display evidence supplies no target or progress. Neither value becomes type knowledge.

```python
visible_work_progress(reader, state)
```

Read the displayed progress percentage from the visible stat panel (never a hidden engine timer).
No remaining time, estimated duration or offscreen progress is inferred.

```python
read_button_cost(reader, delta, category, argument, owner=None)
```

Read the 1.05 displayed button cost, or None when it has none.

Category 1 (train) and 5 (build) use the loaded unit cost tables; category 2
adds the current completed upgrade level to the upgrade cost; category 4 is
tech data; category 3 is the loaded energy table. Zero fields are omitted,
matching the renderer at 4A22BC. Disabled buttons clear all cost fields in
the native tooltip builder, so callers must only use this while enabled.

```python
read_button_disabled_text(text, reader, delta, record, category, argument, owner=None)
```

Resolve the disabled requirement string exactly as 4A1E3C does.

The requirement is a plain stat_txt string at table+offset (no two-byte
command-button header). Category 2 adds the completed upgrade level to the
requirement id before resolving it. Text-budget exhaustion propagates.

```python
read_own_card(reader, state, text)
```

### TextBudgetRequired

Inherits from `Exception`.

### PanelText

```python
__init__(self, reader, budget, encoding)
```

```python
string(self, address)
```

## scapi.panel_knowledge

[Source](../scapi/panel_knowledge.py)

The host stores learned values separately from the current selection. A foreign single selection can exhaust its visible attributes and clear `unlearned` while the catalog still reports `partial_learned`. Completing the type requires a normal owned card and the applicable attributes.

```python
panel_token(salt, category, value)
```

```python
normalize_building_footprint(width_px, height_px, *, addon=None)
```

Canonical public footprint from lawfully observed native geometry only.

### PanelKnowledge

```python
__init__(self, scope, path=':memory:', *, shared_path=None, knowledge_mode='official_standard')
```

```python
close(self)
```

```python
reference_facts(self, token, source, *, owner_token=None)
```

Read current scope's stored static facts for one token/source pair.

```python
remember_public_reference(self, token, source, facts, *, name=None, owner_token=None, observation=None, notice_run_ref=None, merge_static=False)
```

Project only already lawful public facts, never import old scopes.

```python
has_current_scope_building_footprint(self, kind)
```

```python
remember_building_footprint(self, kind, name, footprint, *, observation=None, notice_run_ref=None)
```

Merge only lawfully observed geometry into durable building knowledge.

```python
pending_reference_notices(self, *, scope=None, run_ref=None, limit=64)
```

Read a page of unhanded notices, retaining their original provenance.

```python
ack_reference_notices(self, identities)
```

Only the durable host outbox may release this source queue.

```python
reference_read(self, *, token=None, cursor=None, name=None, limit=32)
```

```python
token(self, category, value)
```

```python
sync_own_grades(self, owner, grades)
has_own_profiles(self, kind, owner)
observe_own_profiles(self, kind, owner, profiles)
```

Bind verified local-player grades and type rules to this game. A detailed knowledge lookup can return `entry.own_upgrades` with `owner_token`, the applicable `armor_upgrade`, `ground_attack_upgrade` and `air_attack_upgrade`, and optional `details` for exact learned values. Each source observation retains its own numeric level. Private rule profiles are never part of the result.

```python
observe_grade(self, owner, group_id, grade)
```

```python
grade(self, owner, group_id)
```

```python
remember_name(self, kind, name)
```

```python
name(self, kind)
```

```python
mark_stats_known(self, kind, marked_at_utc=None)
```

Record completed numeric stats for any observed relation.

```python
mark_owned_known(self, kind, marked_at_utc=None)
```

Record a completed owned-card observation and its legacy full marker.

```python
mark_fully_known(self, kind, marked_at_utc=None)
```

Legacy callers stay consistent with the split durable markers.

```python
mark_detector(self, kind, *, commit=True)
```

Record a legally visible selected-panel ``Detector`` status label.

```python
detector(self, kind)
```

True only when observed; unknown stays None, never false.

```python
detector_tokens(self)
```

Known positive types in the current scope's opaque token space.

```python
is_stats_known(self, kind)
```

Stats are complete for any relation; legacy full markers still count.

```python
is_owned_card_known(self, kind)
```

Check for a learned owned card. Legacy records require both full unit knowledge and a learned skill panel.

```python
has_historical_nonempty_build_options(self, kind)
```

```python
has_current_scope_build_options(self, kind)
```

```python
needs_learning(self, kind, *, owned, has_health=True, incomplete_building=False)
```

Single sparse truth for an unlearned public row; never preloads.

```python
kind_for_token(self, token)
```

Resolve one opaque type token by the private salted token space.

```python
client_learning_catalog(self)
```

Private host/GUI catalog; never part of a model-facing operation.

```python
client_learning_detail(self, token)
```

Private host/GUI detail; raw kind/profile/weapon bytes never leave.

```python
known_name(self, kind, current_label)
```

Compare a caller-verified current lawful label; never preload names.

```python
has_name_history(self, kind)
```

One indexed existence check, without loading other mission names.

`@staticmethod`

```python
canonical(profile)
```

```python
bind_profiles(self, kind, owner, profiles)
```

```python
profiles(self, kind, owner)
```

```python
observe_armor_extra(self, kind, owner, extra)
```

```python
armor_extra(self, kind, owner)
```

```python
learn(self, kind, channel, value, profile=None)
```

```python
matches(self, kind, channel, value, profile=None)
```

```python
value(self, kind, channel, grade=None, profile=None, *, allow_history=True)
```

```python
skills(self, kind, current=None, learn=False)
```

```python
learn_skill_names(self, kind, skills)
```

Learn visible group-card labels without an exact single-unit card signature.

A multi-selection exposes only the shared 3x3 card, never a single unit's
complete skill set. Recording those labels in ``learned_panel_skill_name_v1``
lets the current card show a lawfully observed label again, but deliberately
does not write ``learned_panel_skills_v3``: a group-only card must never
become an exact-signature match for an individual unit.

Like :meth:`skills`, this method leaves the commit to its caller. It returns
the ``(slot, name)`` pairs actually inserted, in input order, including a
pair newly inserted only into the attached shared store.

```python
known_skill_name(self, kinds, slot, name)
```

Reuse a legally learned current label; no group/offscreen learning.

```python
build_options(self, kind, current=None, learn=False)
```

Current mission permission wins; older learned lists remain historical.

`@classmethod`

```python
temporary_card(cls, kind, card, *, work_progress=None)
```

Recognize a card with visible work progress or a research or upgrade cancellation control, even when other buttons are still displayed. Unburrow, a lifted building’s Land command and cancel-only submenus are also temporary. Cancel Morph remains the ordinary Egg card regardless of the hatching target.

```python
observe_unit_capabilities(self, kind, *, name=None, card=None, build_options=None, work_progress=None)
```

Persist a regular current-mission capability card without transient flags. A temporary observation leaves learned capabilities intact. A previously observed research or upgrade option remains in this mission’s learned set after its button disappears. Historical research options absent from this mission’s regular cards appear under `unverified_in_current_mission.research_options` on current-mission rows. The live card determines what is actionable now.

```python
has_current_scope_unit_capabilities(self, kind)
```

```python
has_historical_nonempty_unit_capabilities(self, kind)
```

```python
unit_capabilities(self, kind)
```

```python
all_unit_capabilities(self)
```

```python
queue_observation(self, sequence, payload)
```

Inside the learning transaction, before releasing native storage.

```python
pending_observations(self)
```

One natural native completion per handoff; pending reports all work.

Unacknowledged rows survive worker restart and scope/epoch changes in
this same player profile. No learned history is bulk loaded or evicted.

```python
ack_observations(self, receipts)
```

```python
commit(self)
```

`@contextmanager`

```python
observation_scope(self, scope)
```

Bind old completed evidence to its original run in this same store.

Rule-compatible learned values remain reusable. Owner grades, names,
tokens and mission build permissions cannot contaminate a newer run.

`@contextmanager`

```python
transaction(self)
```

```python
learn_weapon(self, kind, channel, weapon, name, profile, evidence=None)
```

```python
has_weapon_candidates(self, kind, channel, profile)
```

```python
weapon_candidate(self, kind, channel, profile, mapping, label, prefix=b'', encoding=None)
```

One indexed lexical seek; history is retained without enumerating it.

```python
weapon(self, kind, channel, profile, reused=None)
```

```python
project(self, kind, owner, groups, profiles=None, reused_weapons=None)
```

Only last legally observed grades, never current enemy raw grades.

## scapi.panel_rules

[Source](../scapi/panel_rules.py)

### PanelRules

```python
__init__(self, reader, game_base)
```

```python
read(self, address, count)
```

```python
byte(self, address)
```

```python
word(self, address)
```

```python
shielded(self, kind)
```

```python
own_completed_grades(self)
own_roster_profiles(self, kind)
```

```python
profiles(self, kind, ground_weapon, air_weapon, armor_extra)
```

## scapi.placement_grid_image

[Source](../scapi/placement_grid_image.py)

```python
placement_raster(grid)
```

## scapi.player_context

[Source](../scapi/player_context.py)

```python
startup_context(snapshot, runtime, lifecycle, *, configured_interval_ms)
```

Use only the launcher's existing verified health snapshot.

```python
validate_armed_settings(snapshot, settings)
```

## scapi.player_runtime

[Source](../scapi/player_runtime.py)

Trusted host dispatch and lifecycle integration. A host must check role permissions and request scope before forwarding an operation. A method defined elsewhere in this reference does not automatically become a dispatch operation.

```python
ticket(value, kind)
```

```python
validate_session_reference(value, pid, creation, epoch)
```

Pure preflight: current identity only; native code checks generations.

```python
project_view(result, requested)
```

### ReadyRuntime

```python
__init__(self, api, events, log, *, profile_id, lifecycle, run_ref, capabilities=(), tutorial_depot_limit=None, tutorial_new_depot_intents=None, diagnostics='full', role_experience_paths=None, shared_experience_paths=None, shared_experience_profile='official_standard')
```

```python
experience_for(self, role)
```

Role notebook when configured; the legacy shared store otherwise.

`@property`

```python
shared_experience_active(self)
```

```python
attach(self, api, events, run_ref)
```

Trusted launcher after verified lifecycle bind and capture handshake.

```python
startup_page(self, *, limit, text_budget_bytes)
```

```python
delivered_startup(self, ids)
```

Trusted launcher calls only after the complete startup page IO flush.

```python
pending_tips(self, *, limit, text_budget_bytes)
```

```python
snapshot(self)
```

Private evidence only; never include in a returned public result.

```python
record(self, value)
```

```python
suspend(self)
```

Disarm, close event reader and Stage5 workers; parent stops collector.

```python
close(self)
```

Commit/close owned persistence in addition to normal runtime cleanup.

```python
dispatch(self, op, args)
```

```python
handle(self, request)
```

```python
after_public_delivery(self, result, op)
```

Trusted host callback for the final projected response. Invoke it only after the host has emitted and flushed that response. A local write alone cannot establish model receipt.

## scapi.player_slots

[Source](../scapi/player_slots.py)

Internal projection of map slots and minimap colors. A palette entry does not establish that a player has a unit at a particular point.

```python
public_player_slot(owner)
```

Convert a verified zero-based owner to a one-based `player_slot` from 1 through 12. Invalid input returns `None`.

```python
read_player_colors(reader, game_base)
```

Read slot colors and minimap display overrides independently of the observed unit list.

```python
read_current_player_colors(client, observation)
```

Check the active map and epoch before and after the palette read. A mismatch makes the legend unavailable.

```python
project_player_color_legend(geometry)
```

Keep slot colors in the automatic projection and remove frame-specific `display_overrides`.

## scapi.png

[Source](../scapi/png.py)

```python
encode_rgb_png(width: int, height: int, rgb: bytes) -> bytes
```

Encode packed 24-bit RGB bytes into a standard lossless PNG using stdlib only.

## scapi.resource_sites

[Source](../scapi/resource_sites.py)

```python
resource_sites(api, *, unit_budget, include_selected_amount=False)
```

## scapi.resources

[Source](../scapi/resources.py)

```python
resource_snapshot(client, expected_epoch)
```

Read current own totals without an action or a native request.

Minerals/gas are the authoritative current totals supplied to the HUD; its
on-screen number animation may momentarily lag. Supply is exactly the HUD's
visible integer rows (including its per-race cap and upward rounding), never
a cross-race sum. `available` and `over_capacity` are differences between
those displayed integers, not an additional fractional gameplay allowance.

Menus/inactive games, pause, detached bridges and non-human/invalid local
slots are unavailable. Epoch/process changes, in-flight requests, lifecycle
drift, frame changes or differing repeated totals return no partial data.
No automatic retry, pause, selection, camera, learning or action occurs.

### _SnapshotRejected

Internal implementation detail.

```python
__init__(self, reason, status='rejected')
```

## scapi.selection_values

[Source](../scapi/selection_values.py)

```python
selected_own_values(reader, game_base, pointer, kind, selected)
```

## scapi.stage4

[Source](../scapi/stage4.py)

Shared observation and selection behavior. [Stage5](#scapistage5) supplies the active transport and overrides selected methods.

```python
selected_panel_result(reply, knowledge=None, card=None, profiles=None, weapon_names=None, weapon_evidence=None, reused_weapons=None, commit=True, incomplete_building=False, status_text=None, work_progress=None, bind_current=True)
```

Project current selected values and applicable learned details. For an older captured panel whose rules conflict with newer observations, pass `bind_current=False` to retain the learning evidence without replacing current bindings. A temporary owned card can leave `fully_known` in place for a known type, but cannot complete an unknown type. Only the actual selected status establishes `Unpowered`.

### Stage4

```python
control_state(self)
```

Read current control ownership from the active game state.

```python
__init__(self, pid, *, knowledge_path=None, shared_knowledge_path=None, knowledge_mode='official_standard')
```

```python
close(self)
```

```python
observe_view(self, *, unit_budget, text_budget_bytes=65536, encoding='cp1252')
```

Current verified view items with an explicit budget and no silent truncation.

```python
refresh_own_grades(self)
```

Refresh recognized own types from a consistent completed-grade sample without changing selection. Returns `False` if the epoch or sample changed.

```python
minimap_geometry(self)
```

```python
move_minimap(self, ticket, pixel_x, pixel_y)
```

One native Move for the real selected group; camera stays in place.

```python
selected_panel(self, ticket, *, learn_details=False, text_budget_bytes=None, encoding=None)
```

## scapi.stage5

[Source](../scapi/stage5.py)

Current Python interface for a host-bound game. The host collects observations and supplies action tickets. The Operator submits permitted gameplay actions through the host. Menu control, observation acknowledgements and diagnostic reads stay with the host.

```python
action_result(reply)
```

Project native outcomes; a second pending reply stays a clean rejection.

### ButtonTicket

Frozen dataclass fields

```python
pid: int
process_creation: int
epoch: int
generation: int
count: int
card_generation: int
slot: int
```

### TargetTicket

Frozen dataclass fields

```python
pid: int
process_creation: int
epoch: int
generation: int
count: int
target_generation: int
queued_order: int = 0
```

### ProductionTicket

Frozen dataclass fields

```python
pid: int
process_creation: int
epoch: int
generation: int
count: int
queue_generation: int
```

### CargoTicket

Frozen dataclass fields

```python
pid: int
process_creation: int
epoch: int
generation: int
count: int
cargo_generation: int
slot: int
```

### Stage5

```python
drain_observations(self, *, encoding='cp1252')
```

The sole host worker drains completed observations periodically and before game actions. Learning commits before the native acknowledgement. No agent request, selection or menu action is required. The loaded build menu describes mission permissions. Only the current command card supplies live enabled states and actionable tickets.

```python
ack_observations(self, receipts)
```

The host acknowledges stored observations only after durable outbox enqueue. This handoff does not establish model receipt.

```python
remembered_building_changes(self, *, after_sequence, limit, text_budget_bytes)
```

Host-only indexed updates; its checkpoint is an observation history.

```python
remembered_building_kind(self, *, kind, after_sequence=0, limit, text_budget_bytes)
```

Host-only indexed name enrichment of previously observed history.

```python
terrain_view(self, *, tile_budget)
```

Current lawful viewport grid, using the same world pixels as units.

```python
build_sites(self, *, text_budget_bytes, encoding)
```

Current lawful per-building starts before entering placement mode.

```python
menu_state(self)
```

Trusted host-only read of native Game Menu and control ownership.

```python
menu_control(self, *, action)
```

Trusted host protection only, through the actual native Game Menu.

```python
visible_phase(self, *, max_age_ms)
```

Host-only availability and freshness check. The default ABI 27 transport lacks phase fields. The optional [ABI 28 diagnostic](#toolsstage5_visible_phase_client) can report a fresh sample but cannot confirm a visible game stage. `max_age_ms` comes from the host handoff contract. This read neither issues a game request nor enables computer control. The caller adds its run and capture generation to the returned binding.

```python
placement_preview(self, ticket, x, y, *, anchor='main_building_top_left')
```

Observe the current native placement, without submitting a command.

The default anchor is the main building's tile-aligned top left. The
response supplies engine_click_point for the existing target_at call,
including the native offset when an Addon is being placed.

```python
placement_grid(self, ticket)
```

Observe all screen starts for the actual pending building.

```python
observe_view(self, *, unit_budget, terrain_tile_budget=None, text_budget_bytes=65536, encoding='cp1252')
```

Return current unit observations together with the viewport grid.

Publishes both unit and terrain buffers in the same native request (introduced in protocol 17; current default is protocol 27).
The default grid budget covers the complete native viewport without truncating cells; an explicit smaller budget is also accepted.

The `interceptors` groups contain `count`, occupied `cells`, and `cell_counts` for cells 1 through 9 in the current camera’s 3 × 3 grid. Automatic delivery can add `trend` (`N`, `NE`, `E`, `SE`, `S`, `SW`, `W`, `NW` or `mixed`) based on fighters seen moving in both consecutive valid views. Only a strict majority of the matched movements yields a heading. On first sight, after a gap or camera change, or without comparable motion, the field is absent. A heading describes recent movement only. No per-fighter track, parent identity or target is provided. Scarabs use visible rows with `projectile="scarab"`. Neither kind requests learning. The matching bridge can also supply `larva_count`, `visible_effects` and `ground_remains`. See [campaign observations](API.md#campaign-observations).

```python
resource_sites(self, *, unit_budget, include_selected_amount=False)
```

Current resource locations in player vision, independent of the camera.

```python
ui_counters(self, *, text_budget_bytes=65536, encoding='cp1252')
```

Current visible scoreboard/counter text, independent of selection.

```python
own_units(self, *, unit_budget, text_budget_bytes, encoding)
```

Current own entities and positions, independent of the camera.

One row per reported entity. The observation time of an individual job or receiver can predate the roster.
Text budget counts UTF-8 label bytes in all returned rows. Unsupported
containment positions are explicit nulls, never old coordinates.
Larva locations are omitted while their entities/names remain present.
With native gathering support, own gathering rows mark the resource site or null.
On the matching bridge, `constructing` SCVs use the construction site with paired `construction_target` and `builder` tokens. `repairing` is present only while repairing. The own roster excludes Interceptors. Visible brood counts, launched fighter groups, Scarab positions and spell areas belong to the current viewport. See [observation fields](API.md#campaign-observations).
<a id="depot-sight"></a>
**Nydus Canal.** In `own_units`, `nydus_peer` gives the reciprocal own `entity_token` for two linked, completed canals, or `null` when no such pair exists. Both ends must belong to the local player in the same sample. Foreign observations and older bridges omit the field. No peer position is included.

**Timed observations.** With the optional `SCAPI_DepotSightV1` export, `gatherers` on each eligible receiving building starts at `{status:"unknown"}`. The center of the operable view must stay within that visible building. On entry, N counts workers assigned by their last confirmed return target for this job, including waiting workers. The exact threshold is `floor(N / 10)` real seconds and stays fixed during this visit. Zero to nine workers qualify immediately. Leaving or pausing interrupts timing and retains the last reading.

- After one second of a longer observation, `total_at_least` reports the combined count rounded down to a multiple of ten, starting at 20. A previous exact reading in the same band is retained. On a band change, optional `last_exact` preserves the earlier split with its original time.
- At the threshold, `mineral` and `gas` give separate counts as of that observation. They continue to update while centered. `observed_tick_ms` is the tick of the reported reading. An unchanged reading does not trigger a new update.
- Worker markers can remain at the last observed resource offscreen. A marker cannot locate the worker or confirm a resource still exists. Real screen sightings and observed reassignments can revise the job without granting a new depot count. Removal, loss of eligibility or a new episode invalidates a receiver's reading.
- Older bridges with only `SCAPI_HarvestV1` report untimed `gatherers` plus `unassigned_gatherers`. A failed timed read never falls back to these live totals.

A receiving base may also report `harvest_zones` in `own_units`. Its optional `mineral` and `gas` fields are lists of polygons. Each polygon is an ordered list of world-pixel `[x,y]` vertices, closed by joining the last vertex to the first. Mineral areas connect the base to a group of touching mineral footprints. Gas strips connect it to individual gas buildings. These estimates use the latest observed resource geometry, confirmed return destinations and worker size. Missing areas are unknown. They are informational only. You decide where to build, including inside an area. This optional projection joins a successful `resource_sites` read from the same map and episode with the current owned roster. A mineral polygon encloses the base center and the corners of the connected footprints. A gas polygon covers the segment to one owned gas building. Both expand along each axis by the largest observed worker extent for that route. Coordinates describe estimated boundaries. The API does not publish worker tracks or impose any placement checks through this field.
`bounds_px` is the inclusive left, top, right and bottom extent in pixels, or null. The field is also present on every visible unit and building, including foreign units.

```python
selected_members_for_ticket(self, ticket, *, text_budget_bytes=65536, encoding='cp1252', reuse_own_snapshot=False)
```

Join an already observed live ticket to lawfully selected own values.

This uses the same selected values as `current_selection` and skips its initial ticket probe when a foreground action already returned the live ticket. A missing own member requires a fresh roster. With worker tracking enabled, a changed or unreadable worker revision also requires a fresh roster before returning cached job information. A revision alone supplies no job, health or completion facts. Enemy pointers never acquire values.

```python
current_selection(self, *, text_budget_bytes=65536, encoding='cp1252', reuse_own_snapshot=False)
```

Current real selection, with names/positions of its own members.

Ownership lookup uses the same current own snapshot. Enemy selections
do not acquire any off-screen name, position or dynamic value here.
A caller can reuse a recent own snapshot from this epoch under the membership and worker revision checks above.

```python
__init__(self, pid, *, knowledge_path=None, bookmark_path=None, building_memory_path=None, shared_knowledge_path=None, knowledge_mode='official_standard')
```

```python
close(self)
```

```python
resources(self)
```

Current own HUD resource/supply counters; free, read-only, no learning.

```python
remembered_buildings(self, *, limit, text_budget_bytes, cursor=None)
```

Read previously observed enemy buildings and their last recorded positions. `relation` is `enemy`. When available, the one-based `player_slot` belongs to that sighting. Use `record_token` within this game. A live own roster instead marks buildings with `building:true`. Qualified allied and neutral view rows can carry the same flag.

```python
selected_panel(self, ticket, *, learn_details=False, text_budget_bytes=None, encoding=None)
```

A stable single selection learns permitted details after the configured interval, normally two seconds. A newly powered building needs a valid normal card for the full interval to complete missing knowledge. A single selected own Egg can immediately show current HP, `hatching_target` and `work_progress.percent`. Changing eggs does not require learning the type again.

```python
building_memory_status(self)
```

```python
assign_group(self, ticket, slot)
```

```python
select_group(self, slot)
```

```python
focus_selected(self, ticket)
```

```python
save_view(self, slot, *, label, note, text_budget_bytes)
```

```python
list_views(self, *, text_budget_bytes)
```

```python
get_view(self, slot, *, text_budget_bytes)
```

```python
recall_view(self, slot)
```

`@staticmethod`

```python
control_guide()
```

Return the current interface guide. The [native observation logic](../native/stage4_observation.h) preserves the configured `details_wait_ms` interval during camera movement while the same single-selection panel remains valid and its relevant rules stay unchanged. A change of selection restarts the interval. See [HUD learning](API.md#2-session-lifecycle-in-five-steps) and the [feature guide](FEATURES.md#english).

```python
consume_learned_group_card(self)
```

Pop this call's internal group-card learning handoff.

The host consumes it for public-reference projection. It is deliberately
never part of ``command_card``'s public return dict.

```python
command_card(self, ticket, *, text_budget_bytes, encoding)
```

Return the current owned selection’s buttons, enabled state and tickets. Use this live result for actions, including temporary controls. A stable same-type group can learn shared labels without completing single-unit knowledge.

```python
activate_button(self, button, *, queued=False)
```

Use a current train/research/upgrade/build/skill/menu button.

Targeted operations return a target ticket. Each subsequent placement
is another operation in the same budget. No new ability cost is read.

```python
cancel_production_slots(self, production, slots, *, confirmation_timeout=2.0)
```

Submit one original entry, then stop if its effect is unconfirmed.

The transport acknowledges submission only. Even an expected remaining
list can also result from completion or human edits, so it cannot
authorize the next cancellation. No queued operation is retried.

```python
cancel_all_production(self, production, *, confirmation_timeout=2.0)
```

Request clearing this queue through individually charged actions.

```python
select_same_type(self, x=None, y=None, *, larva=None)
```

Use a point or `larva=True` alone. The latter uses native same-type selection for up to 12 own operable screen larvae across broods. The live Select Larva button on a selected base is the separate brood selection path. All three paths require the returned selection and current command card for subsequent production. The two new argument forms require the optional `SCAPI_LarvaV1` export.

```python
select_at(self, x=None, y=None, *, add=False, entity_token=None, gathering=None, larva_of=None)
```

Select by point, visible own token, gathering filter or `larva_of`. Pass a visible own Hatchery, Lair or Hive entity token as `larva_of` alone to select one random selectable larva of that exact mother. A missing mother or empty candidate set never substitutes another brood.
With the optional worker table, `gathering='mineral'` or `gathering='gas'` alone selects one random matching own worker in the operable view. Ordinary `select_box` uses actual workers in the box, including gatherers whose resource marker lies outside it.

```python
target_at(self, target, x=None, y=None, *, entity_token=None)
```

Click the current operable viewport for this exact pending operation.

```python
move_selected(self, ticket, x, y, *, queued=False)
```

Move the actual selected group, optionally appending a native order.

```python
move_minimap(self, ticket, pixel_x, pixel_y, *, queued=False)
```

One native Move at an existing minimap point; camera stays in place.

```python
attack_move(self, ticket, x, y, *, queued=False)
```

```python
right_click(self, ticket, x, y, *, queued=False)
```

Native contextual right-click on the current operable viewport.

Ground normally moves; units can cause attack, follow, boarding or
worker work as resolved by the game's current actors and target.
Use actual Load/Unload buttons for transport commands as available.

```python
cancel_pending(self)
```

Press native ESC for the current command target/placement mode.

```python
unload_one(self, passenger)
```

Unload one current visible cargo icon of the real selected carrier.

```python
patrol(self, ticket, x, y, *, queued=False)
```

```python
attack_move_minimap(self, ticket, pixel_x, pixel_y, *, queued=False)
```

```python
patrol_minimap(self, ticket, pixel_x, pixel_y, *, queued=False)
```

```python
halt_construction(self, ticket)
```

```python
resume_construction(self, ticket, x, y)
```

```python
cancel_construction(self, ticket)
```

```python
cancel_research(self, ticket)
```

```python
cancel_upgrade(self, ticket)
```

```python
cancel_morph(self, ticket)
```

```python
cancel_addon(self, ticket)
```

```python
cancel_production(self, production, slot)
```

Cancel exactly one current queue entry; consumes one shared action.

## scapi.supply_knowledge

[Source](../scapi/supply_knowledge.py)

```python
selected_supply_type(snapshot, expected_kind, expected_owner)
```

Pure mirror of target 424AD0/43BBB0 on an authorized selected CUnit.

The caller verifies ownership and checks the epoch, selection generation
and selected pointer before and after the snapshot. This function reads
the supplied bytes.

```python
normalize_selected_supply(unit_snapshot, rawtable, *, expected_kind=None, expected_owner=None)
```

Return private {kind, raw, amount}; caller supplies the legal OWN gate.

Optional expected values permit comparison with the already verified panel.
Without them this only normalizes the supplied bytes, not ownership/access.

### SupplyKnowledge

```python
__init__(self, knowledge, rules)
```

```python
snapshot(self)
```

Private current-map applicability bytes, never a public knowledge list.

```python
learn(self, display_kind, raw)
```

Persist only an authorized own-selected UI-normalized observation.

```python
value(self, kind, snapshot)
```

Cache-only learned amount if this private snapshot's raw byte matches.

## scapi.terrain

[Source](../scapi/terrain.py)

```python
terrain_view(api, *, tile_budget)
```

Return the whole current 32px grid, with sixteen 8px samples per tile.

Explored fog retains ground geometry and the last observed creep state.
Power is specific to the actual active placement type,
and is unknown unless its complete candidate footprint is legally visible.

```python
terrain_from_reply(api, result, *, tile_budget, metadata_only=False)
```

Decode the terrain attachment committed by observe-view's same request.

```python
placement_preview(api, ticket, x, y, *, anchor='main_building_top_left')
```

Validate one actual placement without issuing a command or spending APM.

x/y are tile-aligned world pixels. The default uses the main building's
top left; engine_anchor preserves target_at's existing click semantics.
Submit a successful preview using its engine_click_point to target_at.
That click may differ from the footprint's world origin when the camera
is aligned to 8 pixels but not 32; it inverts the actual native snap.

```python
placement_grid(api, ticket)
```

Observe every top-left placement origin on the current screen for this pending ticket.

## scapi.terrain_reference

[Source](../scapi/terrain_reference.py)

```python
canonical(value)
```

```python
aligned(value)
```

```python
build_screen_terrain(terrain, store=None)
```

Render the observed live/fog screen as compact 16x16px characters.

Current cells use live walkability so doors are visible immediately. Fog
cells use their static ground attachment, while remembered creep and an
unresolved terrain label may fall back to this scope's lawfully learned
SQLite history. Any missing 8px subcell keeps its 16px cell unknown.

```python
merge_known(old, new)
```

Unknown/obscured subcells do not erase legitimately learned geometry.

```python
project_automatic_view(view)
```

Automatic wire keeps UI metadata; fixed map lives in SQLite.

Existing remembered_buildings updates remain the independent building overlay.
Placement still uses the actual native preview, never this historical map.

### TerrainReference

```python
__init__(self, knowledge)
```

```python
observe_resources(self, snapshot, *, visibility, observed_session, expected_session, include_selected_amount=False, selected=None, current_camera=None, census_serial=None, published_tokens=())
```

Merge one lawful resource census; reference history never drives game IO.

A missing row is only absent from the census. A complete matching
operable-viewport mask must cover every old footprint tile before recording an
observed absence. Resource amount is admitted only by a successful real
selection's one-shot UI read, never by an automatic census.

`@staticmethod`

```python
geometry_qualification(cell)
```

`@staticmethod`

```python
geometry(cell)
```

```python
observe(self, terrain, *, observed_session, expected_session)
```

Caller supplies identities from the completed lawful sample boundary.

```python
read_grid(self, args)
```

Render one bounded rectangle entirely from last-observed SQLite rows.

This is history, never a current screen: every remembered creep tile is
creep_fog, and a rectangle tile with no stored row is unknown.

```python
read(self, args)
```

## scapi.terrain_semantics

[Source](../scapi/terrain_semantics.py)

```python
terrain_label(tileset, kind)
```

Only name an unambiguous rendered-tile family, never a whole map.

```python
attach_unit_terrain(fields, terrain)
```

Match the same native snapshot's actual centre, not its hit-test anchor.

## scapi.tips

[Source](../scapi/tips.py)

### TipsRuntime

```python
__init__(self, store, *, profile_id, panel_scope=None)
```

```python
close(self)
```

```python
reference_read(self, *, tip_id=None, query=None, cursor=None, limit=32)
```

Read local offers and unit Tips acknowledged in the same shared knowledge store.

``query`` searches offered Tips only (never ``tips_reference_v1``
rows that were not offered), case-insensitively. The complete query
matches as a substring of id/text/unit or button names, or every
whitespace-separated token matches at least one of those fields.

```python
bind_panel_scope(self, scope)
```

Record scope provenance only; internal panel names grant no Tip gates.

```python
observe_button_names(self, names, *, source_ref)
```

Compatibility hook. Command card labels cannot trigger a unit Tip.

```python
observe_public_names(self, names, *, source_ref)
```

Pass names from the final delivered public result. A unit Tip requires a newly learned type and a matching unit keyword. Prior partial or full knowledge prevents another automatic offer. Preserve the same profile when retrying an unacknowledged offer.

```python
observe_view_signals(self, view, *, source_ref)
```

Use only an acknowledged public view to evaluate sighting-based Tips. A Carrier by itself establishes no Interceptor launch.

```python
pending(self, *, limit, text_budget_bytes, capabilities=(), startup_only=False)
```

Budgeted offers. Only acknowledge after the response reaches the player. Isolated mode disables in-game Tips. Startup instructions are independent.

capabilities must come from the host's actual lifecycle implementation;
values are restart/objectives/save/load, not inferred from Tip text.
Byte budget covers compact UTF-8 JSON of the complete items array.

```python
acknowledge(self, tip_ids)
```

Acknowledge only previously offered IDs; no name or skill unlocks.

## scapi.ui_counters

[Source](../scapi/ui_counters.py)

```python
ui_counters_snapshot(client, expected_epoch, *, text_budget_bytes=65536, control_budget=64, encoding='cp1252', _budget=None)
```

Free read; grow explicit read budgets on demand, never return a prefix.

Native pause/menu, process/epoch drift, layout mismatch, changing UI data and
malformed linked lists return no partial counters. Budget replies are read
requirements rather than truncation or a persistent limit on displayed UI.
One cooperative time budget covers reads and validation, including retries
when Stage5 passes the same internal budget. No OS read is interruptible.

### _ReadBudget

Internal implementation detail.

```python
__init__(self, result)
```

## scapi.unit_bounds

[Source](../scapi/unit_bounds.py)

The host reads pixel extents only for types already admitted to a visible or owned-unit observation. Extents alone never reveal a hidden center or provide a click point.

### UnitBounds

```python
__init__(self, client, state)
```

```python
for_kind(self, kind)
```

Return `bounds_px` as the inclusive pixel extents `[left, top, right, bottom]` relative to the center. Geometry that cannot be validated yields `None` without dropping the unit.

## scapi.view_bookmarks

[Source](../scapi/view_bookmarks.py)

```python
validate_save(slot, label, note, *, text_budget_bytes)
```

Validate metadata before the caller spends a native action allowance.

### BookmarkStore

```python
__init__(self, path, session_key)
```

```python
close(self)
```

```python
contains(self, slot)
```

Cheap occupancy check; it never fetches text or coordinates.

```python
save(self, slot, x, y, label, note, *, text_budget_bytes, overwrite=False)
```

```python
list(self, *, text_budget_bytes)
```

Return all three slots and saved labels, never note bodies.

```python
get(self, slot, *, text_budget_bytes)
```

Read one full label/note or return the required budget first.

```python
read_coords(self, slot)
```

Controller-only recall input; no labels or notes are materialized.

## scapi.visible_effects

[Source](../scapi/visible_effects.py)

Internal projection of ground remains and visible Dark Swarm, Psionic Storm and Arbiter Recall graphics. The view can contain multiple overlapping areas, including spells over empty ground.

```python
bind_visible_effects(client, base, image_size)
```

Bind the optional `SCAPI_VisibleEffectsV1` export when present. Older ABI 27 DLLs can lack this table.

```python
read_visible_effects(client, state)
```

Read the same viewport, epoch and publication serial. Each row has a `kind` (`dark_swarm`, `psionic_storm` or `recall`) and clipped `visible_bounds_px`. The `left`, `top`, `right` and `bottom` edges are inclusive map pixels. These bounds describe the visible graphic. A Recall graphic alone cannot identify the caster or distinguish departure from arrival. Preserve coincident rows. v69 adds native kind 3 to the existing table. Use the matching decoder because earlier decoders reject unknown kinds. Older bridges cannot report Recall. An empty list clears prior areas, `None` means unsupported, and a torn snapshot raises `EffectsChanged`.

```python
read_ground_remains(client, state)
```

Reads the optional ground table for the same viewport, epoch and serial. Each row contains `kind` and integer `x`, `y` in visible map pixels. The shared shapes are `humanoid`, `ghost_like`, `egg`, `small_building_rubble` and `large_building_rubble`. Other kinds are `broodling`, `defiler`, `drone`, `hydralisk`, `larva`, `ultralisk`, `zergling`, `dragoon`, `lurker` and `medic`. All are appearances only. An empty list clears previous traces. `None` means unsupported. An invalid or torn table raises `EffectsChanged`.

### EffectsChanged

Inherits from `ValueError`.

## scapi.visible_phase

[Source](../scapi/visible_phase.py)

Host diagnostic projection. The default ABI 27 transport has no phase extension. Even a fresh ABI 28 diagnostic sample leaves `available=False` and `phase='unknown'` because the presentation boundary is unverified.

```python
project_visible_phase(before, after, *, pid, process_creation, epoch, now_tick_ms, max_age_ms)
```

## scapi.visible_status

[Source](../scapi/visible_status.py)

```python
visible_panel_status(reader, state, text, *, _budget=None)
```

Return the drawn status string, or None when its control is absent.

The native renderer owns localization and status precedence. In particular,
foreign hallucination identity is never inferred from the raw unit flags.
A stale own-only hallucination text pointer is suppressed for foreign units.
RuntimeError means the sample changed or its source was malformed.
TextBudgetRequired retains the caller's existing explicit budget contract.

## scapi.weapon_names

[Source](../scapi/weapon_names.py)

### WeaponNames

```python
__init__(self, reader, game_base)
```

```python
read_selected(self, state, text)
```

```python
selected_evidence(self, stamp, encoding)
```

```python
reuse(self, observed, knowledge)
```

Compare known bytes only; never scan/decode a new loaded string.

Each SQL seek returns one known candidate for this observed key. On a
mismatch the first different byte strictly extends the loaded prefix,
so failed seeks are bounded by known label length, not history count.
Buffers contain at most one loaded prefix per current tooltip; no
historical raw/name lists are accumulated. Each added byte is read
only up to a previously legally learned candidate length.

```python
unchanged(self, stamp)
```

## scapi.wire_identity

[Source](../scapi/wire_identity.py)

```python
creation_integer(value)
```

Accept exact Python uint64 or canonical ASCII decimal, never approximation.

```python
normalize_identity(value)
```

Known ticket/session path only; preserve exact later validation of all fields.

```python
decode_request(request)
```

Normalize only the executable identity argument belonging to this operation.

```python
encode_public_frame(value)
```

Clone known public frame paths; arbitrary experience contents stay untouched.

## tools.__init__

[Source](../tools/__init__.py)

Package marker for trusted host, maintenance and diagnostic utilities. Gameplay agents do not invoke these tools.

## tools.build_native

[Source](../tools/build_native.py)

Offline native build utilities for the host. The default bridge uses v69 / ABI 27. The optional visible-phase diagnostic uses v50 / ABI 28.

```python
wide_path_literal(path)
```

Encode an exact Windows path as an ASCII-only C wide-string literal for the native build.

```python
pe32(path)
```

```python
compile_native(compiler, arguments)
```

```python
require_max_path(targets, parser)
```

The fixed outputs must each fit the Win32 path limit. The default build also warns if a future episode would exceed that limit even with shorter names.

```python
refuse_existing(targets, parser)
```

```python
verify_loader_allowlist(loader, dll)
```

```python
main(argv=None)
```

## tools.native_episode_artifacts

[Source](../tools/native_episode_artifacts.py)

```python
fits_win32_path(path)
```

Return whether the Windows path fits in fewer than 260 UTF-16 code units, leaving room for the terminator.

```python
check_episode_paths()
```

Check the configured episode directory without creating files. The usual names take precedence. Shorter names retain the complete episode identity. If neither pair fits, this raises `ValueError`. Rebuild in a shorter final API directory before using episode transitions.

```python
episode_spec(candidate)
```

Validate only the exact host recipe, not an arbitrary DLL/EXE directory.

```python
approved_episode_candidate(candidate)
```

```python
approved_episode_loader(loader)
```

```python
build_episode_candidate(*, compiler=None)
```

Copy unchanged bridge bytes and compile one exact-path loader, once. Use the returned candidate and loader paths. An overlong pair is rejected before its episode directory is created.

No game/process discovery or injection occurs here. Old images are never
overwritten or deleted; their private memory remains until ordinary game exit.

## tools.native_loader_runtime

[Source](../tools/native_loader_runtime.py)

```python
prepare_loader_runtime(source_loader)
```

Pin a fixed or exact recipe-bound episode loader and inspect its child.

### NativeLoaderRuntimeError

Inherits from `RuntimeError`.

```python
__init__(self, message, receipt)
```

### _GUID

Internal implementation detail.

### _FILE_INFO

Internal implementation detail.

### _ACL_INFO

Internal implementation detail.

### _SID_ATTR

Internal implementation detail.

### _LUID

Internal implementation detail.

### _LUID_ATTR

Internal implementation detail.

### _OVERLAPPED

Internal implementation detail.

### _STARTUPINFO

Internal implementation detail.

### _PROCESS_INFO

Internal implementation detail.

### _Windows

Internal implementation detail.

```python
__init__(self)
```

`@staticmethod`

```python
check(ok, operation)
```

```python
close(self, handle)
```

```python
open(self, path, *, write=False, create=False, directory=False, share=1)
```

```python
local_app_data(self)
```

```python
sid_rid(self, sid)
```

```python
label(self, handle)
```

```python
token(self, process)
```

```python
copy_and_lock(self, source, target)
```

```python
probe(self, path, receipt)
```

### LoaderRuntime

```python
__init__(self, windows, source)
```

```python
mark_execution_started(self)
```

```python
close(self, *, completed=False)
```

Release handles; never let file cleanup replace installation ownership.

A thrown/unknown execution retains its unique copy. Only a returned
process result or a never-started attempt permits removal.

## tools.role_experience_cli

[Source](../tools/role_experience_cli.py)

```python
parser()
```

```python
main(argv=None)
```

## tools.session_native_cleanup

[Source](../tools/session_native_cleanup.py)

Trusted host verification for a specific binding, original snapshot and quiescence receipt. The optional v50 / ABI 28 diagnostic is outside the supported cleanup set.

```python
game_path(explicit=None)
```

Resolve a bound game path at call time, using the explicit value, `SCAPI_GAME_EXE` or the built-in default in that order.

```python
approved_candidate(candidate)
```

```python
validate_original_snapshot(binding, original, *, game=None)
```

Reject absent/partial/other-run snapshots before any mutation.

```python
validate_quiescence(binding, receipt, *, game=None)
```

```python
module_entry_for_api(api)
```

Use the exact ctypes structure bound to this API instance's functions.

CLI imports can load stage2_readprobe under both package and bare names.
Equal layouts remain distinct Python ctypes classes; do not cast past the
type check or replace a live function's declared signature.

```python
read_current_inventory(client)
```

For authorized cleanup, use the existing owned handle to enumerate the current modules of the exact bound process. This read performs no process discovery or Client construction.

```python
verify_native_cleanup(client, *, binding, original, quiescence, drained, inventory_reader=read_current_inventory, game=None)
```

Independent read-only check; also usable after an unknown request result.

Uses no request(), arm(), ACK, external process exit or API.close(). Missing
evidence raises CleanupBlocked; mismatches return fully_withdrawn:false.

### CleanupBlocked

Inherits from `RuntimeError`.

### NativeCleanupAttempt

```python
__init__(self, *, binding, original, game=None)
```

```python
execute(self, client, *, quiescence, drain_after_stop, inventory_reader=read_current_inventory)
```

## tools.stage2_readprobe

[Source](../tools/stage2_readprobe.py)

Host diagnostics for the selected executable and process identity. Keep process handles, addresses and unprojected reads private.

```python
number(value)
```

```python
checked_range(address, size)
```

```python
path_key(path)
```

```python
resolve_target(target=None)
```

Resolve the selected executable at call time without process discovery.

```python
load_profile(target=None)
```

Return the selected executable’s identity profile without reading game memory.

```python
module_address(module, rva, size)
```

```python
main(argv=None)
```

Read-only process and module probe for the selected installation.

### ProbeError

Inherits from `Exception`.

```python
__init__(self, code, message, **details)
```

```python
record(self)
```

### PROCESSENTRY32W

Inherits from `C.Structure`.

### MODULEENTRY32W

Inherits from `C.Structure`.

### MEMORY_BASIC_INFORMATION

Inherits from `C.Structure`.

### WinAPI

```python
__init__(self, target=None)
```

```python
failure(self, operation, **details)
```

```python
target_path(self, target=None)
```

Use the explicit target, then the constructor target, then the current environment and default.

```python
image_path(self, handle)
```

```python
snapshot(self, flags, pid)
```

```python
processes(self, target=None)
```

```python
module(self, pid, target=None)
```

### WinReader

```python
__init__(self, api, pid)
```

```python
close(self)
```

```python
metadata(self)
```

```python
validate_range(self, address, size)
```

```python
read(self, address, size)
```

## tools.stage3_client

[Source](../tools/stage3_client.py)

Base mailbox transport. Its Client constructor is inherited by the later transport classes. Select the [Stage5 client](#toolsstage5_client) for v69 / ABI 27.

```python
resolve_target(target=None)
```

Resolve the selected executable at call time. The host compares the process image with the expected path before accepting the binding.

```python
dll_export_rva(name, dll_path=DLL, state_type=State)
```

Read the one built PE's named export; reject forwarded/out-of-image data.

### State

Inherits from `C.Structure`.

### MailboxBusyError

Inherits from `ValueError`.

### Client

```python
__init__(self, pid, expected_path=None)
```

```python
close(self)
```

```python
peek(self)
```

```python
arm(self, enabled, interval_ms=None)
```

```python
request(self, op, x=0, y=0, epoch=None, selection=None, timeout=5.0, *, x2=0, y2=0, add=False, extra=None)
```

## tools.stage4_client

[Source](../tools/stage4_client.py)

Intermediate transport for attention settings and the single event acknowledger. The v69 client inherits these methods.

### State

Inherits from [`tools.stage3_client.State`](#toolsstage3_client).

### EventAcknowledgerActiveError

Inherits from `RuntimeError`.

### Client

Inherits from [`tools.stage3_client.Client`](#toolsstage3_client).

```python
configure_attention(self, *, view_ms, dynamic_ms, detail_ms, contact_ms)
```

```python
configure_detail_test(self, wait_ms)
```

Explicit development value; this does not choose a production policy.

## tools.stage4_event_collector

[Source](../tools/stage4_event_collector.py)

Trusted host event reader. The command-line default uses Stage4. Select `tools.stage5_client.Client` explicitly for v69 / ABI 27. Only the designated acknowledger may advance the native cursor.

```python
record_hash(data)
```

```python
decode_slot(raw, sequence, epoch)
```

```python
write_status(path, value)
```

```python
main(*, client_factory=Client, evidence_stage='stage4', evidence_root=None)
```

### StreamReader

```python
__init__(self, client, generation, *, acknowledger=False)
```

```python
header(self)
```

```python
read_batch(self, limit)
```

```python
acknowledge(self, next_sequence)
```

```python
close(self)
```

## tools.stage4_event_journal

[Source](../tools/stage4_event_journal.py)

```python
__all__ = ['AppendResult', 'EVENT_TEXT_BYTES', 'Event', 'Journal', 'JournalClosedError', 'JournalConflict', 'JournalCursorError', 'JournalError', 'JournalEvent', 'JournalOrderError', 'JournalSchemaError', 'JournalValidationError', 'Page', 'RunStatus']
```

### JournalError

Inherits from `Exception`.

### JournalValidationError

Inherits from `JournalError`, `ValueError`.

### JournalConflict

Inherits from `JournalError`.

### JournalOrderError

Inherits from `JournalError`.

### JournalClosedError

Inherits from `JournalError`.

### JournalSchemaError

Inherits from `JournalError`.

### JournalCursorError

Inherits from `JournalValidationError`.

### Event

Frozen dataclass fields

```python
sequence: int
epoch: int
observed_tick: int
type: int
x: int
y: int
color: int
text: bytes
text_bytes: int | None = None
```

### JournalEvent

Frozen dataclass fields

```python
run_id: int
sequence: int
epoch: int
observed_tick: int
received_monotonic_ns: int
type: int
x: int
y: int
color: int
text_bytes: int
text: bytes
overflow: bool
gap: bool
```

### RunStatus

Frozen dataclass fields

```python
run_id: int
epoch: int
started_ns: int
closed_ns: int | None
overflow: bool
lost_max: int
last_sequence: int
event_count: int
gap_events: int
missing_sequences: int
first_received_ns: int | None
last_received_ns: int | None
last_observed_tick: int | None
```

### AppendResult

Frozen dataclass fields

```python
run_id: int
inserted: int
duplicates: int
persisted_through: int | None
acknowledged: bool
ack_next: int | None
overflow: bool
gap_events: int
missing_sequences: int
```

### Page

Frozen dataclass fields

```python
events: tuple[JournalEvent, ...]
next_cursor: str | None
has_more: bool
```

### Journal

```python
__init__(self, path: str | Path, *, clock_ns: Callable[[], int]=time.monotonic_ns) -> None
```

```python
close(self) -> None
```

```python
start_run(self, epoch: int, *, started_ns: int | None=None) -> int
```

Create a new isolated run, even when ``epoch`` was used before.

```python
finish_run(self, run_id: int, *, closed_ns: int | None=None) -> int
```

Mark a run closed.  Existing event rows are untouched.

```python
append(self, run_id: int, events: Iterable[Event], *, overflow: bool=False, lost: int=0, ack: Callable[[int], None] | None=None) -> AppendResult
```

Append a batch in one transaction.

``overflow``/``lost`` are transport-status observations, not event
payload.  They may be supplied with an empty ``events`` iterable to
update the run's sticky overflow state.  ``lost`` is the highest
observed native lost counter; it never decreases within a run.

``ack`` is invoked only after a successful COMMIT. New sequences
must form a contiguous prefix; an out-of-order/gap batch is rolled
back without acknowledging it, so the missing records can be read
before retrying that batch. Legacy runs with gaps remain readable
but cannot receive further appends; explicit recovery is required.

```python
status(self, run_id: int) -> RunStatus
```

```python
read_events(self, run_id: int, *, limit: int, cursor: str | None=None) -> Page
```

Read at most ``limit`` events after ``cursor``.

``limit`` is mandatory and must be a positive int.  The query fetches
at most ``limit + 1`` rows to determine ``has_more``; it never loads
the whole run.

## tools.stage5_client

[Source](../tools/stage5_client.py)

Default transport for v69 / ABI 27. It inherits `Client.__init__(self, pid, expected_path=None)` from [the base client](#toolsstage3_client). A missing optional export limits the corresponding observation or selection feature.

### State

Inherits from [`tools.stage4_client.State`](#toolsstage4_client).

### Client

Inherits from [`tools.stage4_client.Client`](#toolsstage4_client).

```python
harvest_revision(self)
```

Return a change hint for worker sampling, or `None` when unavailable. The host still runs its normal census. A hint alone contains no worker assignment.

```python
arm(self, enabled, interval_ms=None)
```

Trusted host control. An explicit action interval must be an integer of at least 334 milliseconds and less than 2³¹ milliseconds.

## tools.stage5_visible_phase_client

[Source](../tools/stage5_visible_phase_client.py)

### State

### Client

Inherits methods from [`tools.stage5_client.Client`](#toolsstage5_client) using the optional **v50 / ABI 28** visible-phase diagnostic layout.
