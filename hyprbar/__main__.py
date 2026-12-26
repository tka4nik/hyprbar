import argparse
import signal
import sys

from fabric import Application
from loguru import logger

from hyprbar import registry, reload, theme
from hyprbar.config import ConfigError, load_config
from hyprbar.windows.bar import Bar
from hyprbar.windows.island import Island


def main() -> None:
    parser = argparse.ArgumentParser(prog="hyprbar")
    parser.add_argument(
        "--dev", action="store_true", help="debug logging, restart on code changes"
    )
    args = parser.parse_args()

    logger.remove()
    logger.add(sys.stderr, level="DEBUG" if args.dev else "INFO")
    signal.signal(signal.SIGINT, signal.SIG_DFL)  # let Ctrl+C stop the GTK loop

    try:
        config = load_config()
    except ConfigError as e:
        sys.exit(f"hyprbar: {e}")

    registry.discover()
    windows = [bar := Bar(config)]
    if config.island:
        try:
            windows.append(Island(config, bar))
        except Exception:
            logger.exception("[island] can't build it, leaving it out")
    app = Application("hyprbar", *windows)
    theme.setup(app)
    reload.setup(dev=args.dev)
    app.run()


if __name__ == "__main__":
    main()
