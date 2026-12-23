---
name: editlikeme
description: Edit a video the way the user edits, with EditLikeMe and DaVinci Resolve. Use when the user asks to learn their editing style, edit raw footage like they do, or review what they changed in your edit.
---

# Edit like the creator

`editlikeme` reads and writes DaVinci Resolve timelines (`.drt`). You decide
what to cut; it builds the timeline. Talk to the user in their language.

If the `editlikeme` command is missing, install it (Python 3.10 or newer):

```bash
git clone https://github.com/Juanan242/editlikeme.git
pip install -e "./editlikeme[transcribe]"
```

`analyze` also needs ffmpeg on `PATH`. The formats of the files are in the
`docs/` folder of that repository: read `plan-format.md` before your first plan.

## Rules that always apply

- Never overwrite the user's footage, projects or timelines. Write into new
  folders. Ask before using `--force`.
- Ask for files you do not have. The user exports a timeline with
  *File > Export > Timeline* (`.drt`).
- The style folder holds a copy of their timeline. Never commit or share it.
- When you are not sure about a cut or a phrase, keep your edit reversible and
  add a marker instead of guessing.

## 1. Learn the style (once, or when their style changes)

Ask for a finished timeline they are happy with.

```bash
editlikeme learn finished.drt --out my-style
```

`edit` can only use transitions, titles, sounds and overlays that this
timeline has. If the user or their rules ask for one that is missing, ask for a
finished timeline that has it.

Read `my-style/style.json` and tell the user in a few lines what you found:
transitions, titles, sounds, overlays and outro. Ask what is wrong or missing.

## 2. Edit new footage

Ask them to put the raw files on a new timeline, in the project where they want
the result, and export it as `raw.drt`.

`edit` keeps the audio that timeline has. If one audio stream of the recording
is a mix that already contains their voice, tell them before exporting: the
separated voice and game files must be on the timeline, or muting a phrase on
the voice track will not silence it.

To separate them, list the streams with `ffprobe footage.mkv`. If stream 0 is
the mix and stream 1 the voice alone:

```bash
ffmpeg -i footage.mkv -map 0:a:1 voice.wav
ffmpeg -i footage.mkv -filter_complex "[0:a:1]volume=-1[v];[0:a:0][v]amix=inputs=2:normalize=0" game.wav
```

Check by numbers or by asking the user that `game.wav` has no voice left.

```bash
editlikeme analyze footage.mkv --out my-analysis --language en
```

Give several files in the order they have on the timeline, and pass the spoken
language. If the transcript has many wrong words, run it again with
`--model turbo`, and do not cut or mute on doubtful text alone. Then:

1. Read `my-style/style.json`, `my-analysis/analysis.json` and, if it exists,
   `my-style/rules.json`. Every rule there is something they corrected before.
2. A silence in `analysis.json` is a candidate, not a decision. Look at frames
   (ffmpeg) before cutting a stretch where something may happen on screen.
3. Write `plan.json`. All times are seconds in the raw timeline. If a title
   style has `uppercase: true`, write its text in capitals.
4. Build the timeline:

```bash
editlikeme edit raw.drt --plan plan.json --style my-style --analysis my-analysis/analysis.json --out my-edit
```

Read the warnings it prints and tell the user about them.

Then tell them how to import: *File > Import > Timeline* for
`my-edit/edited.drt`; for the markers, right-click that timeline in the Media
Pool, *Timelines > Import > Timeline Markers from EDL*, and pick
`my-edit/markers.edl`. Say what you were not sure about. Do not say it looks
right in DaVinci unless you have seen it there.

## 3. Review their changes

When they have finished, ask for their final version exported as `.drt`.

```bash
editlikeme review my-edit/edited.drt final.drt --markers my-edit/markers.edl --out my-review
```

Read `my-review/review.json`. Ask why they made the important changes, grouped
so that it is a few questions, not one per change. For each answer, ask whether
it is how they want it from now on or only for this video. Save only the first
kind:

```bash
editlikeme remember "Put the first title at the very start" --why "it can be read at once" --style my-style
```
