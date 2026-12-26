"""Long-running helper programs whose output is read as it arrives."""

import os
import subprocess
from collections.abc import Callable

from gi.repository import GLib

_running: set["StreamProcess"] = set()


class StreamProcess:
    """Runs a command and passes each chunk of its output to `on_data`.

    `on_exit` is called if it ends by itself, not after stop(). The program is
    also ended by the kernel if the bar dies.
    """

    def __init__(
        self,
        command: list[str],
        on_data: Callable[[bytes], None],
        on_exit: Callable[[], None],
    ):
        self._on_data, self._on_exit = on_data, on_exit
        self._process = subprocess.Popen(
            ["setpriv", "--pdeathsig", "TERM", *command],
            stdin=subprocess.DEVNULL,
            stdout=subprocess.PIPE,
            stderr=subprocess.DEVNULL,
            bufsize=0,
        )
        self._fd = self._process.stdout.fileno()
        os.set_blocking(self._fd, False)
        self._watch = GLib.io_add_watch(
            self._fd,
            GLib.PRIORITY_DEFAULT,
            GLib.IOCondition.IN | GLib.IOCondition.HUP | GLib.IOCondition.ERR,
            self._on_ready,
        )
        _running.add(self)

    def _on_ready(self, *_) -> bool:
        try:
            data = os.read(self._fd, 65536)
        except BlockingIOError:
            return GLib.SOURCE_CONTINUE
        if data:
            self._on_data(data)
            return GLib.SOURCE_CONTINUE
        self._watch = 0
        self.stop()
        self._on_exit()
        return GLib.SOURCE_REMOVE

    def stop(self) -> None:
        if self not in _running:
            return
        _running.discard(self)
        if self._watch:
            GLib.source_remove(self._watch)
            self._watch = 0
        self._process.terminate()
        self._process.stdout.close()
        try:
            self._process.wait(timeout=0.5)
        except subprocess.TimeoutExpired:
            self._process.kill()
            self._process.wait()


def stop_all() -> None:
    for process in list(_running):
        process.stop()
