"""Workspace switcher: dots, and a liquid pill that flows to the active one."""

import json
import math

import cairo
from fabric.hyprland.widgets import get_hyprland_connection
from fabric.utils.helpers import bulk_connect
from fabric.widgets.eventbox import EventBox
from gi.repository import Gdk, Gtk
from loguru import logger

from hyprbar.animation import Animator, Spring
from hyprbar.registry import widget

type Color = tuple[float, float, float]

LEAD, TRAIL = 30, 15 # spring speeds of the pill's front and back edges


def lerp(a: float, b: float, t: float) -> float:
    return a + (b - a) * t


def mix(a: Color, b: Color, t: float) -> Color:
    return tuple(lerp(x, y, t) for x, y in zip(a, b))


def parse_id(value: int | str) -> int:
    """Hyprland's events identify named workspaces by name: treat those as 0."""
    try:
        return int(value)
    except ValueError:
        return 0


class Dot:
    def __init__(self, x: float, shown: bool):
        self.x = Spring(x)
        self.scale = Spring(1 if shown else 0)
        self.occupied = Spring(0)
        self.urgent = Spring(0)
        self.hover = Spring(0, speed=24)

    def springs(self) -> tuple[Spring, ...]:
        return self.x, self.scale, self.occupied, self.urgent, self.hover


class Scene:
    """The dots and the pill: where they are, how they move, how they look."""

    def __init__(self, persistent: int, dot: float, pill: float, gap: float):
        self.persistent = range(1, persistent + 1)
        self.dot, self.pill, self.gap = dot, pill, gap
        self.pill_height = dot + 3
        self.active: int | None = None
        self.dots = {i: Dot(0, shown=True) for i in self.persistent}
        self.left, self.right = Spring(0), Spring(0)
        self.width = Spring(0)
        self.arrange(animate=False)

    def arrange(self, animate: bool = True) -> None:
        """Aim everything at its resting place."""
        x = self.gap / 2
        for id, dot in sorted(self.dots.items()):
            if not dot.scale.target:
                dot.x.target = x - self.gap / 2  # shrinks away where it was
                continue
            width = self.pill if id == self.active else self.dot
            dot.x.target = x + width / 2
            if not dot.scale.value:
                dot.x.snap(dot.x.target)  # new: grows in place
            if id == self.active:
                self._aim_pill(x, x + width)
            x += width + self.gap
        self.width.target = x - self.gap / 2
        if not animate:
            for spring in self.springs():
                spring.snap(spring.target)

    def _aim_pill(self, left: float, right: float) -> None:
        if left != self.left.target:
            forward = left > self.left.value
            self.left.speed = TRAIL if forward else LEAD
            self.right.speed = LEAD if forward else TRAIL
        self.left.target, self.right.target = left, right

    def show(self, id: int) -> Dot:
        dot = self.dots.get(id)
        if dot is None:
            dot = self.dots[id] = Dot(0, shown=False)
        dot.scale.target = 1
        return dot

    def hide_unused(self) -> None:
        for id, dot in self.dots.items():
            if id not in self.persistent and id != self.active:
                dot.scale.target = 1 if dot.occupied.target else 0

    def springs(self) -> list[Spring]:
        springs = [self.left, self.right, self.width]
        for dot in self.dots.values():
            springs.extend(dot.springs())
        return springs

    def step(self, dt: float) -> bool:
        moving = [spring.step(dt) for spring in self.springs()]  # step them all
        for id, dot in list(self.dots.items()):
            if dot.scale.value == dot.scale.target == 0:
                del self.dots[id]
        return any(moving)

    def dot_at(self, x: float) -> int | None:
        shown = {id: d for id, d in self.dots.items() if d.scale.target}
        if not shown:
            return None

        def distance(id: int) -> float:
            if id == self.active:
                return max(self.left.value - x, x - self.right.value, 0)
            return max(abs(shown[id].x.value - x) - self.dot / 2, 0)

        return min(shown, key=distance)

    def draw(self, cr: cairo.Context, y: float, colors: dict[str, Color]) -> None:
        stretch = max(self.right.value - self.left.value - self.pill, 0) / self.pill
        # liquid keeps its volume: the longer the pill, the thinner
        radius = self.pill_height / 2 * (1 - 0.25 * min(stretch, 1))
        middle = (self.left.value + self.right.value) / 2
        half = max((self.right.value - self.left.value) / 2 - radius, 0)
        start, end = middle - half, middle + half  # centres of the round ends
        reach = self.gap * 0.9  # just under the resting gap, so no neck at rest

        for id, dot in self.dots.items():
            x = dot.x.value
            r = self.dot / 2 * dot.scale.value * (1 + 0.2 * dot.hover.value)
            if r < 0.05:
                continue
            color = mix(colors["ws-empty"], colors["ws-occupied"], dot.occupied.value)
            color = mix(color, colors["ws-hover"], dot.hover.value)
            color = mix(color, colors["ws-urgent"], dot.urgent.value)

            cap = min(max(x, start), end)  # nearest point on the pill's spine
            near = 0.0
            if self.active is not None:
                space = abs(x - cap) - radius - r
                near = 1 - min(max(space / reach, 0), 1)
                color = mix(color, colors["ws-active"], near)

            if near and x != cap:
                self._draw_neck(cr, y, cap, radius, x, r, near, colors, color)
            cr.set_source_rgb(*color)
            cr.arc(x, y, r, 0, math.tau)
            cr.fill()

        if self.active is not None:
            cr.set_source_rgb(*colors["ws-active"])
            cr.arc(end, y, radius, -math.pi / 2, math.pi / 2)
            cr.arc(start, y, radius, math.pi / 2, math.pi * 3 / 2)
            cr.close_path()
            cr.fill()

    @staticmethod
    def _draw_neck(cr, y, x1, r1, x2, r2, near, colors, color) -> None:
        """Join two circles by a neck that thins to nothing as `near` reaches 0."""
        # control points level with the circles give a smooth S-curve;
        # at -r/3 they put the waist at exactly zero
        pull1, pull2 = lerp(-r1 / 3, r1, near), lerp(-r2 / 3, r2, near)
        mid = (x1 + x2) / 2
        side = math.copysign(1, x2 - x1)
        # blend only across the gap, so that neither end shows a seam
        gradient = cairo.LinearGradient(x1 + side * r1, y, x2 - side * r2, y)
        gradient.add_color_stop_rgb(0, *colors["ws-active"])
        gradient.add_color_stop_rgb(1, *color)
        cr.set_source(gradient)
        cr.move_to(x1, y - r1)
        cr.curve_to(mid, y - pull1, mid, y - pull2, x2, y - r2)
        cr.line_to(x2, y + r2)
        cr.curve_to(mid, y + pull2, mid, y + pull1, x1, y + r1)
        cr.close_path()
        cr.fill()


