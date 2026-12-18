"""Read minimap pixels from an authorized, current game frame supplied by the host."""

from __future__ import annotations

import base64

from .png import encode_rgb_png


LOGICAL_WIDTH, LOGICAL_HEIGHT = 640, 480
# The native minimap geometry publishes a logical HUD rectangle of at most 128².
MAX_SIDE = 128
# Disjoint displayed regions cannot outnumber their pixels.
MAX_MARKERS = MAX_SIDE * MAX_SIDE
GRID_CELL = 4


def _unavailable(reason):
    return {"status": "unavailable", "reason": reason}


def _map_rect(geometry):
    if not isinstance(geometry, dict) or geometry.get("status") != "available":
        return None
    rect = geometry.get("map_image")
    if not isinstance(rect, dict):
        return None
    values = tuple(rect.get(key) for key in ("left", "top", "width", "height"))
    if any(type(v) is not int for v in values):
        return None
    left, top, width, height = values
    if (left < 0 or top < 0 or not 1 <= width <= MAX_SIDE or not 1 <= height <= MAX_SIDE
            or left + width > LOGICAL_WIDTH or top + height > LOGICAL_HEIGHT):
        return None
    return values


def _world_scale(geometry, width, height):
    world = geometry.get("world_pixels")
    if not isinstance(world, dict):
        return None
    world_w, world_h = world.get("width_px"), world.get("height_px")
    if type(world_w) is not int or type(world_h) is not int:
        return None
    scale, remainder = divmod(world_w, width)
    if remainder or not 1 <= scale <= 64 or height * scale != world_h:
        return None
    return scale


def _pixel_colors(rgb):
    return list(zip(rgb[0::3], rgb[1::3], rgb[2::3]))


def _near_black(color):
    return max(color) <= 8


def _marker_color(color):
    # Summarize salient colored and light neutral glyphs. Less salient terrain
    # and marks, including dark teammate colors, remain intact in the raster.
    light, dark = max(color), min(color)
    return (light >= 80 and light - dark >= 64) or dark >= 176


def _display_grid(colors, width, height):
    rows = []
    for top in range(0, height, GRID_CELL):
        row = []
        for left in range(0, width, GRID_CELL):
            patch = [colors[y * width + x]
                     for y in range(top, min(top + GRID_CELL, height))
                     for x in range(left, min(left + GRID_CELL, width))]
            if all(map(_near_black, patch)):
                row.append(".")
            elif any(map(_near_black, patch)):
                row.append("+")
            else:
                row.append("#")
        rows.append("".join(row))
    return {"cell_size_px": GRID_CELL, "rows": rows,
            "legend": {".": "dark_display", "+": "mixed_dark_and_drawn", "#": "drawn_display"}}


def _patches(colors, width, height):
    visited = bytearray(len(colors))
    for start, color in enumerate(colors):
        if visited[start] or _near_black(color):
            continue
        pending = [start]
        visited[start] = 1
        points = []
        while pending:
            p = pending.pop()
            x, y = p % width, p // width
            points.append((x, y))
            for nx, ny in ((x - 1, y), (x + 1, y), (x, y - 1), (x, y + 1)):
                if 0 <= nx < width and 0 <= ny < height:
                    i = ny * width + nx
                    if not visited[i] and colors[i] == color:
                        visited[i] = 1
                        pending.append(i)
        yield color, points


def _rect(left, top, right, bottom):
    return {"left": left, "top": top, "right": right, "bottom": bottom}


def _rgb_tuple(value):
    if (isinstance(value, (list, tuple)) and len(value) == 3
            and all(type(channel) is int and 0 <= channel <= 255 for channel in value)):
        return tuple(value)
    return None


def _marker_palette(player_colors):
    if not isinstance(player_colors, dict) or player_colors.get("status") != "observed":
        return None
    rows = player_colors.get("slots")
    overrides = player_colors.get("display_overrides")
    if not isinstance(rows, list) or len(rows) != 12 or not isinstance(overrides, dict):
        return None
    colors = set()
    for slot, row in enumerate(rows, 1):
        if (not isinstance(row, dict) or type(row.get("player_slot")) is not int
                or row["player_slot"] != slot):
            return None
        color = _rgb_tuple(row.get("minimap_rgb"))
        if color is None:
            return None
        colors.add(color)
        if "remembered_minimap_rgb" in row:
            remembered = _rgb_tuple(row["remembered_minimap_rgb"])
            if remembered is None:
                return None
            colors.add(remembered)
    for role in ("own_units", "resources", "camera_outline", "own_attack_alert"):
        if role not in overrides and role == "own_attack_alert":
            continue
        color = _rgb_tuple(overrides.get(role))
        if color is None:
            return None
        colors.add(color)
    return colors


