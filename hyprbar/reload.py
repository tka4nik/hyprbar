"""Restarts the process when the config (or, with --dev, the code) changes.

A restart is used instead of rebuilding widgets in place, so no timer, signal
or subprocess of an old widget can stay behind.
"""

import os
import sys

from fabric import Application
from gi.repository import GLib
from loguru import logger

from hyprbar.config import ConfigError, load_config
from hyprbar.paths import CONFIG_FILE, PACKAGE
from hyprbar.process import stop_all
from hyprbar.watch import watch


def _exec() -> None:
    logger.info("[reload] restarting")
    stop_all()  # helper programs would outlive the restart
    sys.stderr.flush()
    os.execv(sys.executable, sys.orig_argv)


@Application.action("reload")
def restart() -> str:
    # a restart with a broken config would leave no bar at all
    try:
        load_config()
    except ConfigError as e:
        logger.error(f"[config] not restarting: {e}")
        return f"not restarting: {e}"
    # deferred, so that a D-Bus caller gets its reply first
    GLib.timeout_add(50, _exec)
    return "restarting"


def _on_code_changed() -> None:
    for file in PACKAGE.rglob("*.py"):
        try:
            compile(file.read_bytes(), file, "exec")
        except (OSError, SyntaxError, ValueError) as e:
            logger.error(f"[reload] change ignored, {file.name}: {e}")
            return
    restart()


def setup(dev: bool) -> None:
    watch(CONFIG_FILE.parent, CONFIG_FILE.name, restart)
    if dev:
        for directory in (PACKAGE, *(d for d in PACKAGE.iterdir() if d.is_dir())):
            if directory.name != "__pycache__":
                watch(directory, "*.py", _on_code_changed)