@widget("workspaces")
class Workspaces(EventBox):
    """Click a dot to switch, scroll to move between open workspaces."""

    def __init__(
        self,
        persistent: int = 4,
        dot_size: int = 9,
        pill_width: int = 30,
        gap: int = 10,
        invert_scroll: bool = False,
    ):
        super().__init__(
            events=["scroll", "smooth-scroll", "pointer-motion", "leave-notify"]
        )
        self._invert_scroll = invert_scroll
        self._scrolled = 0.0
        self._scene = Scene(persistent, dot_size, pill_width, gap)

        self._area = Gtk.DrawingArea(visible=True)
        self._area.connect("draw", self._on_draw)
        self._area.connect("style-updated", lambda area: area.queue_draw())
        self.add(self._area)
        self._animator = Animator(self._area, self._on_frame)

        bulk_connect(
            self,
            {
                "button-press-event": self._on_click,
                "scroll-event": self._on_scroll,
                "motion-notify-event": lambda _, e: self._set_hover(
                    self._scene.dot_at(self._to_scene(e.x))
                ),
                "leave-notify-event": lambda *_: self._set_hover(None),
                "realize": self._on_realize,
            },
        )

        self._hyprland = get_hyprland_connection()
        self._focus_command = (
            'batch/dispatch hl.dsp.focus({{ workspace = "{}" }})'
            if self._hyprland.supports_lua
            else "batch/dispatch workspace {}"
        )
        bulk_connect(
            self._hyprland,
            {
                "event::workspacev2": lambda _, e: self._activate(parse_id(e.data[0])),
                "event::focusedmonv2": lambda _, e: self._activate(parse_id(e.data[-1])),
                "event::createworkspacev2": lambda _, e: self._set_open(
                    parse_id(e.data[0]), True
                ),
                "event::destroyworkspacev2": lambda _, e: self._set_open(
                    parse_id(e.data[0]), False
                ),
                "event::urgent": lambda _, e: self._on_urgent(e.data[0]),
            },
        )
        for workspace in self._query("workspaces"):
            self._set_open(parse_id(workspace["id"]), True)
        self._activate(parse_id(self._query("activeworkspace")["id"]))
        self._scene.arrange(animate=False)
        self._resize()

    # state from Hyprland; ids below 1 are scratchpads and named workspaces

    def _query(self, what: str):
        return json.loads(self._hyprland.send_command(f"j/{what}").reply)

    def _set_open(self, id: int, is_open: bool) -> None:
        if id < 1 or (not is_open and id not in self._scene.dots):
            return
        dot = self._scene.show(id)
        dot.occupied.target = int(is_open)
        if not is_open:
            dot.urgent.target = 0
        self._changed()

    def _activate(self, id: int) -> None:
        if id < 1:
            return
        self._scene.show(id).urgent.target = 0
        self._scene.active = id
        self._changed()

    def _on_urgent(self, address: str) -> None:
        for client in self._query("clients"):
            id = parse_id(client["workspace"]["id"])
            if client["address"] == f"0x{address}":
                if id in self._scene.dots and id != self._scene.active:
                    self._scene.dots[id].urgent.target = 1
                    self._animator.wake()
                return

    def _changed(self) -> None:
        self._scene.hide_unused()
        self._scene.arrange()
        self._animator.wake()

    # input

    def _focus(self, target: int | str) -> None:
        reply = self._hyprland.send_command(self._focus_command.format(target))
        if not reply.is_ok:
            logger.warning(f"[workspaces] can't focus {target}: {reply.reply!r}")

    def _on_click(self, _, event) -> None:
        id = self._scene.dot_at(self._to_scene(event.x))
        if event.button == 1 and id is not None and id != self._scene.active:
            self._focus(id)

    def _on_scroll(self, _, event) -> None:
        match event.direction:
            case Gdk.ScrollDirection.UP:
                amount = 1.0
            case Gdk.ScrollDirection.DOWN:
                amount = -1.0
            case Gdk.ScrollDirection.SMOOTH:
                amount = -event.delta_y
            case _:
                return
        # touchpads send many small steps, a wheel sends whole ones
        self._scrolled += amount
        if abs(self._scrolled) >= 1:
            forward = (self._scrolled > 0) != self._invert_scroll
            self._scrolled = 0.0
            self._focus("e+1" if forward else "e-1")

    def _set_hover(self, hovered: int | None) -> None:
        for id, dot in self._scene.dots.items():
            dot.hover.target = int(id == hovered and id != self._scene.active)
        self._animator.wake()

    def _on_realize(self, _) -> None:
        cursor = Gdk.Cursor.new_from_name(self.get_display(), "pointer")
        self.get_window().set_cursor(cursor)

    # drawing

    def _to_scene(self, x: float) -> float:
        """From this widget's coordinates to the drawing's."""
        return self.translate_coordinates(self._area, int(x), 0)[0]

    def _resize(self) -> None:
        self._area.set_size_request(math.ceil(self._scene.width.value), -1)

    def _on_frame(self, dt: float) -> bool:
        moving = self._scene.step(dt)
        self._resize()
        self._area.queue_draw()
        return moving

    def _on_draw(self, area: Gtk.DrawingArea, cr: cairo.Context) -> None:
        style = area.get_style_context()
        colors = {}
        for name in ("active", "occupied", "empty", "hover", "urgent"):
            _, c = style.lookup_color(f"ws-{name}")
            colors[f"ws-{name}"] = (c.red, c.green, c.blue)
        self._scene.draw(cr, area.get_allocated_height() / 2, colors)
