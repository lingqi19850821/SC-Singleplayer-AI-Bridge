"""Project own worker jobs from a completed, matching native snapshot."""

from typing import NamedTuple
import struct

from tools.stage2_readprobe import ProbeError


WORKERS = frozenset((7, 41, 64))
DEPOTS = frozenset((106, 131, 132, 133, 154))
_HEADER = struct.Struct('<5I')
_ROW = struct.Struct('<IIiiI')
_KIND = {1: 'mineral', 2: 'gas', 3: 'depot', 4: 'constructing', 5: 'repairing'}


class HarvestChanged(ValueError):
    """The optional table no longer describes the requested snapshot."""


class Assignment(NamedTuple):
    kind: str
    position: dict | None
    depot: int


def read_assignments(client, state, count, operation):
    """None means an older DLL. Never reuse a previous table or match by name."""
    address = getattr(client, 'harvest_address', None)
    if address is None:
        return None
    try:
        raw = client.reader.read(address, _HEADER.size)
        magic, epoch, serial, op, n = _HEADER.unpack(raw)
        if (magic != 0x31564853 or epoch != state['epoch'] or serial != state['completed_serial']
                or serial != state['serial'] or op != operation or state['operation'] != op
                or not 0 <= n <= count <= 1700):
            raise HarvestChanged()
        data = client.reader.read(address + _HEADER.size, n*_ROW.size) if n else b''
        if len(data) != n*_ROW.size or raw != client.reader.read(address, _HEADER.size):
            raise HarvestChanged()
        result = {}
        for identity, kind, x, y, depot in _ROW.iter_unpack(data):
            if (not 1 <= identity <= 0x07ffffff or identity in result or kind not in _KIND
                    or depot > 0x07ffffff or (operation == 15 and (depot or kind == 3))
                    or (kind in (3,5) and (depot or (x,y) != (-1,-1)))
                    or (kind == 4 and ((x,y) == (-1,-1) or (operation == 38 and not depot)))):
                raise HarvestChanged()
            position = None
            if (x,y) != (-1,-1):
                if not (0 <= x < state['width_tiles']*32 and 0 <= y < state['height_tiles']*32):
                    raise HarvestChanged()
                position = {'x':x, 'y':y}
            result[identity] = Assignment(_KIND[kind], position, depot)
        return result
    except (OSError, ProbeError, struct.error) as error:
        raise HarvestChanged() from error


def mark_gatherer(row, assignment):
    if assignment.kind == 'repairing':
        row['repairing'] = True
        return
    if assignment.kind == 'constructing':
        row['constructing'] = True
        row['position_basis'] = 'construction_site'
        row['position'] = assignment.position
        return
    # This coordinate is deliberately not the centre or a legal click target.
    row['gathering'] = assignment.kind
    row['position_basis'] = 'gathering_site'
    row['position'] = assignment.position


def attach_own_assignments(assignments, by_identity, types, eligibility, *, observations=None):
    """Attach counts only to depots in the same complete owned roster."""
    if assignments is None:
        return None
    unknown = {'mineral':0, 'gas':0}
    depots = {}
    for identity, item in assignments.items():
        if item.kind == 'depot':
            if types.get(identity) not in DEPOTS:
                raise HarvestChanged()
            if observations is not None:
                by_identity[identity]['gatherers'] = observations[identity]
            else:
                depots[identity] = by_identity[identity]['gatherers'] = {'mineral':0, 'gas':0}
    for identity, item in assignments.items():
        if item.kind == 'depot':
            continue
        if types.get(identity) not in WORKERS:
            raise HarvestChanged()
        row = by_identity[identity]
        if row.get('position_basis') == 'carrier':
            raise HarvestChanged()
        mark_gatherer(row, item)
        eligibility[row['entity_token']] = False
        if item.kind in ('constructing', 'repairing'):
            if types[identity] != 7:
                raise HarvestChanged()
            if item.kind == 'constructing':
                site = by_identity.get(item.depot)
                if site is None or site is row or 'builder' in site or site.get('position') != item.position:
                    raise HarvestChanged()
                site['builder'] = row['entity_token']
                row['construction_target'] = site['entity_token']
        elif observations is None:
            depots.get(item.depot, unknown)[item.kind] += 1
    return unknown if observations is None else None
