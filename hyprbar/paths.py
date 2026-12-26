import os
from pathlib import Path

PACKAGE = Path(__file__).resolve().parent
ROOT = PACKAGE.parent

CONFIG_FILE = ROOT / "config.toml"
STYLES_DIR = ROOT / "styles"
WIDGET_STYLES_DIR = STYLES_DIR / "widgets"

_cache = Path(os.environ.get("XDG_CACHE_HOME") or Path.home() / ".cache")
WAL_COLORS_FILE = _cache / "wal" / "colors.json"
