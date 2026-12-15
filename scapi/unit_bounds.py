"""Pixel extents for rows already accepted by the visible or owned-unit gate."""

import struct

from tools.stage2_readprobe import ProbeError


class UnitBounds:
    """Read only the types in this observation, before the final epoch checks."""

    def __init__(self, client, state):
        self.reader = client.reader
        self.base = state.get('game_base')
        self.rows = {}

    def for_kind(self, kind):
        if (type(kind) is not int or not 0 <= kind < 228 or
                type(self.base) is not int or not 0 < self.base <= 0xffffffff):
            return None
        address = self.base + (0x6af898 - 0x400000) + kind*8
        if address + 8 > 0x100000000:
            return None
        if kind not in self.rows:
            # Same 1.05 rectangle and signed edge order used by the native
            # visible anchor and placement checks. Never read a size class.
            try:
                data = self.reader.read(address, 8)
                edges = struct.unpack('<4h', data)
                self.rows[kind] = edges if min(edges) >= 0 else None
            except (ProbeError, OSError, struct.error):
                # Missing geometry must not invalidate otherwise lawful rows.
                self.rows[kind] = None
        edges = self.rows[kind]
        return list(edges) if edges is not None else None
