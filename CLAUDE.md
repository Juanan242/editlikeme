# EditLikeMe

Python CLI and agent skill that learns how a creator edits, edits new raw footage in that style, and writes DaVinci Resolve timelines (`.drt`) that import into the free version with native transitions and titles.

## Commands

To be filled in with the first code (install, tests, lint).

## Layout

- `src/editlikeme/`: the Python package (CLI: `learn`, `edit`, `review`).
- `skill/`: the agent skill (`SKILL.md` and references).
- `tests/`: tests and small made-up `.drt` fixtures.
- `docs/`: design notes.

## Rules

- Write code, comments, docs, commits and pull requests in English.
- One issue per pull request. Branch names: `feat/<issue>-<slug>`, `fix/<issue>-<slug>`, `chore/<slug>`.
- Every change to `.drt` reading or writing needs a test with a fixture.
- Never commit real media, projects, personal paths, channel names or credentials. Fixtures use neutral paths such as `C:/media/clip01.mkv`.
- Write only inside the output folder the user chose. Never overwrite the user's source `.drt` or media.
- Keep dependencies few: the `.drt` code uses the standard library only.
- Do not add `Co-Authored-By` or other AI attribution lines to commits or pull requests.