def _markers(colors, width, height, left, top, scale, palette, camera=None):
    candidates = []
    for color, points in _patches(colors, width, height):
        xs, ys = zip(*points)
        x0, y0, x1, y1 = min(xs), min(ys), max(xs) + 1, max(ys) + 1
        if camera and (x1 * scale <= camera["x"] or y1 * scale <= camera["y"]
                       or x0 * scale >= camera["x"] + camera["width"]
                       or y0 * scale >= camera["y"] + camera["height"]):
            continue
        salient = _marker_color(color)
        compact = x1 - x0 <= 8 and y1 - y0 <= 8
        known_color = palette is not None and color in palette
        if not salient and not known_color and not compact:
            continue
        # The player's camera outline is a hollow, usually white rectangle.
        if (min(color) >= 176 and x1 - x0 >= 8 and y1 - y0 >= 6
                and all(x in (x0, x1 - 1) or y in (y0, y1 - 1) for x, y in points)):
            continue
        cx, cy = (x0 + x1) // 2, (y0 + y1) // 2
        x, y = min(points, key=lambda pt: ((pt[0] - cx) ** 2 + (pt[1] - cy) ** 2,
                                          pt[1], pt[0]))
        # Count visible dark pixels around the mark to identify isolated marks.
        ring = [colors[yy * width + xx]
                for yy in range(max(0, y0 - 2), min(height, y1 + 2))
                for xx in range(max(0, x0 - 2), min(width, x1 + 2))
                if not (x0 <= xx < x1 and y0 <= yy < y1)]
        dark_ring = sum(map(_near_black, ring))
        # A dim glyph or an isolated patch of rendered fog can also stand out
        # against black shroud. Keep its location without calling it a unit.
        if not salient and not known_color and (not ring or 4 * dark_ring < 3 * len(ring)
                                                or any(map(_marker_color, ring))):
            continue
        marker = {"pixel": {"x": left + x, "y": top + y}, "rgb": list(color),
                  "appearance": ("contrast_region" if salient else
                                 "palette_color_region" if known_color else "isolated_dim_region"),
                  "pixel_bounds": _rect(left + x0, top + y0, left + x1, top + y1),
                  "world_bounds": _rect(scale * x0, scale * y0, scale * x1, scale * y1)
                  if scale else None, "pixel_count": len(points),
                  "surrounding_pixels": len(ring), "surrounding_dark_pixels": dark_ring}
        candidates.append((dark_ring / max(1, len(ring)), len(points), marker))
    candidates.sort(key=lambda p: (-p[0], -p[1], p[2]["pixel"]["y"], p[2]["pixel"]["x"]))
    return [p[2] for p in candidates]


def extract_minimap_display(rgb, width, height, geometry):
    """Decode only pixels inside this observation's logical minimap rectangle.

    Pixel coordinates are absolute logical screen pixels. Bounds include left/top
    and exclude right/bottom. Markers are candidate color regions, not entities.
    """
    return _extract_display(rgb, width, height, geometry)


