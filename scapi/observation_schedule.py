"""Deadlines for the single mailbox owner. Hints never become observations."""

from collections import deque


def later_tick(observed, finished):
    """Native real_tick() is an unsigned, wrapping millisecond clock."""
    return (type(observed) is int and type(finished) is int
            and 0 <= observed <= 0xffffffff and 0 <= finished <= 0xffffffff
            and 0 < ((observed - finished) & 0xffffffff) < 0x80000000)


class ObservationSchedule:
    HINT = 0.100
    POSITION = 0.300
    _SCOPE = ('epoch', 'tile_pointer', 'width_tiles', 'height_tiles')
    _LOCATION = ('camera_x', 'camera_y')
    _HINTS = ('active', 'pause', 'menu_open', 'control_locked', 'view_ready',
              'selection_generation', 'selection_count', 'target_serial', 'cargo_serial',
              'command_generation', 'auto_panel_sequence')

    def __init__(self, period, calm, hold):
        self.period = period
        self.calm = calm or period
        self.hold = hold
        self.active_until = self.fast_until = 0.0
        self.hint_at = self.view_at = self.selection_at = 0.0
        self.roster_at = self.resources_at = self.static_at = 0.0
        self._stamp = None
        self.can_sample = False
        self._costs = deque(maxlen=16)
        self._prefer_scan = False

    def wake(self, now, *, action=False):
        # Keep following changes for the configured hold. Only the first
        # two delivery opportunities after an action need burst cadence.
        self.active_until = max(self.active_until, now + self.hold)
        burst = 2*self.POSITION if action else self.calm
        self.fast_until = max(self.fast_until, now + min(self.hold, burst))
        self.hint_at = self.view_at = 0.0

    def action(self, now):
        self.wake(now, action=True)
        self.selection_at = self.roster_at = self.resources_at = 0.0

    def view_interval(self, now):
        return self.HINT if now < self.fast_until else self.period

    def position_interval(self, now):
        return self.POSITION if now < self.fast_until else self.calm

    def inspect(self, state, now):
        """An action or real change wakes reads. Free-running ticks do not."""
        stamp = tuple(tuple(state.get(k) for k in keys)
                      for keys in (self._SCOPE, self._LOCATION, self._HINTS))
        changed = self._stamp is not None and stamp != self._stamp
        self.can_sample = (state.get('active') == 1 and bool(state.get('tile_pointer'))
                           and not any(state.get(k) for k in ('pause', 'menu_open', 'control_locked'))
                           and state.get('state') not in (1, 2))
        if changed:
            self.wake(now, action=True)
            if stamp[:2] != self._stamp[:2]:
                self.static_at = 0.0
            if stamp[0] != self._stamp[0]:
                self._costs.clear()
            if stamp[2] != self._stamp[2]:
                self.selection_at = self.roster_at = 0.0
        self._stamp = stamp
        self.hint_at = now + self.HINT
        return changed

    def plan(self, now, *, force=False):
        """Independent census and terrain deadlines. Never infer a game scenario."""
        # Repeated motion alone needs no accelerated global census. Continue
        # following the local screen and selection during the longer hold.
        active = now < self.fast_until
        static = force or now >= self.static_at
        resources = force or now >= self.resources_at
        roster = force or now >= self.roster_at
        if static:
            self.static_at = now + self.calm
        if resources:
            self.resources_at = now + (self.period if active else self.calm)
        if roster:
            self.roster_at = now + (max(self.period, 2*self.POSITION) if active else self.calm)
        return static, resources, roster

    def choose(self, now, *, selected, blocked, scan_due):
        if self._prefer_scan and scan_due:
            self._prefer_scan = False
            return None
        if not self.can_sample or now >= self.active_until:
            return None
        # A slow receipt can delay ordinary scans. Still observe the latest
        # visible frame, without accumulating stale tickets or census reads.
        if selected and not blocked and now >= self.selection_at and self.selection_at <= self.view_at:
            self.selection_at = now + self.POSITION
            job = 'current_selection'
        elif now >= self.view_at:
            self.view_at = now + self.HINT
            job = 'observe_units'
        else:
            return None
        self._prefer_scan = True
        return job

    def measured(self, elapsed):
        if elapsed > 0:
            self._costs.append(elapsed)

    def fits(self, remaining):
        # Require actual comparable work first. Include projection and local
        # delivery time, a 2x margin and one control-poll opportunity.
        return bool(self._costs) and remaining > 2 * max(self._costs) + 0.020

    def wait(self, now, *, blocked, selected):
        deadline = self.hint_at
        if self.can_sample and now < self.active_until:
            deadline = min(deadline, self.view_at)
            if selected and not blocked:
                deadline = min(deadline, self.selection_at)
        return max(0.0, deadline - now)
