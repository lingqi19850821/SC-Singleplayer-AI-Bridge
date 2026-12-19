"""Decode timed receiver observations and retain lawful worker sightings.

The private assignment table may change anywhere on the map. Never derive a
public depot count from those rows when the timed companion is present.
"""

import ctypes as C
import struct
from copy import deepcopy
from typing import NamedTuple

from tools.stage2_readprobe import ProbeError
from .harvesting import Assignment, HarvestChanged, WORKERS

_HEADER = struct.Struct('<5I')
_ROW = struct.Struct('<8I')
_MAX_UNITS = 1700
_TABLE_BYTES = _HEADER.size + _ROW.size * _MAX_UNITS
_IN_VIEW = 2
_HAS_EXACT = 1


def bind_depot_sight(client, base, image_size, export):
    client.depot_sight_address = None
    try:
        offset = export('SCAPI_DepotSightV1', client.dll_path, C.c_ubyte * _TABLE_BYTES)
    except ValueError as exc:
        if str(exc) == 'missing mailbox export':
            return
        raise
    if offset < 0 or offset + _TABLE_BYTES > image_size or client.harvest_address is None:
        raise ValueError('invalid depot sight companion')
    client.depot_sight_address = base + offset


class DepotSight(NamedTuple):
    depots: dict
    visible: set


def _counts(precision, tick, mineral, gas, floor, last_tick, flags):
    if flags not in (0, _HAS_EXACT) or mineral + gas > _MAX_UNITS:
        raise HarvestChanged()
    if not flags and (mineral or gas or last_tick):
        raise HarvestChanged()
    if precision == 0 and not (flags or tick or floor):
        return {'status': 'unknown'}
    exact = {'mineral': mineral, 'gas': gas, 'observed_tick_ms': last_tick}
    if precision == 2 and flags and tick == last_tick and not floor:
        return exact
    if precision == 1 and 20 <= floor <= _MAX_UNITS and floor % 10 == 0:
        value = {'total_at_least': floor, 'observed_tick_ms': tick}
        if flags:
            value['last_exact'] = exact
        return value
    raise HarvestChanged()


def read_sight(client, state, count, assignments):
    """Only a missing export permits the legacy count path, never a torn read."""
    address = getattr(client, 'depot_sight_address', None)
    if address is None:
        return None
    if assignments is None or state.get('operation') != 38:
        raise HarvestChanged()
    try:
        header = client.reader.read(address, _HEADER.size)
        magic, epoch, serial, op, size = _HEADER.unpack(header)
        if (magic != 0x31534453 or epoch != state['epoch'] or op != 38 or
                serial != state['serial'] or serial != state['completed_serial'] or
                not 0 <= size <= count <= _MAX_UNITS):
            raise HarvestChanged()
        data = client.reader.read(address + _HEADER.size, size * _ROW.size) if size else b''
        if len(data) != size * _ROW.size or header != client.reader.read(address, _HEADER.size):
            raise HarvestChanged()
        depots, visible = {}, set()
        for identity, precision, tick, mineral, gas, floor, last_tick, flags in _ROW.iter_unpack(data):
            if not 0 < identity <= 0x07ffffff or identity in depots or identity in visible:
                raise HarvestChanged()
            if flags == _IN_VIEW:
                if precision or tick or mineral or gas or floor or last_tick:
                    raise HarvestChanged()
                visible.add(identity)
            else:
                depots[identity] = _counts(precision, tick, mineral, gas, floor, last_tick, flags)
        if depots.keys() != {i for i, job in assignments.items() if job.kind == 'depot'}:
            raise HarvestChanged()
        return DepotSight(depots, visible)
    except (OSError, ProbeError, struct.error) as exc:
        raise HarvestChanged() from exc


