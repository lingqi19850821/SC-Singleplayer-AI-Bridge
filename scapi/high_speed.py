"""Only aggregates of launched fighters belong in public observations."""

from collections import Counter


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
            groups[relation] = {'count': 0, 'cell_counts': [0]*9}
        group = groups[relation]
        group['count'] += 1
        group['cell_counts'][line*3+col] += 1
    for group in groups.values():
        group['cells'] = [i for i,n in enumerate(group['cell_counts'],1) if n]
    return groups


def add_fighter_trends(groups, previous, current, compass):
    """One vote per moving fighter visible in both samples. Never report a track."""
    votes = {}
    for key,(x,y) in current.items():
        if key not in previous:
            continue
        px,py = previous[key]
        if (x,y) == (px,py):
            continue
        relation = key[0]
        if relation not in votes:
            votes[relation] = Counter()
        votes[relation][compass(x-px,y-py)] += 1
    for relation,counts in votes.items():
        heading,n = counts.most_common(1)[0]
        groups[relation]['trend'] = heading if n*2 > sum(counts.values()) else 'mixed'
