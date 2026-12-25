#!/usr/bin/env python3

import subprocess
import fabric

from fabric.widgets.box import Box
from fabric.audio import Audio
from fabric.widgets.button import Button
from fabric.widgets.centerbox import CenterBox
from fabric.widgets.label import Label
from fabric.widgets.wayland import WaylandWindow as Window
from fabric.widgets.separator import Separator

from widgets.clock import Clock
from widgets.logout import LogoutButton
from widgets.workspaces import Workspaces
from widgets.language import Language
from widgets.system_status import SystemStatus

class StatusBar(Window):
    def __init__(self, **kwargs):
        super().__init__(
            name="bar",
            layer="top",
            anchor="left top right",
            margin="10px 10px -2px 10px",
            exclusivity="auto",
            type="top-level",
            all_visible=True,
            **kwargs
        )

        # self.seperator = Separator(orientation='h', h_expand=True, h_align="fill", style_classes="sep")

        left_box = Box(
            name="left-box",
            orientation="h",
            spacing=20,
            children=[
                Workspaces(),
            ]
        )

        center_box = Box(
            name="center-box",
            orientation="h",
            spacing=60,
            h_align="center",
            children=[
                Clock()
            ]
        )

        right_box = Box(
            name="right-box",
            orientation="h",
            spacing=10,
            children=[
                Language(),
                SystemStatus(),
                LogoutButton()
            ]
        )

        self.content = CenterBox(name="bar", orientation="h",
                                 start_children=left_box,
                                 center_children=center_box,
                                 end_children=right_box,
                                 v_align="center"
                                 )

        self.add(self.content)

