# `plan.json` and `editlikeme edit`

```
editlikeme edit raw.drt --plan plan.json --style my-style --analysis my-analysis/analysis.json --out my-edit
```

- `raw.drt`: the timeline exported from your DaVinci project with the raw
  footage placed on it, **from the same project where you will import the
  result** (the media is linked by the project).
- `--style`: the folder made by `editlikeme learn`.
- `--analysis`: optional, only used to check the plan belongs to this footage.
- `--fps`: the timeline frame rate, if the style does not know it.

It writes `edited.drt` and, if the plan has markers, `markers.edl` in the
output folder. Nothing it reads is changed. Import `edited.drt` with *File >
Import > Timeline*. For the markers, right-click that timeline in the Media Pool
and choose *Timelines > Import > Timeline Markers from EDL*. (Markers are written as an EDL because DaVinci keeps them in a part of
the `.drt` that cannot be written safely.)

Read `rules.json` in the style folder (see `review-format.md`) before writing a
plan: it holds what the creator corrected before.

## The plan

All times are **seconds in the raw timeline, before anything is cut**, as in
`analysis.json`. `edit` moves them to where they end up after the cuts.

```json
{
  "format": 1,
  "remove": [{"start": 12.5, "end": 14.0}],
  "mute": [{"start": 40.0, "end": 40.6}],
  "mute_track": "A2",
  "transitions": [{"name": "Push", "at": 120.0}],
  "titles": [{"text": "FIRST LINE", "start": 0.1, "duration": 2.0}],
  "overlays": [{"name": "subscribe.gif", "start": 200.0}],
  "outro": {"transition": "Additive Dissolve"},
  "markers": [{"time": 40.0, "note": "is this cut right?", "kind": "doubt"}]
}
```

| Key | Meaning |
|---|---|
| `remove` | Ranges taken out of every track, closing the gap (ripple). |
| `mute`, `mute_track` | Ranges silenced on one audio track only, leaving a gap and moving nothing. |
| `transitions` | `name`: name shown by DaVinci or internal type (`Push`), as in your style. `at`: the cut. Optional `duration` (seconds) and `"sound": false`. Length and placement come from your style; if your style has a sound with that transition, it is added too. |
| `titles` | `text`, `start`, `duration`. Optional `style` (title name). Font and look come from your style. |
| `overlays` | `name` of a clip of your style (a gif), `start`; optional `duration`. Keeps its size and position. |
| `outro` | `true` or `{"transition": name}`: puts your outro at the end. |
| `markers` | `time`, `note` and `kind`: `doubt` (yellow), `section` (blue), `title` (green) or `check` (purple). Use few, only where a person should look. |

A plan with a mistake is refused with a message that says what to fix
(overlapping ranges, an unknown transition, a time after the end, unknown keys).

## Limits

- Whole frame rates only (not 29.97 or 59.94 yet).
- Gifs, sounds and the outro of your style keep their media: `edited.drt`
  lists it even if the raw timeline does not use it. The files must still be
  where they were.
- Video and audio tracks your style needs are added if the raw timeline does
  not have them. A transition sound whose track is taken by the footage goes to
  the next free audio track, or to a new one.
- `edit` keeps the audio the raw timeline has. It cannot separate voice from
  game sound or change volume. If one stream of your recording is a mix that
  already contains your voice, put the separated files on the raw timeline
  before exporting it, or muting a phrase on the voice track will not silence it.
