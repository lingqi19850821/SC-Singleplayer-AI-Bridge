"""Reduce already visible, launched fighters before producing any public rows."""


def interceptor_summary(visible, viewport):
    """Occupied cells numbered 1..9 in reading order within the current camera."""
    if not visible:
        return {}
    width = viewport['width_tiles'] * 32 - viewport['camera_max_x']
    height = viewport['height_tiles'] * 32 - viewport['camera_max_y']
    groups = {}
    for row in visible:
        x, y = row['screen_x'], row['screen_y']
        if not (0 <= x < width and 0 <= y < height):
            # Never clamp an incoherent position into a visible edge cell.
            return None
        col = x * 3 // width
        line = y * 3 // height
        relation = row['relation']
        if relation not in groups:
            groups[relation] = {'count': 0, 'cells': set()}
        group = groups[relation]
        group['count'] += 1
        group['cells'].add(1 + line * 3 + col)
    for group in groups.values():
        group['cells'] = sorted(group['cells'])
    return groups
