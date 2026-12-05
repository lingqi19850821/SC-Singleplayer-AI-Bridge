"""Render a bounded grid of building top-left positions for the action receipt."""
from base64 import b64encode

from .png import encode_rgb_png


def placement_raster(grid):
    rows = grid['grid']
    columns, height = grid['columns'], grid['rows']
    if (not 1 <= columns <= 21 or not 1 <= height <= 14 or len(rows) != height
            or any(len(row) != columns for row in rows)):
        raise ValueError('invalid placement grid dimensions')
    colors = {'G': bytes((36, 174, 89)), 'R': bytes((195, 57, 56)),
              'F': bytes((224, 174, 60))}
    # A fine border keeps adjacent same-color starts individually countable.
    edge = bytes((48, 51, 53))
    cell = 12
    width_px, height_px = columns * cell, height * cell
    rgb = bytearray()
    for row in rows:
        stripe = b''.join(edge + colors[key] * (cell - 1) for key in row)
        rgb.extend(edge * width_px + stripe * (cell - 1))
    data = encode_rgb_png(width_px, height_px, bytes(rgb))
    return {'encoding': 'png_base64', 'width': width_px, 'height': height_px,
            'data': b64encode(data).decode('ascii')}
