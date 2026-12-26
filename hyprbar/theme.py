"""Builds the stylesheet from pywal's colours and styles/, and keeps it live."""

import colorsys
import json
import re

from fabric import Application
from loguru import logger

from hyprbar.paths import STYLES_DIR, WAL_COLORS_FILE, WIDGET_STYLES_DIR
from hyprbar.watch import watch

# used when pywal has not run yet, and for any colour its file lacks
FALLBACK = {
    "background": "#16181d",
    "foreground": "#d8dbe2",
    "cursor": "#d8dbe2",
    **{
        f"color{i}": color
        for i, color in enumerate(
            """
            #16181d #d0737a #8fb58a #d3b27a #7d9fd3 #a98cc7 #7fb8bd #c5c9d2
            #5b616e #d0737a #8fb58a #d3b27a #7d9fd3 #a98cc7 #7fb8bd #d8dbe2
            """.split()
        )
    },
}

_HEX = re.compile(r"#[0-9a-fA-F]{6}")


def load_colors() -> dict[str, str]:
    colors = dict(FALLBACK)
    try:
        data = json.loads(WAL_COLORS_FILE.read_text())
        found = {**data["special"], **data["colors"]}
    except (OSError, ValueError, KeyError, TypeError) as e:
        logger.warning(f"[theme] no usable pywal colours, using the fallback: {e}")
        return colors
    colors.update(
        (name, value)
        for name, value in found.items()
        if name in FALLBACK and isinstance(value, str) and _HEX.fullmatch(value)
    )
    return colors


def pick_accents(colors: dict[str, str]) -> dict[str, str]:
    """Two bright accents: the palette's most vivid colour, and the one whose
    hue is furthest from it. pywal's own colours are often too muted for this."""
    palette = []
    for i in range(1, 7):
        value = colors[f"color{i}"]
        rgb = (int(value[j : j + 2], 16) / 255 for j in (1, 3, 5))
        palette.append(colorsys.rgb_to_hsv(*rgb))

    def brighten(hsv: tuple[float, float, float]) -> str:
        h, s, v = hsv
        # leave greys grey: their hue is only noise
        s = max(s, 0.5) if s > 0.08 else s
        rgb = colorsys.hsv_to_rgb(h, s, max(v, 0.9))
        return "#" + "".join(f"{round(c * 255):02x}" for c in rgb)

    def hue_distance(hsv: tuple[float, float, float]) -> float:
        distance = abs(hsv[0] - first[0])
        return min(distance, 1 - distance) if hsv[1] > 0.08 else 0

    first = max(palette, key=lambda hsv: hsv[1] * hsv[2])
    second = max(palette, key=hue_distance)
    return {"accent": brighten(first), "accent2": brighten(second)}


def build_css() -> str:
    """Everything goes in one string: Fabric's reset_styles() skips entries
    when more than one stylesheet is loaded, which would leak on reload."""
    colors = load_colors()
    colors |= pick_accents(colors)
    variables = "\n".join(f"--wal-{k}: {v};" for k, v in colors.items())
    base = STYLES_DIR / "base.css"
    others = sorted({*STYLES_DIR.glob("*.css"), *WIDGET_STYLES_DIR.glob("*.css")})
    files = [base, *(f for f in others if f != base)]
    return "\n".join([f":vars {{\n{variables}\n}}", *(f.read_text() for f in files)])


def apply(app: Application) -> None:
    try:
        app.set_stylesheet_from_string(build_css())
    except Exception as e:  # GTK rejects the sheet before the old one is removed
        logger.error(f"[theme] stylesheet not applied, keeping the previous one: {e}")
    else:
        logger.info("[theme] stylesheet applied")


def setup(app: Application) -> None:
    apply(app)
    for directory in (STYLES_DIR, WIDGET_STYLES_DIR):
        watch(directory, "*.css", lambda: apply(app))
    watch(WAL_COLORS_FILE.parent, WAL_COLORS_FILE.name, lambda: apply(app))
