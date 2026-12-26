from fabric.widgets.datetime import DateTime

from hyprbar.registry import widget


@widget("clock")
class Clock(DateTime):
    """Date and time. Clicking cycles through `formats` (strftime syntax)."""

    def __init__(self, formats: list[str] = ["%H:%M"], interval: int = 1000):
        super().__init__(formatters=formats, interval=interval)
