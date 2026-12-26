"""Finds widgets and builds them by the name used in config.toml."""

import importlib
import inspect
import pkgutil
from collections.abc import Callable, Iterable
from typing import Any

import gi

gi.require_version("Gtk", "3.0")
from gi.repository import Gtk
from loguru import logger

import hyprbar.widgets

_widgets: dict[str, type[Gtk.Widget]] = {}


def widget[T: type[Gtk.Widget]](name: str) -> Callable[[T], T]:
    """Make a widget class available in config.toml under `name`.

    The named parameters of its __init__ are the options it accepts from
    the [widgets.<name>] section.
    """

    def register(cls: T) -> T:
        if name in _widgets:
            raise ValueError(f"two widgets are both called {name!r}")
        _widgets[name] = cls
        return cls

    return register


def discover() -> None:
    """Import every module in hyprbar/widgets, skipping any that fail."""
    for module in pkgutil.iter_modules(hyprbar.widgets.__path__):
        try:
            importlib.import_module(f"hyprbar.widgets.{module.name}")
        except Exception:
            logger.exception(f"[widgets] can't import widgets/{module.name}.py")


def _check_options(name: str, cls: type, options: dict[str, Any]) -> None:
    accepted = {
        p.name
        for p in inspect.signature(cls.__init__).parameters.values()
        if p.kind in (p.POSITIONAL_OR_KEYWORD, p.KEYWORD_ONLY) and p.name != "self"
    }
    if unknown := options.keys() - accepted:
        raise ValueError(
            f"unknown option(s) in [widgets.{name}]: {', '.join(sorted(unknown))}"
            f" (accepted: {', '.join(sorted(accepted)) or 'none'})"
        )


def build(
    names: Iterable[str], options: dict[str, dict[str, Any]]
) -> list[Gtk.Widget]:
    """Build the named widgets in order. One that fails is logged and left out."""
    built = []
    for name in names:
        if name not in _widgets:
            logger.error(
                f"[widgets] no widget called {name!r}"
                f" (available: {', '.join(sorted(_widgets))})"
            )
            continue
        try:
            cls, kwargs = _widgets[name], options.get(name, {})
            _check_options(name, cls, kwargs)
            instance = cls(**kwargs)
        except Exception:
            logger.exception(f"[widgets] can't build {name!r}, leaving it out")
            continue
        # styled as `#<name>` and `.widget`
        instance.set_name(name)
        instance.get_style_context().add_class("widget")
        built.append(instance)
    return built