def _extract_display(rgb, width, height, geometry, camera=None):
    rect = _map_rect(geometry)
    if rect is None:
        return _unavailable("minimap_geometry_unavailable")
    if (type(width) is not int or type(height) is not int or width != LOGICAL_WIDTH or height != LOGICAL_HEIGHT
            or not isinstance(rgb, (bytes, bytearray))
            or len(rgb) != LOGICAL_WIDTH * LOGICAL_HEIGHT * 3):
        return _unavailable("logical_frame_unavailable")
    left, top, map_w, map_h = rect
    stride = LOGICAL_WIDTH * 3
    pixels = b"".join(rgb[y * stride + left * 3:y * stride + (left + map_w) * 3]
                      for y in range(top, top + map_h))
    colors = _pixel_colors(pixels)
    scale = _world_scale(geometry, map_w, map_h)
    if camera and scale is None:
        return _unavailable("minimap_world_scale_unavailable")
    player_colors = geometry.get("player_colors")
    palette = _marker_palette(player_colors)
    markers = _markers(colors, map_w, map_h, left, top, scale, palette, camera)
    result = {"status": "observed", "source": "player_visible_minimap",
            "coordinate_space": "screen_integer_pixels",
            "map_image": {"left": left, "top": top, "width": map_w, "height": map_h},
            "world_pixels": {"width_px": map_w * scale, "height_px": map_h * scale} if scale else None,
            "markers": markers, "marker_count": len(markers), "markers_truncated": False}
    if camera:
        return result
    result["display_grid"] = _display_grid(colors, map_w, map_h)
    png = encode_rgb_png(map_w, map_h, pixels)
    result["raster"] = {"width": map_w, "height": map_h, "encoding": "png_base64",
                        "data": base64.b64encode(png).decode("ascii")}
    if palette is not None:
        result["player_colors"] = player_colors
    elif player_colors is not None:
        unavailable = _unavailable("current_player_colors_unavailable")
        if isinstance(player_colors, dict) and player_colors.get("status") == "unavailable":
            unavailable = _unavailable(player_colors.get("reason", unavailable["reason"]))
        result["player_colors"] = unavailable
    return result


def read_minimap_display(target, geometry, *, capture=None, viewport=None,
                         confirm_player_colors=None):
    """Sample the exact game through the host's synchronous capture callback.

    The host verifies authorization, process identity and the foreground game
    before and after copying fresh pixels. On success the callback returns a
    dictionary with status='captured', width=640, height=480 and packed RGB bytes.
    It can also return a failure dictionary with a reason. Saved frames are
    outside this contract. When supplied, confirm_player_colors returns the
    game's corresponding color table immediately after capture. A table change
    makes the legend unavailable while leaving the captured pixels available.
    """
    return _read_display(target, geometry, capture, viewport, confirm_player_colors)


def read_viewport_candidates(target, geometry, *, capture=None, viewport=None,
                             confirm_player_colors=None):
    """Read only the operator's structured viewport clues from one authorized frame.

    The viewport must include a camera and a confirm_current callback. Capture has
    the same contract as read_minimap_display. This query encodes no images and
    does not update stored appearances.
    """
    from .fog_appearance import _camera_for_frame, _current
    if not isinstance(viewport, dict):
        return _unavailable("viewport_geometry_unavailable")
    camera = _camera_for_frame(viewport, LOGICAL_WIDTH, LOGICAL_HEIGHT)
    if camera is None:
        return _unavailable("viewport_geometry_unavailable")
    camera = dict(camera)
    confirm = viewport.get("confirm_current")
    if not callable(confirm) or not _current(confirm):
        return _unavailable("viewport_changed_during_read")
    return _read_display(target, geometry, capture, viewport, confirm_player_colors, camera)


def _read_display(target, geometry, capture, viewport, confirm_player_colors, camera=None):
    if _map_rect(geometry) is None:
        return _unavailable("minimap_geometry_unavailable")
    if not callable(capture):
        return _unavailable("game_frame_provider_required")
    try:
        frame = capture(target)
    except (OSError, ValueError, RuntimeError):
        return _unavailable("game_frame_unavailable")
    if not isinstance(frame, dict) or frame.get("status") != "captured":
        reason = frame.get("reason") if isinstance(frame, dict) else None
        return _unavailable(reason or "game_frame_unavailable")
    player_colors = geometry.get("player_colors")
    if callable(confirm_player_colors) and _marker_palette(player_colors) is not None:
        try:
            after = confirm_player_colors()
        except (OSError, ValueError, RuntimeError):
            after = None
        if after != player_colors:
            geometry = {
                **geometry,
                "player_colors": _unavailable("player_colors_changed_during_capture"),
            }
    result = _extract_display(frame.get("rgb"), frame.get("width"), frame.get("height"), geometry, camera)
    if isinstance(viewport, dict) and result["status"] == "observed":
        if camera:
            from .fog_appearance import _inspect_candidates
            if viewport.get("camera") != camera:
                return _unavailable("viewport_changed_during_read")
            return _inspect_candidates(frame["rgb"], frame["width"], camera, result, viewport)
        from .fog_appearance import inspect_viewport
        observed = inspect_viewport(frame["rgb"], frame["width"], frame["height"], result, viewport)
        if observed.get("reason") == "viewport_changed_during_read":
            return _unavailable("viewport_changed_during_read")
        result["viewport_appearance"] = observed
    return result
