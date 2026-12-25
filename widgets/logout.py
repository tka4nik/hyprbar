import subprocess
from fabric.widgets.button import Button


class LogoutButton(Button):
    def __init__(self, **kwargs):
        super().__init__(
            name="logout",
            label="⏻",
            on_clicked=lambda *a: subprocess.run(["wlogout", "--protocol", "layer-shell"]),
            **kwargs
        )
