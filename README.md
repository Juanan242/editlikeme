<p align="center">
  <img src="docs/assets/banner.svg" alt="EditLikeMe: teach your AI agent to edit like you" width="100%">
</p>

<p align="center">
  <a href="https://github.com/Juanan242/editlikeme/actions/workflows/tests.yml"><img src="https://github.com/Juanan242/editlikeme/actions/workflows/tests.yml/badge.svg" alt="Tests"></a>
  <img src="https://img.shields.io/badge/DaVinci%20Resolve-free%20version-ff6b6b" alt="Works with the free version of DaVinci Resolve">
  <img src="https://img.shields.io/badge/python-3.10%2B-4f7cff" alt="Python 3.10 or newer">
  <a href="LICENSE"><img src="https://img.shields.io/badge/license-MIT-2fbf8f" alt="MIT licence"></a>
</p>

<p align="center">
  <b>Show it one video you edited. Your agent edits the next one your way.</b>
</p>

<p align="center">
  <img src="docs/assets/timeline.svg" alt="Illustration: raw footage is cut, then titles, transitions, sounds and overlays are added" width="100%">
  <br><sub>Illustration of one edit</sub>
</p>

## ⚡ Try it

Paste this into Claude Code, Codex, Cursor or any agent that can run commands:

```text
Set up https://github.com/Juanan242/editlikeme for me and read its README and docs.
Then learn my editing style from a finished timeline and help me edit my next video.
Tell me what to export from DaVinci Resolve, and ask me when you are not sure.
```

## 🔁 How it works

<p align="center">
  <img src="docs/assets/loop.svg" alt="Learn, edit, review, and keep the rules for next time" width="100%">
</p>

## ✨ Why EditLikeMe

| | |
|---|---|
| 🎬 **Stays editable** | Real DaVinci transitions and titles, not generic ones |
| 🆓 **No Studio licence** | You import and export the files yourself |
| 🧠 **Learns from your fixes** | It asks why and saves the answer as a rule |
| 🔒 **Local tool** | Your footage is never uploaded or overwritten by it |

<details>
<summary><b>🛠️ Install and run the commands yourself</b></summary>

<br>

You need Python 3.10 or newer, and [ffmpeg](https://ffmpeg.org/) for `analyze`.

```bash
git clone https://github.com/Juanan242/editlikeme.git
cd editlikeme
pip install -e ".[transcribe]"
```

In DaVinci Resolve, export a timeline with *File > Export > Timeline* (`.drt`).
The raw timeline must come from the project where you will import the result.

```bash
editlikeme learn finished.drt --out my-style
editlikeme analyze footage.mkv --out my-analysis --language en
# your agent writes plan.json from those two folders
editlikeme edit raw.drt --plan plan.json --style my-style --out my-edit
editlikeme review my-edit/edited.drt final.drt --out my-review
editlikeme remember "Keep the reaction after a KO" --style my-style
```

Import `my-edit/edited.drt` with *File > Import > Timeline*. For its markers,
right-click that timeline in the Media Pool and choose
*Timelines > Import > Timeline Markers from EDL*.

Formats: [style](docs/style-format.md) · [analysis](docs/analysis-format.md) ·
[plan](docs/plan-format.md) · [review](docs/review-format.md)

</details>

<details>
<summary><b>🚧 Early version: what it does not do yet</b></summary>

<br>

- Tested with DaVinci Resolve 21.0.2 on Windows. macOS has not been tried.
- It does not separate voice from game sound or change volume.
- Frame rates must be whole numbers (not 29.97 or 59.94).
- `review` does not report reordered clips or changed markers.
- It does not render or upload videos.
- What your agent reads, such as the transcript, goes to that agent's provider.
  The style folder holds a copy of your timeline, so keep it private.

</details>

## 🤝 Contributing

Bug reports and small pull requests are welcome: see [CONTRIBUTING.md](CONTRIBUTING.md).

<sub>[MIT](LICENSE) licence. Not affiliated with Blackmagic Design.</sub>
