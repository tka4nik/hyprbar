"""The sound being played, as bar heights, from cava.

cava costs CPU and keeps the sound card awake even in silence, so it only runs
while some program is playing.
"""

import json
import os
import struct
from pathlib import Path

from fabric.core.service import Service, Signal
from gi.repository import Gio, GLib
from loguru import logger

from hyprbar.process import StreamProcess

# Fedora builds cava without PipeWire input; PipeWire answers to pulse as well
CAVA_CONFIG = """
[general]
bars = {bars}
framerate = {fps}
[input]
method = pulse
source = {source}
[output]
method = raw
raw_target = /dev/stdout
data_format = binary
bit_format = 16bit
channels = stereo
"""
# cava needs over a second to start, so it stays on for a while (in ms) after
# playback stops: resuming or skipping a track then reacts at once
STOP_DELAY = 30_000
RETRY_DELAY = 3000
MAX_FAILURES = 5


def is_playing(item: dict) -> bool:
    """Whether a pw-dump entry is a playback stream that is really running.

    PulseAudio's "corked" flag isn't enough: speech-dispatcher keeps an idle
    stream open that always looks like it is playing.
    """
    info = item.get("info") or {}
    kind = (info.get("props") or {}).get("media.class")
    return kind == "Stream/Output/Audio" and info.get("state") == "running"


class Spectrum(Service):
    """Emits `frame` with (left, right): two lists of `bars` heights from 0 to 1,
    both ordered from bass to treble."""

    @Signal
    def frame(self, left: object, right: object) -> None: ...

    def __init__(self, bars: int, source: str = "auto", fps: int = 60):
        super().__init__()
        self._bars = bars
        self._cava: StreamProcess | None = None
        self._buffer = b""
        self._failures = 0
        self._check_id = 0
        self._stop_id = 0
        self._config = Path(GLib.get_user_runtime_dir(), f"hyprbar-cava-{bars}.ini")
        self._config.write_text(
            CAVA_CONFIG.format(bars=bars * 2, source=source, fps=fps)
        )

        if not GLib.find_program_in_path("cava"):
            logger.warning("[spectrum] cava isn't installed: no waveform")
            return
        self._listen()

    # is anything playing?

    def _listen(self) -> bool:
        try:
            StreamProcess(["pactl", "subscribe"], self._on_event, self._on_listen_exit)
        except OSError as e:
            logger.warning(f"[spectrum] can't watch for playback: {e}")
        else:
            self._check()
        return GLib.SOURCE_REMOVE

    def _on_listen_exit(self) -> None:
        logger.warning("[spectrum] lost the sound server, reconnecting")
        GLib.timeout_add(RETRY_DELAY, self._listen)

    def _on_event(self, data: bytes) -> None:
        # events come in bursts; look once they settle
        if b"sink-input" in data and not self._check_id:
            self._check_id = GLib.timeout_add(100, self._check)

    def _check(self) -> bool:
        self._check_id = 0
        process = Gio.Subprocess.new(
            ["pw-dump"],
            Gio.SubprocessFlags.STDOUT_PIPE | Gio.SubprocessFlags.STDERR_SILENCE,
        )
        process.communicate_utf8_async(None, None, self._on_streams)
        return GLib.SOURCE_REMOVE

    def _on_streams(self, process: Gio.Subprocess, result: Gio.AsyncResult) -> None:
        try:
            _, output, _ = process.communicate_utf8_finish(result)
            playing = any(is_playing(item) for item in json.loads(output))
        except (GLib.Error, ValueError, TypeError, AttributeError) as e:
            logger.warning(f"[spectrum] can't tell what is playing: {e}")
            return
        if playing:
            if self._stop_id:
                GLib.source_remove(self._stop_id)
                self._stop_id = 0
            self._start()
        elif self._cava and not self._stop_id:
            self._stop_id = GLib.timeout_add(STOP_DELAY, self._stop)

    # cava

    def _start(self) -> bool:
        if self._cava is None and self._failures < MAX_FAILURES:
            logger.debug("[spectrum] starting cava")
            self._buffer = b""
            self._cava = StreamProcess(
                ["cava", "-p", os.fspath(self._config)], self._on_data, self._on_exit
            )
        return GLib.SOURCE_REMOVE

    def _stop(self) -> bool:
        logger.debug("[spectrum] stopping cava")
        self._stop_id = 0
        if self._cava:
            self._cava.stop()
            self._cava = None
        self._silence()
        return GLib.SOURCE_REMOVE

    def _on_exit(self) -> None:
        self._cava = None
        self._silence()
        self._failures += 1
        if self._failures < MAX_FAILURES:
            logger.warning("[spectrum] cava stopped, trying again")
            GLib.timeout_add(RETRY_DELAY, self._check)
        else:
            logger.error("[spectrum] cava keeps stopping, giving up")

    def _on_data(self, data: bytes) -> None:
        self._buffer += data
        size = self._bars * 4  # two channels of 16-bit values
        frames = len(self._buffer) // size
        if not frames:
            return
        self._failures = 0
        latest = self._buffer[(frames - 1) * size : frames * size]
        self._buffer = self._buffer[frames * size :]
        heights = [v / 65535 for v in struct.unpack(f"<{self._bars * 2}H", latest)]
        # cava puts the bass of both channels in the middle
        self.frame(heights[: self._bars][::-1], heights[self._bars :])

    def _silence(self) -> None:
        self.frame([0.0] * self._bars, [0.0] * self._bars)
