import fabric
import psutil
from fabric import Fabricator
from fabric.widgets.box import Box
from fabric.widgets.image import Image
from fabric.widgets.circularprogressbar import CircularProgressBar


class SystemStatus(Box):
    def __init__(self, **kwargs):
        super().__init__(
            name="system-status",
            spacing=10,
            orientation="h",
            **kwargs
        )

        self.cpu = CircularProgressBar(
            name="cpu-progress-bar",
            pie=True,
            size=24,
            child=Box(name="filler", h_align="center", v_align="center")
        ).build(
            lambda progres: Fabricator(
                interval=1000,
                poll_from=lambda f: psutil.cpu_percent() / 100,
                on_changed=lambda _, value: progres.set_value(value),
            )
        )

        self.memory = CircularProgressBar(
            name="ram-progress-bar",
            pie=True,
            size=24,
            child=Box(name="filler", h_align="center", v_align="center")
        ).build(
            lambda progres: Fabricator(
                interval=1000,
                poll_from=lambda f: psutil.virtual_memory().percent / 100,
                on_changed=lambda _, value: progres.set_value(value),
            )
        )

        self.children=[self.cpu, self.memory]