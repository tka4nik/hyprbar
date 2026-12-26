"""Debounced directory watching."""

from collections.abc import Callable
from pathlib import Path

from gi.repository import Gio, GLib
from loguru import logger

_monitors: list[Gio.FileMonitor] = []  # a monitor stops once it is collected


def watch(
    directory: Path, pattern: str, callback: Callable[[], None], delay: int = 200
) -> None:
    """Call `callback` once files matching `pattern` in `directory` settle.

    The directory is watched, not the file, so this survives editors and tools
    that replace a file instead of writing into it.
    """
    if not directory.is_dir():
        logger.warning(f"[watch] {directory} doesn't exist, not watching it")
        return

    pending = 0

    def fire():
        nonlocal pending
        pending = 0
        callback()
        return GLib.SOURCE_REMOVE

    def on_changed(_monitor, file, _other, _event):
        nonlocal pending
        if not Path(file.get_path()).match(pattern):
            return
        if pending:
            GLib.source_remove(pending)
        pending = GLib.timeout_add(delay, fire)

    monitor = Gio.File.new_for_path(str(directory)).monitor_directory(
        Gio.FileMonitorFlags.NONE, None
    )
    monitor.connect("changed", on_changed)
    _monitors.append(monitor)
