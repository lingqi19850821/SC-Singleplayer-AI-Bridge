"""Informational world-pixel envelopes from lawful resource and owned-unit censuses."""

from collections import defaultdict


def _scope(api, state):
    return (getattr(api, '_pid', None), getattr(api, '_creation', None),
            getattr(api._client, 'address', None), api._epoch,
            state.get('tile_pointer'), state['width_tiles'], state['height_tiles'])


def _hull(points):
    """Monotone chain with a stable first vertex and no repeated closing point."""
    points = sorted(set(points))

    def half(sequence):
        chain = []
        for x, y in sequence:
            while len(chain) >= 2:
                ax, ay = chain[-2]
                bx, by = chain[-1]
                if (bx-ax)*(y-ay) > (by-ay)*(x-ax):
                    break
                chain.pop()
            chain.append((x, y))
        return chain[:-1]

    return half(points) + half(reversed(points))


def _mineral_groups(fields):
    """Connect touching footprints, including diagonal corners. Never bridge remote fields."""
    parent = {pos: pos for pos in fields}

    def root(pos):
        while pos != parent[pos]:
            parent[pos] = parent[parent[pos]]
            pos = parent[pos]
        return pos

    active = []
    for pos, (left, top, right, bottom) in sorted(fields.items(), key=lambda item: item[1]):
        active = [(x, y1, y2, p) for x, y1, y2, p in active if x >= left]
        for _, y1, y2, other in active:
            if y1 <= bottom and top <= y2:
                parent[root(other)] = root(pos)
        active.append((right, top, bottom, pos))

    corners = defaultdict(list)
    for pos, (l, t, r, b) in fields.items():
        corners[root(pos)].extend(((l, t), (l, b), (r, t), (r, b)))
    outlines = {key: tuple(_hull(points)) for key, points in corners.items()}
    return {pos: outlines[root(pos)] for pos in fields}


def observed_sites(api, state, sites):
    """Copy geometry only. The caller can freely modify its public result."""
    scope = _scope(api, state)
    if None in scope:
        return None
    fields, gas = {}, set()
    for site in sites:
        point = site['position']
        pos = (point['x'], point['y'])
        if site['form'] == 'mineral_field':
            box = site['footprint']
            fields[pos] = (box['left'], box['top'], box['right'], box['bottom'])
        elif site['form'] == 'gas_building' and site['relation'] == 'own':
            gas.add(pos)
    return scope, _mineral_groups(fields), gas


def attach_zones(api, state, assignments, rows):
    """Use observed worker/depot links only. No route, legality or efficiency claims."""
    observation = getattr(api, '_harvest_sites', None)
    if not observation or not assignments or observation[0] != _scope(api, state):
        return
    _, minerals, gas = observation
    margins = {}
    for worker, job in assignments.items():
        if job.kind not in ('mineral', 'gas') or not job.position:
            continue
        base = rows.get(job.depot)
        if not base or 'gatherers' not in base or not base.get('position'):
            continue
        site = (job.position['x'], job.position['y'])
        outline = minerals.get(site) if job.kind == 'mineral' else ((site,) if site in gas else None)
        edges = rows[worker].get('bounds_px')
        if not outline or not edges:
            continue
        key = job.depot, job.kind, outline
        margins[key] = max(margins.get(key, 0), max(edges))

    xmax, ymax = state['width_tiles']*32, state['height_tiles']*32
    for (depot, kind, outline), radius in sorted(margins.items()):
        base = rows[depot]
        center = base['position']
        points = (*outline, (center['x'], center['y']))
        polygon = _hull((max(0, min(xmax, x+dx)), max(0, min(ymax, y+dy)))
                        for x, y in points for dx in (-radius, radius) for dy in (-radius, radius))
        if len(polygon) >= 3:
            zones = base.setdefault('harvest_zones', {})
            zones.setdefault(kind, []).append([list(point) for point in polygon])