class WorkerMemory:
    """Keep only this session's last observed gathering jobs, never a body track."""

    def __init__(self, scope):
        self.scope = scope
        self.jobs = {}
        self.selection = None
        self.selected = set()
        self.retasked = {}
        self._previous_jobs = {}

    def observe_visible(self, units):
        # A short visit may end before the next own roster is read. Commit
        # the legal sighting here too. Resource coordinates are not body pixels.
        changed = False
        for row in units:
            token = row.get('entity_token')
            if not token or row.get('relation') != 'own':
                continue
            kind = row.get('gathering')
            if kind in ('mineral', 'gas'):
                old = self.jobs.get(token)
                pos = row.get('position')
                same = old and old.kind == kind and old.position == pos
                if not same:
                    self.jobs[token] = Assignment(kind, deepcopy(pos), 0)
                    changed = True
            elif token in self.jobs:
                del self.jobs[token]
                changed = True
            self.retasked.pop(token, None)
        return changed

    def note_selection(self, api, epoch, generation, pointers):
        self.selection = (epoch, generation)
        rows = api._last_own_by_command_identity
        kinds = api._last_own_types_by_command_identity
        self.selected = {rows[i]['entity_token'] for _, i, own in pointers
                         if own and kinds.get(i) in WORKERS and i in rows}

    def note_order(self, api, epoch, generation, operation, reply, extra):
        # Never turn a queued, rejected or targeting-only click into evidence.
        if (not reply or reply.get('result') != 'ok' or extra.get('queued_order')
                or operation not in ('right-click', 'move', 'move-minimap', 'attack-point',
                                     'patrol-point', 'attack-minimap', 'patrol-minimap',
                                     'command-target', 'command-button')):
            return
        state = reply.get('developer_after', {})
        if (operation in ('command-target', 'command-button') and state.get('command_phase') != 4):
            return
        if (state.get('epoch') != epoch or state.get('selection_generation') != generation or
                getattr(api, '_last_own_epoch', None) != epoch):
            return
        if self.selection != (epoch, generation):
            # A select + order chain may change selections again before any
            # action feedback. Resolve the exact actors while this ticket is live.
            try:
                observed = api._selected_pointers(state)
                if observed is None or len(observed[1]) != state.get('selection_count'):
                    return
                after = api._client.peek()
                if any(after.get(k) != state.get(k) for k in
                       ('epoch','serial','selection_generation','selection_count','tile_pointer')):
                    return
                self.note_selection(api, epoch, generation, observed[1])
            except (OSError, ProbeError, ValueError, struct.error, KeyError, IndexError):
                # An optional read cannot turn a completed command into a retry.
                return
        for token in self.selected:
            self.retasked[token] = (state.get('scene_frame_count'), self._previous_jobs.get(token))

    def project(self, sight, jobs, workers, rows, eligible):
        if not sight.visible.issubset(workers):
            raise HarvestChanged()
        public = dict(jobs)
        remembered = {}
        private = {}
        for identity in workers:
            row = rows[identity]
            token = row['entity_token']
            job = jobs.get(identity)
            if row.get('position_basis') == 'carrier' or (job and job.kind not in ('mineral','gas')):
                continue
            previous = self.jobs.get(token)
            if job:
                private[token] = (job.kind, (job.position['x'], job.position['y']) if job.position else None)
            order = self.retasked.get(token)
            if identity in sight.visible or (order and private.get(token) != order[1]):
                if job:
                    remembered[token] = Assignment(job.kind, deepcopy(job.position), job.depot)
                continue
            if token in self.jobs or job:
                # None is an unknown job, not a zero count. A never-seen
                # gatherer must not reappear as idle just as its patch expires.
                remembered[token] = previous
                if previous is None:
                    public.pop(identity, None)
                    row['position'] = None
                    eligible[token] = False
                else:
                    public[identity] = Assignment(previous.kind, deepcopy(previous.position), previous.depot)
        return public, remembered, private

    def commit(self, remembered, private, frame):
        # An unchanged first post-order frame cannot authorize some later
        # unrelated offscreen change. Never predict a reassignment from a click.
        self.retasked = {token: order for token, order in self.retasked.items()
                         if frame is not None and frame == order[0] and private.get(token) == order[1]}
        self._previous_jobs = private
        self.jobs = remembered
