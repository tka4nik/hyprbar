"""The active MPRIS player's track and status, from playerctl.

Metadata is streamed with `playerctl -F metadata`, so a new track (or a pause)
shows up at once. Position is polled once a second while something is playing,
only because MPRIS has no position-change signal. Controls are one-shot
commands.
"""

from fabric.core.service import Service, Signal
from gi.repository import Gio, GLib
from loguru import logger

from hyprbar.process import StreamProcess

# unit separator: never appears in real metadata, so the fields split cleanly
SEP = "\x1f"
FORMAT = SEP.join(
    [
        "{{playerName}}",
        "{{status}}",
        "{{title}}",
        "{{artist}}",
        "{{album}}",
        "{{mpris:artUrl}}",
        "{{mpris:length}}",
    ]
)

RETRY_DELAY = 3000
POSITION_INTERVAL = 1000  # ms between position polls while playing


class PlayerService(Service):
    """Emits `changed` when the track, status or position changes.

    The current state is read from the public attributes (`status`, `title`,
    `artist`, `album`, `art_url`, `length`, `position`, `player_name`).
    """

    @Signal
    def changed(self) -> None: ...

    def __init__(self):
        super().__init__()
        self.status = "Stopped"
        self.title = ""
        self.artist = ""
        self.album = ""
        self.art_url = ""
        self.length = 0.0  # seconds
        self.position = 0.0  # seconds
        self.player_name = ""
        self._stream: StreamProcess | None = None
        self._position_id = 0

        if not GLib.find_program_in_path("playerctl"):
            logger.warning("[player] playerctl isn't installed: no player controls")
            return
        self._follow()

    # metadata stream

    def _follow(self) -> None:
        try:
            self._stream = StreamProcess(
                ["playerctl", "-F", "metadata", "--format", FORMAT],
                self._on_data,
                self._on_exit,
            )
        except OSError as e:
            logger.warning(f"[player] can't follow metadata: {e}")

    def _on_data(self, data: bytes) -> None:
        for line in data.decode("utf-8", "replace").splitlines():
            fields = line.split(SEP)
            if len(fields) < 7:
                continue
            (
                self.player_name,
                self.status,
                self.title,
                self.artist,
                self.album,
                self.art_url,
                length_us,
            ) = fields[:7]
            try:
                self.length = max(int(length_us) / 1e6, 0.0)
            except ValueError:
                self.length = 0.0
            self._watch_position()
            self.changed()

    def _watch_position(self) -> None:
        if self.status == "Playing":
            if not self._position_id:
                self._position_id = GLib.timeout_add(
                    POSITION_INTERVAL, self._poll_position
                )
        elif self._position_id:
            GLib.source_remove(self._position_id)
            self._position_id = 0

    def _poll_position(self) -> bool:
        try:
            process = Gio.Subprocess.new(
                ["playerctl", "position"],
                Gio.SubprocessFlags.STDOUT_PIPE | Gio.SubprocessFlags.STDERR_SILENCE,
            )
            process.communicate_utf8_async(None, None, self._on_position)
        except GLib.Error:
            pass
        return GLib.SOURCE_CONTINUE

    def _on_position(self, process, result) -> None:
        try:
            ok, output, _ = process.communicate_utf8_finish(result)
            if ok:
                self.position = max(float(output.strip()), 0.0)
                self.changed()
        except (GLib.Error, ValueError):
            pass

    def _on_exit(self) -> None:
        self._stream = None
        if self._position_id:
            GLib.source_remove(self._position_id)
            self._position_id = 0
        logger.warning("[player] playerctl stopped, retrying")
        GLib.timeout_add(RETRY_DELAY, self._retry)

    def _retry(self) -> bool:
        self._follow()
        return GLib.SOURCE_REMOVE

    # controls

    def _command(self, *args: str) -> None:
        try:
            process = Gio.Subprocess.new(
                ["playerctl", *args],
                Gio.SubprocessFlags.STDOUT_SILENCE | Gio.SubprocessFlags.STDERR_SILENCE,
            )
        except GLib.Error as e:
            logger.warning(f"[player] playerctl {args}: {e}")
            return
        process.wait_async(None, self._on_command_done)

    def _on_command_done(self, process, result) -> None:
        try:
            process.wait_finish(result)
        except GLib.Error:
            pass

    def play_pause(self) -> None:
        self._command("play-pause")

    def next(self) -> None:
        self._command("next")

    def previous(self) -> None:
        self._command("previous")

    def seek(self, seconds: float) -> None:
        self._command("position", f"{max(seconds, 0.0):.3f}")
