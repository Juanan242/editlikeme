"""Fail if tracked files contain personal paths, real media or private terms.

Usage: python scripts/check_private.py

Extra private terms (names, channel names...) can be given as a comma-separated
list in the PRIVATE_TERMS environment variable, so they never have to be written
in the repository itself.
"""

from __future__ import annotations

import os
import re
import subprocess
import sys
from pathlib import Path

PERSONAL_PATH = re.compile(r"(?i)(?:\b[a-z]:[\\/]+users[\\/]+|/home/|/users/)[a-z0-9._-]+[\\/]")
MEDIA_EXTENSIONS = {
    ".mkv",
    ".mp4",
    ".mov",
    ".avi",
    ".webm",
    ".wav",
    ".flac",
    ".mp3",
    ".m4a",
    ".aac",
    ".drp",
    ".drt",
    ".drb",
}
FIXTURES_DIR = "tests/fixtures/"
ALLOWED_PATHS = {"/home/runner/", "/users/runner/"}


def private_terms_from_env() -> list[str]:
    raw = os.environ.get("PRIVATE_TERMS", "")
    return [term.strip().lower() for term in raw.split(",") if term.strip()]


def check_file(path: str, text: str, terms: list[str]) -> list[str]:
    problems = []
    suffix = Path(path).suffix.lower()
    if suffix in MEDIA_EXTENSIONS and not path.startswith(FIXTURES_DIR):
        problems.append(f"{path}: media or project file outside {FIXTURES_DIR}")
    for number, line in enumerate(text.splitlines(), start=1):
        for match in PERSONAL_PATH.finditer(line):
            if match.group(0).lower() not in ALLOWED_PATHS:
                problems.append(f"{path}:{number}: personal path {match.group(0)!r}")
        lowered = line.lower()
        for term in terms:
            if term in lowered:
                problems.append(f"{path}:{number}: private term from PRIVATE_TERMS")
    return problems


def tracked_files(root: Path) -> list[str]:
    output = subprocess.run(
        ["git", "ls-files", "-z"], cwd=root, capture_output=True, check=True
    ).stdout
    return [name for name in output.decode("utf-8").split("\0") if name]


def main() -> int:
    root = Path(__file__).resolve().parent.parent
    terms = private_terms_from_env()
    problems = []
    for path in tracked_files(root):
        try:
            text = (root / path).read_text(encoding="utf-8")
        except (UnicodeDecodeError, FileNotFoundError):
            text = ""
        problems.extend(check_file(path, text, terms))
    for problem in problems:
        print(problem, file=sys.stderr)
    if problems:
        print(f"{len(problems)} problem(s) found.", file=sys.stderr)
        return 1
    print("No personal paths, media or private terms found.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
