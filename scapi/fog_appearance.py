"""Compare current viewport pixels with building appearances learned in legal sight."""

from __future__ import annotations

import base64
import math
import sqlite3
import threading

from .png import encode_rgb_png


# The center lies inside the visible sprite of many buildings. A small signature
# deliberately leaves uncertain, clipped, animated or occluded appearances unnamed.
_RADIUS = 24
_STEP = 3
_FEATURE_SIZE = (2 * _RADIUS // _STEP) ** 2
_MAX_TEMPLATES = 512
_MAX_LEARN = 24


class FogAppearanceStore:
    """Per-profile, scoped storage for sampled texture only. No frame or world position."""

    def __init__(self, path, scope="default"):
        self.scope = scope
        self._lock = threading.RLock()
        self._db = sqlite3.connect(path, timeout=1.0, check_same_thread=False)
        with self._db:
            self._db.execute("""CREATE TABLE IF NOT EXISTS fog_texture_v1 (
                scope TEXT, sprite TEXT, name TEXT, feature BLOB NOT NULL,
                PRIMARY KEY (scope,sprite,name))""")

    def samples(self):
        with self._lock:
            rows = self._db.execute(
                "SELECT sprite,name,feature FROM fog_texture_v1 WHERE scope=? LIMIT ?",
                (self.scope, _MAX_TEMPLATES + 1)).fetchall()
        if len(rows) > _MAX_TEMPLATES:
            return []
        return [(sprite, name, feature) for sprite, name, feature in rows
                if isinstance(feature, bytes) and len(feature) == _FEATURE_SIZE]

    def remember(self, samples):
        if not samples:
            return []
        persisted = set()
        with self._lock, self._db:
            # Keep one actual visual per legitimately named appearance. Repeated queries add no rows.
            for sprite, name, feature in samples:
                self._db.execute("""INSERT OR IGNORE INTO fog_texture_v1(scope,sprite,name,feature)
                    SELECT ?,?,?,? WHERE (SELECT count(*) FROM fog_texture_v1 WHERE scope=?) < ?""",
                    (self.scope, sprite, name, feature, self.scope, _MAX_TEMPLATES))
                if self._db.execute("SELECT 1 FROM fog_texture_v1 WHERE scope=? AND sprite=? AND name=?",
                                    (self.scope, sprite, name)).fetchone():
                    persisted.add((sprite, name))
        return sorted(persisted)

    def close(self):
        with self._lock:
            self._db.close()


def _point(value):
    if isinstance(value, dict) and all(type(value.get(k)) is int for k in ("x", "y")):
        return value["x"], value["y"]
    return None


def _features(rgb, width, camera, pos):
    x, y = pos[0] - camera["x"], pos[1] - camera["y"]
    # Avoid the top counters and bottom HUD, even when the camera rectangle continues behind them.
    if not (_RADIUS <= x <= camera["width"] - _RADIUS
            and 20 + _RADIUS <= y <= min(316, camera["height"]) - _RADIUS):
        return None
    data = bytearray()
    for y0 in (-_RADIUS, 0):
        for x0 in (-_RADIUS, 0):
            for dy in range(y0, y0 + _RADIUS, _STEP):
                i = ((y + dy) * width + x + x0) * 3
                for _ in range(0, _RADIUS, _STEP):
                    data.append((3 * rgb[i] + 6 * rgb[i + 1] + rgb[i + 2]) // 10)
                    i += 3 * _STEP
    # Every quadrant needs visible detail; flat ground, black shroud or a colored dot is not a template.
    for i in range(0, _FEATURE_SIZE, 64):
        part = data[i:i + 64]
        if len(part) * sum(v * v for v in part) - sum(part) ** 2 < (8 * len(part)) ** 2:
            return None
    return bytes(data)


def _fingerprint(f):
    # Cheap shortlist before the texture comparison. Each bit measures relative
    # brightness rather than palette identity or tile/owner color.
    bits = 0
    for i in range(0, len(f), 4):
        bits = (bits << 1) | (f[i] > f[i + 3])
    return bits


def _correlation(a, b):
    n = len(a)
    sa, sb = sum(a), sum(b)
    va = n * sum(x * x for x in a) - sa * sa
    vb = n * sum(y * y for y in b) - sb * sb
    if va <= 0 or vb <= 0:
        return 0.0
    return (n * sum(x * y for x, y in zip(a, b)) - sa * sb) / math.sqrt(va * vb)


def _similarity(sample, other):
    overall = _correlation(sample, other)
    if overall < 0.9:
        return 0.0
    if any(_correlation(sample[i:i + 64], other[i:i + 64]) < 0.84
           for i in range(0, _FEATURE_SIZE, 64)):
        return 0.0
    return overall


def _allowed(viewport, sprite, name):
    lookup = viewport.get("name_for_appearance")
    if callable(lookup):
        valid = lookup(sprite)
        return name == valid if isinstance(valid, str) else name in (valid or ())
    return name in (viewport.get("allowed_names") or ())


def _match_region(rgb, width, camera, positions, samples, viewport, cells):
    scores = {}
    for pos in positions:
        if _terrain_at(cells, pos) != "explored_fog":
            continue
        features = _features(rgb, width, camera, pos)
        if features is None:
            continue
        signature = _fingerprint(features)
        shortlist = [(sprite, name, old) for sprite, name, old, encoded in samples
                     if (signature ^ encoded).bit_count() <= 12]
        if len(shortlist) > 16:
            # Too many similar observations to disambiguate within this query.
            # The current image is still returned for inspection.
            return None
        for sprite, name, old in shortlist:
            score = _similarity(old, features)
            if score and score > scores.get(name, (0.0,))[0]:
                scores[name] = (score, sprite, pos)
    order = sorted(scores, key=lambda name: -scores[name][0])
    if not order:
        return None
    name = order[0]
    score, sprite, pos = scores[name]
    if len(order) > 1 and score - scores[order[1]][0] < 0.04:
        return None
    if not _allowed(viewport, sprite, name):
        return None
    return ({"name": name, "learned_appearance_token": sprite,
             "source": "current_rendered_texture_match"}, pos)


def _sample_points(center, candidate, minimap, cells):
    yield center
    if candidate["position_source"] != "minimap_region":
        return
    world = minimap.get("world_pixels") or {}
    size = (minimap.get("map_image") or {}).get("width", 0)
    if not size or not world.get("width_px"):
        return
    # A position projected from a minimap cell is quantised. Check a bounded
    # lattice around the displayed cell, without looking up any game entity.
    scale = world["width_px"] // size
    offsets = {0, scale // 4, - (scale // 4), scale // 2, - (scale // 2)}
    bounds = candidate["visible_bounds"]
    seen = {center}
    for dx in sorted(offsets):
        for dy in sorted(offsets):
            x, y = center[0] + dx, center[1] + dy
            if ((dx or dy) and bounds["left"] <= x < bounds["right"]
                    and bounds["top"] <= y < bounds["bottom"]):
                seen.add((x, y))
                yield x, y
    # A color patch can straddle shroud or be clipped by the camera. Also
    # sample the explored part of every intersecting tile, even if the marker
    # center and its quantisation lattice are entirely in unknown terrain.
    for ty in range(bounds["top"] // 32 * 32, bounds["bottom"], 32):
        for tx in range(bounds["left"] // 32 * 32, bounds["right"], 32):
            if cells.get((tx, ty)) != "explored_fog":
                continue
            point = ((max(tx, bounds["left"]) + min(tx + 32, bounds["right"])) // 2,
                     (max(ty, bounds["top"]) + min(ty + 32, bounds["bottom"])) // 2)
            if point not in seen:
                yield point


def _terrain_at(cells, p):
    return cells.get((p[0] // 32 * 32, p[1] // 32 * 32), "unknown")


def _legal_terrain(viewport):
    cells = {}
    for cell in viewport.get("terrain_cells") or ():
        point = _point(cell)
        if point is None or cell.get("explored") is not True:
            continue
        visible = cell.get("currently_visible")
        if type(visible) is bool:
            cells[point] = "currently_visible" if visible else "explored_fog"
    return cells


def _on_screen(camera, pos):
    return (camera["x"] <= pos[0] < camera["x"] + camera["width"]
            and camera["y"] <= pos[1] < camera["y"] + camera["height"])


def _camera_for_frame(viewport, frame_width, frame_height):
    camera = viewport.get("camera")
    if (_point(camera) is None or any(type(camera.get(k)) is not int for k in ("width", "height"))
            or not 1 <= camera["width"] <= frame_width or not 1 <= camera["height"] <= min(376, frame_height)):
        return None
    return camera


def _visible_samples(rgb, frame_width, camera, cells, viewport):
    learned = {}
    for row in viewport.get("visible_buildings") or ():
        if not isinstance(row, dict):
            continue
        pos, name, sprite = _point(row.get("position")), row.get("name"), row.get("appearance_token")
        if (pos is None or not isinstance(sprite, str) or not 1 <= len(sprite) <= 128
                or not isinstance(name, str) or not 1 <= len(name) <= 256
                or (sprite, name) in learned or not _allowed(viewport, sprite, name)
                or _terrain_at(cells, pos) != "currently_visible"):
            continue
        texture = _features(rgb, frame_width, camera, pos)
        if texture is not None:
            learned[sprite, name] = texture
        if len(learned) >= _MAX_LEARN:
            break
    return [(sprite, name, feature) for (sprite, name), feature in learned.items()]


def _current(confirm):
    try:
        return confirm() is True
    except (OSError, ValueError, RuntimeError):
        return False


def learn_visible_buildings(rgb, frame_width, frame_height, viewport):
    """Learn new named sightings from one confirmed frame, with no image encoding or matching."""
    if (type(frame_width) is not int or type(frame_height) is not int
            or (frame_width, frame_height) != (640, 480) or not isinstance(rgb, (bytes, bytearray))):
        return []
    if len(rgb) != frame_width * frame_height * 3 or not isinstance(viewport, dict):
        return []
    camera = _camera_for_frame(viewport, frame_width, frame_height)
    confirm, store = viewport.get("confirm_current"), viewport.get("appearance_store")
    if camera is None or not callable(confirm) or store is None:
        return []
    samples = _visible_samples(rgb, frame_width, camera, _legal_terrain(viewport), viewport)
    if not samples or not _current(confirm):
        return []
    try:
        return store.remember(samples)
    except sqlite3.Error:
        return []


def _candidate_points(markers, remembered, camera):
    positions = []
    for row in remembered:
        point = _point(row.get("last_seen_position")) if isinstance(row, dict) else None
        if point is not None and _on_screen(camera, point):
            positions.append(point)
    represented = set()
    for row in markers:
        bounds = row.get("world_bounds")
        if not bounds:
            continue
        left = max(camera["x"], bounds["left"])
        top = max(camera["y"], bounds["top"])
        right = min(camera["x"] + camera["width"], bounds["right"])
        bottom = min(camera["y"] + camera["height"], bounds["bottom"])
        if left >= right or top >= bottom:
            continue
        visible = {"left": left, "top": top, "right": right, "bottom": bottom}
        nearby = [p for p in positions if left <= p[0] < right and top <= p[1] < bottom]
        cx = (bounds["left"] + bounds["right"]) // 2
        cy = (bounds["top"] + bounds["bottom"]) // 2
        center = (cx, cy)
        if not _on_screen(camera, center):
            center = ((left + right) // 2, (top + bottom) // 2)
        # Separate legally remembered points sharing a displayed region. A collapsed
        # minimap color blob gives no warrant for choosing a single building identity.
        for p in (nearby or [center]):
            if nearby:
                represented.add(p)
            yield p, {"pixel": row["pixel"], "world_bounds": bounds, "visible_bounds": visible,
                      "position_source": "last_seen_building" if nearby else "minimap_region"}
    for p in positions:
        if p not in represented:
            represented.add(p)
            yield p, {"position_source": "last_seen_building"}


def inspect_viewport(rgb, frame_width, frame_height, minimap, viewport):
    """Build current display evidence. Optional names require a fresh camera confirmation."""
    camera = _camera_for_frame(viewport, frame_width, frame_height)
    if camera is None:
        return {"status": "unavailable", "reason": "viewport_geometry_unavailable"}
    width, height = camera["width"], camera["height"]
    pixels = b"".join(rgb[y * frame_width * 3:(y * frame_width + width) * 3] for y in range(height))
    raster = {"width": width, "height": height, "encoding": "png_base64",
              "data": base64.b64encode(encode_rgb_png(width, height, pixels)).decode("ascii")}
    result = _inspect_candidates(rgb, frame_width, camera, minimap, viewport, learn=True)
    if result["status"] == "observed":
        result["raster"] = raster
    return result


def _inspect_candidates(rgb, frame_width, camera, minimap, viewport, *, learn=False):
    cells = _legal_terrain(viewport)
    store = viewport.get("appearance_store")
    confirm = viewport.get("confirm_current")
    samples = []
    store_status = "available" if store is not None else "unavailable"
    if store is not None and callable(confirm):
        try:
            samples = [(s, n, f, _fingerprint(f)) for s, n, f in store.samples()]
        except sqlite3.Error:
            store_status = "unavailable"

    learned = (_visible_samples(rgb, frame_width, camera, cells, viewport)
               if learn and store is not None and callable(confirm) else [])

    points = _candidate_points(minimap["markers"], viewport.get("remembered_buildings") or (), camera)
    candidates = []
    for pos, candidate in points:
        candidate["screen_position"] = {"x": pos[0] - camera["x"], "y": pos[1] - camera["y"]}
        candidate["world_position"] = {"x": pos[0], "y": pos[1]}
        candidate["terrain_observation"] = _terrain_at(cells, pos)
        candidate["type_status"] = "unknown"
        if samples and candidate["terrain_observation"] != "currently_visible":
            match = _match_region(rgb, frame_width, camera, _sample_points(pos, candidate, minimap, cells),
                                  samples, viewport, cells)
            if match:
                candidate["type_status"] = "visual_match"
                candidate["visual_match"], (wx, wy) = match
                candidate["matched_screen_position"] = {"x": wx - camera["x"], "y": wy - camera["y"]}
        candidates.append(candidate)

    if callable(confirm):
        if not _current(confirm) or viewport.get("camera") != camera:
            return {"status": "unavailable", "reason": "viewport_changed_during_read"}
        if store is not None and store_status == "available" and learned:
            try:
                store.remember(learned)
            except sqlite3.Error:
                store_status = "unavailable"
    return {"status": "observed", "camera": dict(camera), "source": "player_visible_viewport",
            "candidates": candidates, "candidate_count": len(candidates),
            "candidates_truncated": False, "appearance_store_status": store_status}
