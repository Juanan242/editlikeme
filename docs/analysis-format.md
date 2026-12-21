# `analysis.json`

`editlikeme analyze` prepares raw footage so an agent can decide what to keep.

```
editlikeme analyze part1.mkv part2.mkv --out my-analysis --language es
```

Give the files in the order they have on the timeline. Every time in the
result is in **seconds from the start of the timeline**: the first file starts
at 0 and the next one where the previous one ends.

It needs `ffmpeg` and `ffprobe` on your `PATH`. Transcription runs on your
computer with Whisper through `sherpa-onnx`:

```
pip install "editlikeme[transcribe]"
```

The first run downloads the speech model once from the public sherpa-onnx
releases (`--model tiny|base|small|medium|turbo`, `small` by default) and keeps
it in `~/.cache/editlikeme/models` (`%LOCALAPPDATA%\editlikeme\models` on
Windows; set `EDITLIKEME_CACHE` to change it). Use `--no-transcribe` to only
find silences.

Your footage is never changed. Audio copies used for the analysis are written
to `<out>/work/`.

## Fields

| Field | Meaning |
|---|---|
| `format` | Version of this format (`1`). |
| `settings` | `noise_db` and `min_silence` used to find silences. |
| `inputs` | One entry per file, in order: `file`, `duration`, `offset` (where it starts on the timeline) and `audio_streams`. |
| `scenes` | One entry per file with a picture, in the same order as `inputs`: `input` and `changes`, a list of `{"time": s, "score": 0-1}`. Absent with `--no-scenes`. |
| `audio` | One entry per audio stream of each file: `input` (index in `inputs`), `stream`, `silences`, `speech` and `transcript`. |

A scene change is a frame that differs sharply from the one before (a cut or a
camera change). `time` is the exact frame. The score is how big the change is;
only changes above `scene_threshold` (0.3 in `settings`) are listed. To stay
fast on long recordings it first looks at 4 small pictures per second and then
checks every frame only around each candidate. A fade or a slow dissolve is
not a sharp change and is usually missed.

`silences` and `speech` are lists of `{"start": s, "end": s}`. A silence is
sound quieter than −35 dB for at least 0.25 s. `speech` is what lies between
silences (any sound, not only voices).

`transcript` is a list of `{"start", "end", "text"}`, or `null` with
`--no-transcribe`. Each line covers one stretch with sound, plus 0.15 s on each
side; stretches longer than 28 s are cut in equal parts.

Several audio streams (for example game and microphone from OBS) give several
entries in `audio`, one per stream.
