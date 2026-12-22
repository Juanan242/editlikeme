# EditLikeMe

**Teach your AI agent to edit like you**, in the free version of DaVinci Resolve.

EditLikeMe learns how you edit from a video you already finished. Your agent
then decides what to cut in new footage, and EditLikeMe builds a timeline with
your own transitions, titles, sounds and overlays, ready to import. You fix
what you don't like, and it remembers why.

- **Native timelines.** It writes DaVinci's own `.drt` format, so transitions
  and titles stay editable instead of turning into generic ones.
- **No Studio licence.** It works with files you import and export by hand, so
  the free version is enough.
- **Local and safe.** Python on your computer. Your project and footage are
  never overwritten.

> **Early version.** Tested with DaVinci Resolve 21.0.2 on Windows. The tests
> also run on Ubuntu. macOS has not been tried.

## How it works

```
 your finished video ──> learn ──> your style
                                       │
 new raw footage ──> analyze ──> your agent writes plan.json
                                       │
                                     edit ──> edited.drt ──> you fix it in DaVinci
                                                                   │
                                  remember <── review <────────────┘
```

| Command | What it does |
|---|---|
| `learn` | Reads a finished timeline: cut rhythm, transitions, titles, transition sounds, overlays and outro. |
| `analyze` | Finds silences, picture changes and what is said in the raw footage (Whisper, on your computer). |
| `edit` | Applies the agent's plan to your raw timeline, in your style. |
| `review` | Compares that edit with your final version and lists what you changed. |
| `remember` | Saves why you changed it, as a rule for next time. |

The cutting decisions are made by the AI agent you already use (Claude Code,
Codex, Cursor or another that can run commands). EditLikeMe gives it the facts
and builds the timeline. It does not call any AI service itself.

## Install

You need Python 3.10 or newer. `analyze` also needs
[ffmpeg](https://ffmpeg.org/) on your `PATH`.

```bash
git clone https://github.com/Juanan242/editlikeme.git
cd editlikeme
pip install -e ".[transcribe]"
```

Leave out `[transcribe]` if you don't want speech recognition. If your system
does not find the `editlikeme` command, use `python -m editlikeme`.

## First edit

To get a `.drt` out of DaVinci Resolve, select a timeline and use
*File > Export > Timeline*.

**1. Teach it your style** with a video you are happy with:

```bash
editlikeme learn my-finished-video.drt --out my-style
```

**2. Prepare the new footage.** In the project where you want the result, put
the raw files on a new timeline and export it as `raw.drt`. Then:

```bash
editlikeme analyze raw-footage.mkv --out my-analysis --language en
```

**3. Ask your agent**, from this folder. For example:

> Read `docs/plan-format.md`, `my-style/style.json`, `my-style/rules.json` if it
> exists and `my-analysis/analysis.json`. Write `plan.json` to edit this footage
> the way I do. Ask me when you are not sure, or add a marker. Then run
> `editlikeme edit raw.drt --plan plan.json --style my-style --out my-edit`.

**4. Import the result.** Use *File > Import > Timeline* for
`my-edit/edited.drt`. For the markers, right-click the new timeline in the Media
Pool and choose *Timelines > Import > Timeline Markers from EDL*, then pick
`my-edit/markers.edl`.

**5. Fix it, then teach it.** Export your final version and compare:

```bash
editlikeme review my-edit/edited.drt final.drt --markers my-edit/markers.edl --out my-review
editlikeme remember "Keep the reaction after a KO" --why "it is the best part" --style my-style
```

## What it does not do yet

- It does not separate voice from game sound or change volume. If one audio
  stream is a mix that already has your voice, put the separated files on the
  raw timeline yourself.
- Frame rates must be whole numbers (30 or 60, not 29.97 or 59.94).
- Markers are imported by hand, from the EDL file.
- `review` does not report clips you reordered or markers you changed.
- It does not render or upload anything.

## Privacy

Your footage stays on your computer, and the speech model runs there too (it is
downloaded once). Whatever your AI agent reads, such as the transcript, goes to
that agent's provider. The style folder holds a copy of your timeline, so keep
it private.

## Formats

[`style.json`](docs/style-format.md) ·
[`analysis.json`](docs/analysis-format.md) ·
[`plan.json`](docs/plan-format.md) ·
[`review.json` and rules](docs/review-format.md)

## Contributing

Bug reports and small pull requests are welcome. See
[CONTRIBUTING.md](CONTRIBUTING.md). Timelines from other DaVinci versions and
from macOS are especially useful, made with test media only.

## Licence

[MIT](LICENSE). Not affiliated with Blackmagic Design.
