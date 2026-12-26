"""The island: time and waveform, floating over the middle of the bar.

It is one card with the bar's background. Clicking it (or `./ctl.sh island`)
expands it — first wider, then taller — into a music player. The compact
waveform fades out as it expands, and the player's bigger waveform takes over.
"""

import math

import cairo
from fabric import Application
from fabric.widgets.box import Box
from fabric.widgets.button import Button
from fabric.widgets.centerbox import CenterBox
from fabric.widgets.datetime import DateTime
from fabric.widgets.image import Image
from fabric.widgets.label import Label
from fabric.widgets.overlay import Overlay
from fabric.widgets.wayland import WaylandWindow
from gi.repository import Gdk, GdkPixbuf, Gio, GLib, Gtk

from hyprbar.animation import Animator, Spring
from hyprbar.config import Config
from hyprbar.services.player import PlayerService
from hyprbar.services.spectrum import Spectrum
from hyprbar.windows.bar import Bar

BAR_WIDTH, BAR_GAP = 3, 3
TIME_GAP = 10  # between the time and the first bar
AUDIBLE = 0.02  # heights below this count as silence

EXPANDED_WIDTH = 460  # the card's width when expanded, px
PANEL_HEIGHT = 300  # the player body, below the time
ART_SIZE = 130
ICON_SIZE = 22
HEADER_PADDING = 14  # horizontal padding of the time header (see island.css)

_island: "Island | None" = None


@Application.action("island")
def toggle_island() -> str:
    """Expand or collapse the island (player), from a keybind or ./ctl.sh island."""
    if _island is None:
        return "no island"
    return _island.toggle()


def format_time(seconds: float) -> str:
    seconds = int(max(seconds, 0))
    if seconds >= 3600:
        return f"{seconds // 3600}:{seconds % 3600 // 60:02d}:{seconds % 60:02d}"
    return f"{seconds // 60}:{seconds % 60:02d}"


def rounded_rect(cr: cairo.Context, x: float, y: float, w: float, h: float, r: float) -> None:
    """Append a rounded rectangle path to `cr` (all four corners)."""
    r = min(r, w / 2, h / 2)
    cr.new_sub_path()
    cr.arc(x + w - r, y + r, r, -math.pi / 2, 0)
    cr.arc(x + w - r, y + h - r, r, 0, math.pi / 2)
    cr.arc(x + r, y + h - r, r, math.pi / 2, math.pi)
    cr.arc(x + r, y + r, r, math.pi, 3 * math.pi / 2)
    cr.close_path()


class Waveform(Gtk.DrawingArea):
    """Mirrored bars, bass next to the time, fading out towards the edge."""

    def __init__(self, bars: int, side: str):
        super().__init__(visible=True)
        self._side = side
        self._heights = [Spring(0, speed=45) for _ in range(bars)]
        self._open = 0.0
        self._last_width = 0
        self.full_width = bars * (BAR_WIDTH + BAR_GAP) - BAR_GAP + TIME_GAP
        self.connect("draw", self._on_draw)
        self.connect("style-updated", lambda area: area.queue_draw())

    def set_heights(self, heights: list[float]) -> None:
        for spring, height in zip(self._heights, heights):
            spring.target = min(height, 1)

    def step(self, dt: float, open: float) -> bool:
        moving = [spring.step(dt) for spring in self._heights]
        self._open = open
        width = round(self.full_width * open)
        if width != self._last_width:  # only resize when it changes: avoids re-layout jitter
            self._last_width = width
            self.set_size_request(width, -1)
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


class Backdrop(Gtk.DrawingArea):
    """A fountain of translucent, rounded bars at the bottom of the player."""

    def __init__(self, bars: int, target_bars: int = 24):
        super().__init__(visible=True)
        self._target_bars = target_bars
        self._heights = [0.0] * bars
        self.connect("draw", self._on_draw)
        self.connect("style-updated", lambda area: area.queue_draw())

    def set_heights(self, heights: list[float]) -> None:
        self._heights = [min(h, 1.0) for h in heights]
        self.queue_draw()

    def _resample(self) -> list[float]:
        """Upsample the few cava heights to the target bar count, linearly."""
        n, m = len(self._heights), self._target_bars
        if n == m:
            return list(self._heights)
        out = []
        for i in range(m):
            f = i * (n - 1) / max(m - 1, 1)
            j = int(f)
            t = f - j
            out.append(
                self._heights[j] + (self._heights[min(j + 1, n - 1)] - self._heights[j]) * t
            )
        return out

    def _on_draw(self, _, cr: cairo.Context) -> None:
        width, height = self.get_allocated_width(), self.get_allocated_height()
        if width <= 0 or not any(self._heights):
            return
        _, color = self.get_style_context().lookup_color("wave-backdrop")
        heights = self._resample()
        step = width / len(heights)
        bar_w = step * 0.72  # wide bars
        baseline = height - 4  # the bottom edge stays put: a fountain
        reach = baseline - 2
        radius = min(bar_w / 2, 4)
        cr.set_source_rgba(color.red, color.green, color.blue, 0.30)
        for i, value in enumerate(heights):
            if value < 0.01:
                continue
            x = (i + 0.5) * step
            bar_h = max(value * reach, 2)
            rounded_rect(cr, x - bar_w / 2, baseline - bar_h, bar_w, bar_h, radius)
            cr.fill()


