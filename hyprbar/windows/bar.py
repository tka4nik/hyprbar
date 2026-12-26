from fabric.widgets.box import Box
from fabric.widgets.centerbox import CenterBox
from fabric.widgets.wayland import WaylandWindow

from hyprbar.config import Config
from hyprbar.registry import build


class Bar(WaylandWindow):
    def __init__(self, config: Config):
        bar = config.bar

        def section(name: str) -> Box:
            return Box(
                name=f"bar-{name}",
                spacing=bar.spacing,
                children=build(getattr(bar, name), config.widgets),
            )

        super().__init__(
            name="bar-window",
            title="hyprbar",  # also the layer namespace, for Hyprland layer rules
            layer="top",
            anchor="left top right",
            margin=bar.margin,
            exclusivity="auto",
            all_visible=True,
            child=CenterBox(
                name="bar",
                size=(-1, bar.height),
                start_children=section("left"),
                center_children=section("center"),
                end_children=section("right"),
            ),
        )
