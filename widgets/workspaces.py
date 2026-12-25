import subprocess
from fabric.hyprland.widgets import HyprlandWorkspaces
from fabric.hyprland.widgets import WorkspaceButton


# Example on how to use persistant workspaces in Hyprland

from fabric.core.widgets import WorkspaceButton
from fabric.hyprland.widgets import HyprlandWorkspaces
from fabric.widgets.box import Box

class Workspaces(Box):
    def __init__(
        self,
        name="workspaces",
        persistent_ids=[1, 2, 3, 4],
        **kwargs
    ):
        super().__init__(orientation="h", name="container", style="border-radius: 0.6rem; padding: 0rem;", **kwargs)

        """
        Persistant Workspaces
        """
        self.persistent_ids = persistent_ids

        """
        Custom Labels
        """
        self.custom_labels = {
        }

        predefined_buttons = [
            WorkspaceButton(id=i, label=self.get_label(i))
            for i in self.persistent_ids
        ]

        self.workspaces = HyprlandWorkspaces(
            name="workspaces",
            spacing=4,
            buttons=predefined_buttons,
            buttons_factory=self.buttons_factory
        )

        self.children = self.workspaces

    def get_label(self, ws_id: int) -> str:
        return self.custom_labels.get(ws_id, str(ws_id))

    def buttons_factory(self, ws_id: int):
        """
        Discard special workspaces
        """
        if ws_id > 0:
            return WorkspaceButton(id=ws_id, label=self.get_label(ws_id))
        return None

# class Workspaces(HyprlandWorkspaces):
#     def __init__(self, **kwargs):
#         super().__init__(
#             name="workspaces",
#             spacing=4,
#             buttons_factory=lambda ws_id: WorkspaceButton(id=ws_id, label=None),
#             **kwargs
#         )
