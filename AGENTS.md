# EditLikeMe

Python CLI and agent skill that learns how a creator edits, edits new raw footage in that style, and writes DaVinci Resolve timelines (`.drt`) that import into the free version with native transitions and titles.

These are the rules for any AI coding agent (Claude Code, Codex, Cursor and others) working in this repository.
Python CLI and agent skill that learns how a creator edits, edits new raw footage in that style, and writes DaVinci Resolve timelines (`.drt`) that import into the free version with native transitions and titles.
## Commands

To be filled in with the first code: install, run tests, lint.

## Rules, and why

- Write code, comments, docs, commits and pull requests in English, because the project is meant for an international audience.
- One issue per pull request, on a branch named `feat/<issue>-<slug>`, `fix/<issue>-<slug>` or `chore/<slug>`. Small pull requests are reviewed faster.
- Changes to `.drt` reading or writing need a test with a fixture. A silently corrupted timeline is the worst failure this tool can have, and only a test catches it.
- `.drt` code uses the standard library only, so the core stays easy to install and audit.
- Never overwrite the user's source `.drt` or media, and write only inside the output folder the user chose. This is covered by tests, so keep them passing rather than working around them.
- Do not edit tests in `tests/acceptance/` to make a change pass. If a test looks wrong, say so and ask.
- Merging and publishing are the maintainer's job: do not merge pull requests or publish packages.

## Checked by CI, not by memory

CI fails the pull request if it finds real media, personal paths (such as `C:/Users/`), channel names or credentials in the diff. Fixtures use neutral paths such as `C:/media/clip01.mkv`.
