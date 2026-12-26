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
    """Calls `step(dt)` on every frame until it returns False, then sleeps."""

    def __init__(self, widget: Gtk.Widget, step: Callable[[float], bool]):
        self._widget = widget
        self._step = step
        self._tick_id = 0
        self._last = 0

    def wake(self) -> None:
        if not self._tick_id:
            self._last = 0
            self._tick_id = self._widget.add_tick_callback(self._on_tick)

    def _on_tick(self, _widget, clock) -> bool:
        now = clock.get_frame_time()  # microseconds
        dt = min((now - self._last) / 1e6, 0.05) if self._last else 1 / 60
        self._last = now
        if self._step(dt):
            return GLib.SOURCE_CONTINUE
        self._tick_id = 0
        return GLib.SOURCE_REMOVE
