# Contributing to EditLikeMe

Thanks for wanting to help. EditLikeMe is a young project, so bug reports, ideas and small pull requests are all welcome.

## Before you start

- Check the [open issues](https://github.com/Juanan242/editlikeme/issues) to see if someone is already working on it.
- For anything bigger than a small fix, open an issue first so we can agree on the approach.
- Issues labelled `good first issue` are a good place to start.

## Workflow

1. Fork the repository and create a branch from `main`, named after the issue: `feat/12-style-learn`, `fix/31-title-offset`.
2. Make your change, with tests where it makes sense.
3. Run the checks locally (see below).
4. Open a pull request that says `Closes #<issue number>` and explains what changed and how you tested it.
5. Pull requests are merged with squash, so you don't need to tidy up your commits.

Keep each pull request to one issue. Small pull requests get reviewed faster.

## Local setup

The project is written in Python. Setup and test commands will be listed here once the first code lands.

You will also need:

- Python 3.10 or newer
- [ffmpeg](https://ffmpeg.org/) on your `PATH`
- DaVinci Resolve (the free version is enough) to try timelines by hand. The tests do not need it.

## Working with DaVinci Resolve files

- Never commit real projects, raw footage or personal paths. Test fixtures must be small, made up, and free of private data.
- `.drt` files store media paths. Before adding one as a fixture, replace the paths with neutral ones such as `C:/media/clip01.mkv`.

## Using AI coding agents

You are welcome to use Claude Code, Codex, Cursor or any other agent. Please:

- Read [`CLAUDE.md`](CLAUDE.md), which describes the rules for agents in this repository.
- Review the code yourself before opening the pull request. You are responsible for what you submit.

## Code of conduct

This project follows the [Contributor Covenant](CODE_OF_CONDUCT.md). By taking part you agree to follow it.
