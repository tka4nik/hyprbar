import fabric
from fabric.widgets.datetime import DateTime
from fabric.widgets.box import Box


class Clock(Box):
    def __init__(self, **kwargs):
        super().__init__(name="clock", **kwargs)

        self.time = DateTime(
            formatters="%H:%M:%S",
            name="time"
        )
        self.date = DateTime(
            formatters="%a, %b %e |",
            name="date",
            interval=3600000  # Update every hour
        )

        self.children = [self.date, self.time]

