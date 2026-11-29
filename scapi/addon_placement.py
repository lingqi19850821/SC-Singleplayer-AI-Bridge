"""Find green native previews for the current Addon placement without issuing an order."""

_TILE = 32
_READS_PER_SCAN = 4


def _point(record):
    if isinstance(record, dict) and all(type(record.get(axis)) is int for axis in ('x', 'y')):
        return record['x'], record['y']
    return None


def _main_size(preview):
    main = preview['main_footprint']
    size = main.get('width'), main.get('height')
    if all(type(n) is int and n > 0 and n % _TILE == 0 for n in size):
        return size
    return None


class AddonPlacementSearch:
    """Continue a bounded search across observations of one pending placement."""

    def __init__(self):
        self.key = None
        self.main_size = None
        self.tried = set()
        self.alternative = None

    def scan(self, terrain, target, center, preview_at, is_current):
        offset = _point(terrain.get('placement_addon_offset'))
        camera = terrain.get('camera')
        origin = _point(camera)
        if not offset or offset == (0, 0) or not origin or not center:
            return
        width, height = camera.get('width'), camera.get('height')
        if type(width) is not int or type(height) is not int or not (1 <= width <= 640 and 1 <= height <= 400):
            return
        key = (tuple(sorted(target.items())), origin, width, height, center, offset)
        if key != self.key:
            self.key = key
            self.main_size = self.alternative = None
            self.tried.clear()

        def in_view(point):
            x, y = point
            return origin[0] <= x < origin[0] + width and origin[1] <= y < origin[1] + height

        def parent_start():
            if self.main_size is None:
                return None
            return tuple(_TILE * ((p - size // 2 + _TILE // 2) // _TILE)
                         for p, size in zip(center, self.main_size))

        hint = parent_start() or tuple(p - delta // 2 for p, delta in zip(center, offset))
        points = {point for cell in terrain.get('cells', ())
                  if cell.get('currently_visible') is True
                  and (point := _point(cell)) is not None
                  and in_view(point) and not (point[0] % _TILE or point[1] % _TILE)}
        ordered = sorted(points, key=lambda p: (abs(p[0] - hint[0]) + abs(p[1] - hint[1]), p))
        state = {'placement': 'addon', 'selection_generation': target['generation'],
                 'target_generation': target['target_generation'], 'camera': dict(camera),
                 'command_issued': False}
        checked = set()
        alternate = None
        for _ in range(_READS_PER_SCAN):
            preferred = parent_start()
            if preferred is not None and preferred not in checked and in_view(preferred):
                point = preferred
            elif alternate is not None:
                break
            elif self.alternative is not None and self.alternative not in checked and self.alternative in points:
                point = self.alternative
            else:
                point = next((p for p in ordered if p not in self.tried and p not in checked), None)
            if point is None:
                self.tried.clear()
                break
            if point == self.alternative:
                self.alternative = None

            yield 'addon_placement'
            if not is_current():
                return
            result = preview_at(point)
            if result.get('status') == 'outcome_unknown':
                return result
            if not is_current():
                return
            checked.add(point)
            # A transient mailbox busy is not a permanent site failure: keep the
            # current scan bounded via checked, but re-probe it next scan.
            if not (result.get('status') == 'rejected' and result.get('reason') == 'busy'):
                self.tried.add(point)
            if result.get('status') != 'ok' or _point(result.get('camera')) != origin:
                continue
            main, addon = result.get('main_footprint'), result.get('addon_footprint')
            if (_point(main) != point
                    or _point(addon) != (point[0] + offset[0], point[1] + offset[1])):
                continue
            self.main_size = _main_size(result)
            if (self.main_size is None or result.get('valid') is not True
                    or main.get('valid') is not True or addon.get('valid') is not True
                    or _point(result.get('engine_click_point')) is None
                    or not in_view(_point(result['engine_click_point']))):
                continue
            if point == parent_start():
                return dict(state, status='observed', aligned_to_parent=True, preview=result)
            alternate = point, result

        # A geometry probe can find a green alternative before its dimensions
        # let us try the original position. Try the original before offering it.
        preferred = parent_start()
        if alternate is not None and (preferred is None or preferred in checked or not in_view(preferred)):
            self.alternative, result = alternate
            return dict(state, status='observed', aligned_to_parent=False, preview=result)
        if alternate is not None:
            self.alternative = alternate[0]
        return dict(state, status='searching', reason='no_green_preview_yet')
