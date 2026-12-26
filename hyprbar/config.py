"""Loads and validates config.toml."""

import tomllib
from dataclasses import dataclass, field, fields
from pathlib import Path
from typing import Any

from hyprbar.paths import CONFIG_FILE


class ConfigError(Exception):
    """config.toml is missing, malformed, or holds a wrong value."""


def _require(ok: bool, message: str) -> None:
    if not ok:
        raise ConfigError(message)


def _is_int(value: Any) -> bool:
    return isinstance(value, int) and not isinstance(value, bool)


@dataclass(frozen=True)
class BarConfig:
    left: list[str] = field(default_factory=list)
    center: list[str] = field(default_factory=list)
    right: list[str] = field(default_factory=list)
    height: int = 34
    margin: list[int] = field(default_factory=lambda: [0, 0, 0, 0])
    spacing: int = 6

    def __post_init__(self):
        for section in ("left", "center", "right"):
            value = getattr(self, section)
            _require(
                isinstance(value, list) and all(isinstance(v, str) for v in value),
                f"[bar] {section} must be a list of widget names",
            )
        for option in ("height", "spacing"):
            value = getattr(self, option)
            _require(
                _is_int(value) and value >= 0,
                f"[bar] {option} must be a whole number, 0 or more",
            )
        _require(
            isinstance(self.margin, list)
            and len(self.margin) == 4
            and all(_is_int(v) for v in self.margin),
            "[bar] margin must be four whole numbers: [top, right, bottom, left]",
        )


@dataclass(frozen=True)
class IslandConfig:
    time_format: str = "%a %d %b  %H:%M"
    waveform: str = "both"
    bars: int = 9
    silence_delay: float = 2
    audio_source: str = "auto"
    fps: int = 60

    def __post_init__(self):
        for option in ("time_format", "audio_source"):
            value = getattr(self, option)
            _require(
                isinstance(value, str) and value.strip() and "\n" not in value,
                f"[island] {option} must be a line of text",
            )
        _require(
            self.waveform in ("both", "left", "right", "off"),
            '[island] waveform must be "both", "left", "right" or "off"',
        )
        _require(
            _is_int(self.bars) and 1 <= self.bars <= 64,
            "[island] bars must be a whole number from 1 to 64",
        )
        _require(
            (_is_int(self.silence_delay) or isinstance(self.silence_delay, float))
            and 0 <= self.silence_delay <= 3600,
            "[island] silence_delay must be a number of seconds",
        )
        _require(
            _is_int(self.fps) and 1 <= self.fps <= 120,
            "[island] fps must be a whole number from 1 to 120",
        )


@dataclass(frozen=True)
class PlayerConfig:
    show_album_art: bool = True

    def __post_init__(self):
        _require(
            isinstance(self.show_album_art, bool),
            "[player] show_album_art must be true or false",
        )


@dataclass(frozen=True)
class Config:
    bar: BarConfig
    island: IslandConfig | None  # None when there is no [island] section
    player: PlayerConfig
    widgets: dict[str, dict[str, Any]]


def _section[T](data: dict[str, Any], name: str, cls: type[T]) -> T:
    options = data.get(name, {})
    _require(isinstance(options, dict), f"[{name}] must be a section")
    unknown = options.keys() - {f.name for f in fields(cls)}
    _require(not unknown, f"[{name}] unknown option(s): {', '.join(sorted(unknown))}")
    return cls(**options)


def load_config(path: Path = CONFIG_FILE) -> Config:
    try:
        with open(path, "rb") as file:
            data = tomllib.load(file)
    except (OSError, UnicodeDecodeError, tomllib.TOMLDecodeError) as e:
        raise ConfigError(f"can't read {path}: {e}") from e

    unknown = data.keys() - {"bar", "island", "player", "widgets"}
    _require(not unknown, f"unknown section(s): {', '.join(sorted(unknown))}")

    widgets = data.get("widgets", {})
    _require(
        isinstance(widgets, dict)
        and all(isinstance(options, dict) for options in widgets.values()),
        "widget options must be in their own section, like [widgets.clock]",
    )
    return Config(
        bar=_section(data, "bar", BarConfig),
        island=_section(data, "island", IslandConfig) if "island" in data else None,
        player=_section(data, "player", PlayerConfig),
        widgets=widgets,
    )
