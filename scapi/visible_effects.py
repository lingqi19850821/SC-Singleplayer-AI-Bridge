"""Read current spell bounds and ground artwork from one observe-view response."""

import ctypes as C
import struct

from tools.stage2_readprobe import ProbeError
from tools.stage3_client import dll_export_rva


_HEADER = struct.Struct('<6I')
_ROW = struct.Struct('<5I')
_REMAINS_ROW = struct.Struct('<3I')
_CAPACITY = 2500  # 1.05 sprite pool, one primary image per sprite
_KINDS = {1: 'dark_swarm', 2: 'psionic_storm', 3: 'recall'}
_REMAINS = {
    1: 'broodling', 2: 'defiler', 3: 'drone', 4: 'egg', 5: 'hydralisk',
    6: 'larva', 7: 'ultralisk', 8: 'zergling', 9: 'dragoon', 10: 'ghost_like',
    11: 'humanoid', 12: 'lurker', 13: 'medic',
    14: 'small_building_rubble', 15: 'large_building_rubble',
}


class EffectsChanged(ValueError):
    """No coherent visibility snapshot is available for this request."""


def _table_address(client, base, image_size, export, row, label):
    table = C.c_ubyte * (_HEADER.size + _CAPACITY * row.size)
    try:
        offset = dll_export_rva(export, client.dll_path, table)
    except ValueError as exc:
        if str(exc) == 'missing mailbox export':
            return None
        raise
    if offset + C.sizeof(table) > image_size:
        raise ValueError(f'{label} table outside DLL')
    return base + offset


def bind_visible_effects(client, base, image_size):
    """ABI 27 DLLs can lack either optional export."""
    client.visible_effects_address = client.ground_remains_address = None
    client.visible_effects_address = _table_address(
        client, base, image_size, 'SCAPI_VisibleEffectsV1', _ROW, 'visible effect')
    client.ground_remains_address = _table_address(
        client, base, image_size, 'SCAPI_GroundRemainsV1', _REMAINS_ROW, 'ground remains')


def _read_table(client, state, address, expected_magic, row):
    try:
        raw = client.reader.read(address, _HEADER.size)
        magic, epoch, serial, x, y, count = _HEADER.unpack(raw)
        if (magic != expected_magic or epoch != state['epoch'] or state['operation'] != 15
                or serial != state['serial'] or serial != state['completed_serial']
                or serial != state['view_serial'] or x != state['camera_x'] or y != state['camera_y']
                or count > _CAPACITY):
            raise EffectsChanged()
        data = client.reader.read(address + _HEADER.size, count * row.size) if count else b''
        if len(data) != count * row.size or raw != client.reader.read(address, _HEADER.size):
            raise EffectsChanged()
        width = state['width_tiles'] * 32 - state['camera_max_x']
        height = state['height_tiles'] * 32 - state['camera_max_y']
        if not (0 < width <= 640 and 0 < height <= 400
                and x <= state['camera_max_x'] and y <= state['camera_max_y']):
            raise EffectsChanged()
        return row.iter_unpack(data), x, y, x + width, y + height
    except (OSError, ProbeError, struct.error) as exc:
        raise EffectsChanged() from exc


def read_visible_effects(client, state):
    """None = unsupported. A valid empty list replaces all former areas."""
    address = getattr(client, 'visible_effects_address', None)
    if address is None:
        return None
    rows, x, y, end_x, end_y = _read_table(client, state, address, 0x31454653, _ROW)
    areas = []
    for kind, left, top, right, bottom in rows:
        if (kind not in _KINDS or not x <= left <= right < end_x
                or not y <= top <= bottom < end_y):
            raise EffectsChanged()
        areas.append({'kind': _KINDS[kind], 'visible_bounds_px': {
            'left': left, 'top': top, 'right': right, 'bottom': bottom}})
    return areas


def read_ground_remains(client, state):
    """Current visible appearances only. Preserve coincident sprites, not draw order."""
    address = getattr(client, 'ground_remains_address', None)
    if address is None:
        return None
    rows, x, y, end_x, end_y = _read_table(client, state, address, 0x31524753, _REMAINS_ROW)
    remains = []
    for kind, px, py in rows:
        if kind not in _REMAINS or not x <= px < end_x or not y <= py < end_y:
            raise EffectsChanged()
        remains.append({'kind': _REMAINS[kind], 'x': px, 'y': py})
    remains.sort(key=lambda item: (item['y'], item['x'], item['kind']))
    return remains
