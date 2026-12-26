"""The island: time and waveform, floating over the middle of the bar."""

import math

import cairo
from fabric.widgets.box import Box
from fabric.widgets.datetime import DateTime
from fabric.widgets.wayland import WaylandWindow
from gi.repository import GLib, Gtk

from hyprbar.animation import Animator, Spring
from hyprbar.config import Config
from hyprbar.services.spectrum import Spectrum
from hyprbar.windows.bar import Bar

BAR_WIDTH, BAR_GAP = 3, 3
TIME_GAP = 10  # between the time and the first bar
AUDIBLE = 0.02  # heights below this count as silence


class Waveform(Gtk.DrawingArea):
    """Mirrored bars, bass next to the time, fading out towards the edge."""

    def __init__(self, bars: int, side: str):
        super().__init__(visible=True)
        self._side = side
        self._heights = [Spring(0, speed=45) for _ in range(bars)]
        self._open = 0.0
        self.full_width = bars * (BAR_WIDTH + BAR_GAP) - BAR_GAP + TIME_GAP
        self.connect("draw", self._on_draw)
        self.connect("style-updated", lambda area: area.queue_draw())

    def set_heights(self, heights: list[float]) -> None:
        for spring, height in zip(self._heights, heights):
            spring.target = min(height, 1)

    def step(self, dt: float, open: float) -> bool:
        moving = [spring.step(dt) for spring in self._heights]
        self._open = open
        self.set_size_request(round(self.full_width * open), -1)
        self.queue_draw()
        return any(moving)

    def _on_draw(self, _, cr: cairo.Context) -> None:
        width, height = self.get_allocated_width(), self.get_allocated_height()
        if self._open < 0.01:
            return
        _, color = self.get_style_context().lookup_color("wave")
        if self._side == "left":  # draw both sides outwards from the time
            cr.translate(width, 0)
            cr.scale(-1, 1)
        cr.set_line_cap(cairo.LineCap.ROUND)
        cr.set_line_width(BAR_WIDTH)
        reach = (height - BAR_WIDTH) / 2 - 3
        for i, spring in enumerate(self._heights):
            x = TIME_GAP + i * (BAR_WIDTH + BAR_GAP) + BAR_WIDTH / 2
            fade = 1 - 0.75 * i / max(len(self._heights) - 1, 1)
            half = max(spring.value, 0) * reach * self._open
            cr.set_source_rgba(color.red, color.green, color.blue, fade * self._open)
            cr.move_to(x, height / 2 - half)
            cr.line_to(x, height / 2 + half + 0.01)  # a dot when silent
            cr.stroke()


class Island(WaylandWindow):
    def __init__(self, config: Config, bar: Bar):
        island = config.island
        self._bar_gap = config.bar.margin[2]
        self._silence_delay = island.silence_delay
        self._silence_id = 0
        self._flat = True
        self._open = Spring(0, speed=14)
        if island.waveform == "both":
            sides = ("left", "right")
        elif island.waveform in ("left", "right"):
            sides = (island.waveform,)
        else:  # "off": just the time, no waveform and no cava
            sides = ()
        self._waves = {side: Waveform(island.bars, side) for side in sides}

        time = DateTime(name="island-time", formatters=island.time_format)
        self._pill = Box(
            name="island",
            style_classes="widget",
            h_align="center",
            children=[
                w for w in (self._waves.get("left"), time, self._waves.get("right")) if w
            ],
        )
        # The window always has room for the open island and only the pill
        # inside changes size: resizing the window itself would stutter.
        stage = Box(children=self._pill)
        self._pill.set_hexpand(True)
        room = sum(wave.full_width for wave in self._waves.values())
        stage.set_size_request(room + 260, config.bar.height)

        super().__init__(
            name="island-window",
            title="hyprbar-island",
            layer="top",
            anchor="top",
            exclusivity="none",
            all_visible=True,
            child=stage,
        )
        self._animator = Animator(self, self._on_frame, fps=island.fps)
        self._pill.connect("size-allocate", self._on_pill_resized)
        bar.connect("size-allocate", self._on_bar_resized)

        if sides:
            spectrum = Spectrum(island.bars, island.audio_source, island.fps)
            spectrum.connect("frame", self._on_sound)
        else:
            spectrum = None
        self._spectrum = spectrum

    def _on_bar_resized(self, _, allocation) -> None:
        # The compositor places this window below the bar; pull it up onto it.
        margin = (-(allocation.height + self._bar_gap), 0, 0, 0)
        if self.margin != margin:
            self.margin = margin

    def _on_pill_resized(self, _, a) -> None:
        # clicks beside the pill belong to the bar underneath
        rectangle = cairo.RectangleInt(a.x, a.y, a.width, a.height)
        self.input_shape_combine_region(cairo.Region(rectangle))

    def _on_sound(self, _, left: list[float], right: list[float]) -> None:
        was_flat, self._flat = self._flat, not any(left) and not any(right)
        if was_flat and self._flat:
            return  # still silent: nothing to redraw
        if len(self._waves) == 2:
            self._waves["left"].set_heights(left)
            self._waves["right"].set_heights(right)
        else:
            both = [(a + b) / 2 for a, b in zip(left, right)]
            next(iter(self._waves.values())).set_heights(both)

        if max(*left, *right) > AUDIBLE:
            if self._silence_id:
                GLib.source_remove(self._silence_id)
                self._silence_id = 0
            self._open.target = 1
        elif self._open.target and not self._silence_id:
            self._silence_id = GLib.timeout_add(
                math.ceil(self._silence_delay * 1000), self._on_silence
            )
        self._animator.wake()

    def _on_silence(self) -> bool:
        self._silence_id = 0
        self._open.target = 0
        self._animator.wake()
        return GLib.SOURCE_REMOVE

    def _on_frame(self, dt: float) -> bool:
        moving = [self._open.step(dt)]
        for wave in self._waves.values():
            moving.append(wave.step(dt, self._open.value))
        return any(moving)