class SeekBar(Gtk.DrawingArea):
    """A clickable progress line: click or drag to seek."""

    def __init__(self, on_seek):
        super().__init__(visible=True)
        self._position = 0.0
        self._length = 0.0
        self._on_seek = on_seek
        self.add_events(
            Gdk.EventMask.BUTTON_PRESS_MASK | Gdk.EventMask.BUTTON1_MOTION_MASK
        )
        self.connect("draw", self._on_draw)
        self.connect("button-press-event", self._on_press)
        self.connect("motion-notify-event", self._on_motion)
        self.set_size_request(-1, 16)

    def set_state(self, position: float, length: float) -> None:
        self._position, self._length = position, length
        self.queue_draw()

    def _seek_to(self, x: float) -> None:
        if self._length > 0:
            width = max(self.get_allocated_width(), 1)
            fraction = max(0.0, min(x / width, 1.0))
            self._on_seek(fraction * self._length)

    def _on_press(self, _, event) -> bool:
        if event.button == 1:
            self._seek_to(event.x)
        return True

    def _on_motion(self, _, event) -> bool:
        if event.state & Gdk.ModifierType.BUTTON1_MASK:
            self._seek_to(event.x)
        return True

    def _on_draw(self, _, cr: cairo.Context) -> None:
        width, height = self.get_allocated_width(), self.get_allocated_height()
        y = height / 2
        style = self.get_style_context()
        _, track = style.lookup_color("seek-track")
        _, fill = style.lookup_color("seek-fill")
        cr.set_line_cap(cairo.LineCap.ROUND)
        cr.set_line_width(4)
        cr.set_source_rgb(track.red, track.green, track.blue)
        cr.move_to(0, y)
        cr.line_to(width, y)
        cr.stroke()
        fraction = (self._position / self._length) if self._length > 0 else 0.0
        fraction = max(0.0, min(fraction, 1.0))
        if fraction > 0:
            cr.set_source_rgb(fill.red, fill.green, fill.blue)
            cr.move_to(0, y)
            cr.line_to(width * fraction, y)
            cr.stroke()


