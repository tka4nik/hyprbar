# hyprbar

A status bar for Hyprland, built on [Fabric](https://github.com/Fabric-Development/fabric).
Colours come from pywal.

## Setup

```sh
export PYTHONNOUSERSITE=1
python3 -m venv --system-site-packages .venv   # uses Fedora's PyGObject
.venv/bin/pip install -r requirements.txt
```

## Running

```sh
./run.sh          # normal
./run.sh --dev    # debug logging, restarts when a .py file changes
./ctl.sh          # list actions
./ctl.sh reload   # restart (call an action, e.g. from a Hyprland keybind)
./ctl.sh island   # expand/collapse the music player
```

What happens when a file changes:

| Changed | Effect |
|---|---|
| `styles/**/*.css`, pywal colours | Applied live. Invalid CSS keeps the previous style |
| `config.toml` | The bar restarts. An invalid file is logged and ignored |
| `hyprbar/**/*.py` | The bar restarts, with `--dev` only |

## Configuration

`config.toml` has a `[bar]` section and one optional section per widget.

| `[bar]` option | Meaning |
|---|---|
| `left`, `center`, `right` | Widget names, in order |
| `height` | Minimum height in pixels |
| `margin` | `[top, right, bottom, left]` in pixels |
| `spacing` | Gap between widgets in pixels |

The `[island]` section turns on the island: the time, floating over the middle of
the bar, with a waveform while sound is playing (needs `cava`, `pactl` and `pw-dump`).

| `[island]` option | Meaning |
|---|---|
| `time_format` | A strftime format |
| `waveform` | `"both"`, `"left"`, `"right"` of the time, or `"off"` to show only the time |
| `bars` | Number of bars per side |
| `silence_delay` | Seconds of silence before the waveform goes away |
| `audio_source` | cava's source. `"auto"` follows the default output |
| `fps` | Waveform frames per second. Lower saves CPU but is choppier |

Clicking the island (or `./ctl.sh island`, or a keybind to that action) expands it
into a music player. The player reads the active MPRIS player through `playerctl`.

| `[player]` option | Meaning |
|---|---|
| `show_album_art` | Show the cover art (`true`) or only text and controls (`false`) |

| Widget | Options |
|---|---|
| `workspaces` | `persistent`: how many to always show. `dot_size`, `pill_width`, `gap` in pixels. `invert_scroll` |
| `clock` | `formats`: list of [strftime](https://docs.python.org/3/library/time.html#time.strftime) formats, clicking cycles through them. `interval` in ms |

## Adding a widget

1. Create a file in `hyprbar/widgets/`. It is found automatically.

   ```python
   from fabric.widgets.label import Label

   from hyprbar.registry import widget


   @widget("hello")
   class Hello(Label):
       def __init__(self, text: str = "hello"):
           super().__init__(label=text)
   ```

2. Add it to `config.toml`. The named `__init__` parameters are its options.

   ```toml
   [bar]
   right = ["hello"]

   [widgets.hello]
   text = "hi"
   ```

3. Optionally style it in `styles/widgets/hello.css`, as `#hello`.

A widget that fails is logged and left out; the rest of the bar still loads.

Conventions:

- Use the semantic colours at the top of `styles/base.css` (`--text`, `--accent`...),
  not `--wal-*`.
- Animate custom drawing with `Spring` and `Animator` from `hyprbar/animation.py`.
- Data that more than one widget needs belongs in `hyprbar/services/`.
- To make something callable from a keybind, decorate a function with
  `@Application.action("name")`.
