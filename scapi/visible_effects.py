"""Read current rendered spell bounds from the same observe-view response."""

import ctypes as C
import struct

from tools.stage2_readprobe import ProbeError
from tools.stage3_client import dll_export_rva


_HEADER = struct.Struct('<6I')
_ROW = struct.Struct('<5I')
_CAPACITY = 2500  # 1.05 sprite pool, one primary image per sprite
_KINDS = {1: 'dark_swarm', 2: 'psionic_storm'}


class EffectsChanged(ValueError):
    """No coherent visibility snapshot is available for this request."""


def bind_visible_effects(client, base, image_size):
    """ABI 27 DLLs without this separate export keep their original view."""
    client.visible_effects_address = None
    table = C.c_ubyte * (_HEADER.size + _CAPACITY * _ROW.size)
    try:
        offset = dll_export_rva('SCAPI_VisibleEffectsV1', client.dll_path, table)
    except ValueError as exc:
        if str(exc) == 'missing mailbox export':
            return
        raise
    if offset + C.sizeof(table) > image_size:
        raise ValueError('visible effect table outside DLL')
    client.visible_effects_address = base + offset


def read_visible_effects(client, state):
    """None = unsupported. A valid empty list replaces all former areas."""
    address = getattr(client, 'visible_effects_address', None)
    if address is None:
        return None
    try:
        raw = client.reader.read(address, _HEADER.size)
        magic, epoch, serial, x, y, count = _HEADER.unpack(raw)
        if (magic != 0x31454653 or epoch != state['epoch'] or state['operation'] != 15
                or serial != state['serial'] or serial != state['completed_serial']
                or serial != state['view_serial'] or x != state['camera_x'] or y != state['camera_y']
                or count > _CAPACITY):
            raise EffectsChanged()
        data = client.reader.read(address + _HEADER.size, count * _ROW.size) if count else b''
        if len(data) != count * _ROW.size or raw != client.reader.read(address, _HEADER.size):
            raise EffectsChanged()
        width = state['width_tiles'] * 32 - state['camera_max_x']
        height = state['height_tiles'] * 32 - state['camera_max_y']
        if not (0 < width <= 640 and 0 < height <= 400
                and x <= state['camera_max_x'] and y <= state['camera_max_y']):
            raise EffectsChanged()
        areas = []
        for kind, left, top, right, bottom in _ROW.iter_unpack(data):
            if (kind not in _KINDS or not x <= left <= right < x + width
                    or not y <= top <= bottom < y + height):
                raise EffectsChanged()
            areas.append({'kind': _KINDS[kind], 'visible_bounds_px': {
                'left': left, 'top': top, 'right': right, 'bottom': bottom}})
        return areas
    except (OSError, ProbeError, struct.error) as exc:
        raise EffectsChanged() from exc