class Island(WaylandWindow):
    def __init__(self, config: Config, bar: Bar):
        global _island
        island = config.island
        self._bar_gap = config.bar.margin[2]
        self._bar_height = config.bar.height
        self._silence_delay = island.silence_delay
        self._silence_id = 0
        self._flat = True
        self._expanded = False
        self._art_url: str | None = None
        self._last_w = self._last_h = 0
        self._contract_id = 0
        self._open = Spring(0, speed=14)
        self._exp_x = Spring(0, speed=18)  # horizontal: widen first
        self._exp_y = Spring(0, speed=9)  # vertical: then grow down
        if island.waveform == "both":
            sides = ("left", "right")
        elif island.waveform in ("left", "right"):
            sides = (island.waveform,)
        else:  # "off": just the time, no waveform and no cava
            sides = ()
        self._waves = {side: Waveform(island.bars, side) for side in sides}

        self._time_width = 120  # fallback until the time is first allocated
        self._time = DateTime(name="island-time", formatters=island.time_format)
        self._time.connect("clicked", lambda *_: self.toggle())
        self._time.connect("size-allocate", self._on_time_resized)
        left, right = self._waves.get("left"), self._waves.get("right")
        self._header = CenterBox(
            name="island-header",
            start_children=[left] if left else [],
            center_children=[self._time],
            end_children=[right] if right else [],
        )

        self._backdrop = Backdrop(island.bars)
        self._player = PlayerService()
        self._body = self._build_panel(config)
        self._body.set_opacity(0)
        self._body.set_visible(False)

        self._card = Box(
            orientation="vertical", name="island-card", children=[self._header, self._body]
        )
        self._card.connect("size-allocate", self._on_card_allocated)
        w0 = self._collapsed_width()
        self._header.set_size_request(w0, self._bar_height)
        self._body.set_size_request(w0, 0)
        self._card.set_size_request(w0, self._bar_height)

        # The window is pre-sized to the expanded card and never resizes, so the
        # time text stays at a fixed scale (no fractional-scaling jitter). The
        # card grows inside it, and the input shape keeps the empty area
        # click-through.
        self._outer = Gtk.Fixed()
        self._outer.set_size_request(EXPANDED_WIDTH, self._bar_height + PANEL_HEIGHT)
        self._outer.put(self._card, (EXPANDED_WIDTH - w0) // 2, 0)

        super().__init__(
            name="island-window",
            title="hyprbar-island",
            layer="top",
            anchor="top",
            exclusivity="none",
            all_visible=True,
            child=self._outer,
        )
        self._animator = Animator(self, self._on_frame, fps=island.fps)
        bar.connect("size-allocate", self._on_bar_resized)
        self.connect("button-press-event", self._on_click)
        self.connect("enter-notify-event", self._on_enter)
        self.connect("leave-notify-event", self._on_leave)

        if sides:
            spectrum = Spectrum(island.bars, island.audio_source, island.fps)
            spectrum.connect("frame", self._on_sound)
        else:
            spectrum = None
        self._spectrum = spectrum

        self._player.connect("changed", self._on_player_changed)
        _island = self

    # the expanded player body

    def _build_panel(self, config: Config) -> Overlay:
        self._art = Image(
            icon_name="emblem-music-symbolic",
            icon_size=ART_SIZE,
            name="player-art",
            h_align="center",
            size=(ART_SIZE, ART_SIZE),
        )
        self._title = Label(
            label="Nothing playing",
            name="player-title",
            ellipsization="end",
            max_chars_width=36,
            h_align="center",
        )
        self._artist = Label(
            label="",
            name="player-artist",
            ellipsization="end",
            max_chars_width=36,
            h_align="center",
        )
        self._time_label = Label(label="--:--", name="player-time")

        prev = Button(
            image=Image(icon_name="media-skip-backward-symbolic", icon_size=ICON_SIZE),
            name="player-button",
        )
        self._play_icon = Image(icon_name="media-playback-start-symbolic", icon_size=ICON_SIZE)
        play = Button(image=self._play_icon, name="player-button")
        next_ = Button(
            image=Image(icon_name="media-skip-forward-symbolic", icon_size=ICON_SIZE),
            name="player-button",
        )
        prev.connect("clicked", lambda *_: self._player.previous())
        play.connect("clicked", lambda *_: self._player.play_pause())
        next_.connect("clicked", lambda *_: self._player.next())
        controls = Box(spacing=10, h_align="center", children=[prev, play, next_])

        self._seek = SeekBar(self._player.seek)
        self._seek.set_hexpand(True)
        seek_row = Box(spacing=10, children=[self._seek, self._time_label])

        children = [self._art, self._title, self._artist, controls, seek_row]
        if not config.player.show_album_art:
            children = children[1:]
        content = Box(
            orientation="vertical",
            name="player-content",
            spacing=12,
            v_align="center",
            children=children,
        )
        return Overlay(name="player", child=self._backdrop, overlays=[content])

    def _on_player_changed(self, *_) -> None:
        self._title.set_label(self._player.title or "Nothing playing")
        self._artist.set_label(self._player.artist or "—")
        self._play_icon.set_from_icon_name(
            "media-playback-pause-symbolic"
            if self._player.status == "Playing"
            else "media-playback-start-symbolic",
            ICON_SIZE,
        )
        self._seek.set_state(self._player.position, self._player.length)
        self._time_label.set_label(format_time(self._player.position))
        self._set_art(self._player.art_url)

    def _set_art(self, uri: str) -> None:
        if uri == self._art_url:
            return
        self._art_url = uri
        pixbuf = None
        if uri:
            try:
                path = Gio.File.new_for_uri(uri).get_path()
                if path:
                    pixbuf = GdkPixbuf.Pixbuf.new_from_file_at_size(path, ART_SIZE, ART_SIZE)
            except Exception:
                pixbuf = None
        if pixbuf is not None:
            self._art.set_from_pixbuf(pixbuf)
        else:
            self._art.set_from_icon_name("emblem-music-symbolic", ART_SIZE)

    # expanding and collapsing

    def toggle(self) -> str:
        return self.set_expanded(not self._expanded)

    def set_expanded(self, expanded: bool) -> str:
        if expanded == self._expanded:
            return "expanded" if expanded else "collapsed"
        self._expanded = expanded
        if expanded:
            self._exp_x.speed, self._exp_y.speed = 18, 9  # widen, then grow down
        else:
            self._exp_x.speed, self._exp_y.speed = 9, 18  # shrink up, then narrow
        self._exp_x.target = 1 if expanded else 0
        self._exp_y.target = 1 if expanded else 0
        self._animator.wake()
        return "expanded" if expanded else "collapsed"

    def _on_click(self, _, event) -> bool:
        if event.button == 1 and event.type == Gdk.EventType.BUTTON_PRESS:
            self.toggle()
        return True

    def _on_enter(self, *_) -> None:
        if self._contract_id:
            GLib.source_remove(self._contract_id)
            self._contract_id = 0

    def _on_leave(self, *_) -> None:
        if self._expanded and not self._contract_id:
            self._contract_id = GLib.timeout_add(600, self._contract_on_unhover)

    def _contract_on_unhover(self) -> bool:
        self._contract_id = 0
        # Re-check the real pointer position: a leave can fire spuriously when the
        # card grows, and moving onto the expanded player must count as hovering.
        if self._expanded and not self._is_pointer_inside():
            self.set_expanded(False)
        return GLib.SOURCE_REMOVE

    def _is_pointer_inside(self) -> bool:
        window = self.get_window()
        if window is None:
            return False
        seat = Gdk.Display.get_default().get_default_seat()
        result = window.get_device_position(seat.get_pointer())
        if result[0] is None:
            return False
        x, y = result[1], result[2]
        card = self._card.get_allocation()
        return card.x <= x < card.x + card.width and card.y <= y < card.y + card.height

    def _on_time_resized(self, _time, allocation) -> None:
        if allocation.width > 1 and allocation.width != self._time_width:
            self._time_width = allocation.width
            animator = getattr(self, "_animator", None)
            if animator is not None:
                animator.wake()

    def _collapsed_width(self) -> int:
        wave_w = sum(w.full_width * w._open for w in self._waves.values())
        return round(self._time_width + wave_w + 2 * HEADER_PADDING)

    def _card_size(self) -> tuple[int, int]:
        collapsed = self._collapsed_width()
        w = collapsed + (EXPANDED_WIDTH - collapsed) * self._exp_x.value
        h = self._bar_height + PANEL_HEIGHT * self._exp_y.value
        return round(w), round(h)

    def _apply_input_shape(self) -> None:
        # Only the card should take input; the rest of the pre-sized window is
        # click-through. Applied after Fabric's do_size_allocate, which resets
        # the input shape to the full window (set_pass_through(False)).
        allocation = self._card.get_allocation()
        self.input_shape_combine_region(
            cairo.Region(
                cairo.RectangleInt(allocation.x, allocation.y, allocation.width, allocation.height)
            )
        )

    def do_size_allocate(self, allocation) -> None:
        Gtk.Window.do_size_allocate(self, allocation)
        self._apply_input_shape()

    def _on_card_allocated(self, _card, _allocation) -> None:
        # The card grows inside the fixed window; keep the input shape in sync.
        self._apply_input_shape()

    def _on_bar_resized(self, _, allocation) -> None:
        # The compositor places this window below the bar; pull it up onto it.
        margin = (-(allocation.height + self._bar_gap), 0, 0, 0)
        if self.margin != margin:
            self.margin = margin

    # sound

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
        self._backdrop.set_heights([(a + b) / 2 for a, b in zip(left, right)])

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
        moving = [self._open.step(dt), self._exp_x.step(dt), self._exp_y.step(dt)]
        compact = 1 - self._exp_x.value  # the small waveform gives way on expand
        for wave in self._waves.values():
            moving.append(wave.step(dt, self._open.value * compact))

        w, h = self._card_size()
        if (w, h) != (self._last_w, self._last_h):
            self._last_w, self._last_h = w, h
            x = (EXPANDED_WIDTH - w) // 2  # keep the card centered while it grows
            self._outer.move(self._card, x, 0)
            self._card.set_size_request(w, h)
            self._header.set_size_request(w, self._bar_height)
            body_h = round(PANEL_HEIGHT * self._exp_y.value)
            self._body.set_visible(self._exp_y.value > 0.01)
            self._body.set_size_request(w, body_h)
            self._body.set_opacity(self._exp_y.value)
        return any(moving)
