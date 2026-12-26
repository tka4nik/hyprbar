"""Spring-based animation, shared by the custom-drawn widgets."""

import math
from collections.abc import Callable

from gi.repository import GLib, Gtk


class Spring:
    """A value that glides to its target without overshooting.

    Its speed carries over when the target changes mid-way, so interrupted
    animations stay smooth. A higher `speed` arrives sooner: it covers most of
    the distance in about 4 / speed seconds.
    """

    def __init__(self, value: float, speed: float = 16):
        self.value = self.target = float(value)
        self.speed = speed
        self.velocity = 0.0

    def snap(self, value: float) -> None:
        self.value = self.target = float(value)
        self.velocity = 0.0

    def step(self, dt: float) -> bool:
        """Advance by `dt` seconds. Returns whether it is still moving."""
        # exact solution for a critically damped spring, stable for any dt
        offset = self.value - self.target
        push = self.velocity + self.speed * offset
        decay = math.exp(-self.speed * dt)
        self.value = self.target + (offset + push * dt) * decay
        self.velocity = (self.velocity - self.speed * push * dt) * decay
        if abs(self.value - self.target) < 0.005 and abs(self.velocity) < 0.05:
            self.snap(self.target)
            return False
        return True


class Animator:
    """Calls `step(dt)` on a schedule until it returns False, then sleeps.

    Without `fps` it steps once per frame-clock tick, which is smooth but wakes
    the process on every screen refresh. With `fps` it steps at most that often,
    on a timer that lets the process sleep in between, so a lower fps also saves
    CPU. A continuously running widget (the waveform) should pass `fps`.
    """

    def __init__(self, widget: Gtk.Widget, step: Callable[[float], bool], fps: int | None = None):
        self._widget = widget
        self._step = step
        self._fps = fps
        self._source_id = 0
        self._last = 0

    def wake(self) -> None:
        if self._source_id:
            return
        self._last = 0
        self._source_id = (
            GLib.timeout_add(round(1000 / self._fps), self._on_timeout)
            if self._fps
            else self._widget.add_tick_callback(self._on_tick)
        )

    def _frame(self, now: int) -> bool:
        """Advance by the time since the previous step. `now` is microseconds."""
        nominal = 1 / (self._fps or 60)
        dt = min((now - self._last) / 1e6, 0.1) if self._last else nominal
        self._last = now
        if self._step(dt):
            return GLib.SOURCE_CONTINUE
        self._source_id = 0
        return GLib.SOURCE_REMOVE

    def _on_timeout(self) -> bool:
        return self._frame(GLib.get_monotonic_time())

    def _on_tick(self, _widget, clock) -> bool:
        return self._frame(clock.get_frame_time())
