# `style.json`

`editlikeme learn` reads a timeline you already edited and writes two files in
a folder (`editlikeme-style/` by default):

- `style.json`: what it learned, as plain JSON you can read and change.
- `template.drt`: a copy of the timeline. `edit` clones your real transitions
  and titles from it.

```
editlikeme learn my-edit.drt --out my-style
```

Frame numbers are relative to the start of the timeline. Nothing in
`style.json` repeats what your titles say; it only records how long they are.
`template.drt` is your timeline, so keep the folder private.

## Fields

| Field | Meaning |
|---|---|
| `format` | Version of this format (`1`). |
| `template` | File `edit` clones transitions and titles from. |
| `learned_from` | `resolve_version`, `length_frames`, `fps` (`value` and `source`: `media` or `given`), and the number of items on each track. |
| `cuts` | `clips` on the main video track, `clip_frames` (length spread) and `cuts_per_minute` when the frame rate is known. |
| `transitions` | One entry per transition: `name` (as DaVinci shows it, depends on its language), `type` (internal, for example `Push`), `count`, `duration_frames`, `placement` and `at_frames`. |
| `titles` | One entry per title style and track: `name`, `track`, `count`, `duration_frames`, `characters` (length of the text), `start_frames` and `uppercase` (whether all their text is in capitals). |
| `transition_sounds` | Sounds on a sound-effects track placed at transitions: `name`, `track`, `count`, `duration_frames`, `offset_from_transition_start` and `with_transitions` (how many times next to each transition). |
| `overlays` | Clips on video tracks above the main one that are not titles (gifs, logos): `name`, `track`, `count`, `duration_frames`, `start_frames`. |
| `outro` | The last clip when it comes from a file used nowhere else on the main track: `name`, `duration_frames`, `start_frame`. Otherwise `null`. |

A spread (`duration_frames`, `clip_frames`, `characters`) is
`{"typical": <median>, "min": …, "max": …}`.

`placement` says where a transition sits around the cut it joins:
`centered`, `starts_at_cut` (an outro fade), `ends_at_cut`, `other`, or
`no_cut` when it joins no cut.

## How things are decided

- The main video track is the one with the most footage.
- The frame rate is taken from the media of the main track unless you pass
  `--fps`. The timeline file does not record it.
- An audio track is a sound-effects track when its clips fill less than a
  quarter of the timeline. A sound belongs to a transition when it starts within
  30 frames of it.
