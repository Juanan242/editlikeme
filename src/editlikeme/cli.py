"""Command line interface."""

from __future__ import annotations

import argparse
import sys
from collections.abc import Sequence
from pathlib import Path

from editlikeme import __version__
from editlikeme.drt import Drt, DrtError
from editlikeme.style import write_style

NOT_IMPLEMENTED = 2

COMMANDS = {
    "learn": "Learn your editing style from a timeline you already edited (.drt).",
    "edit": "Edit raw footage in your style and write a timeline to import (.drt).",
    "review": "Compare the edit with your final version and learn from your changes.",
}


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="editlikeme",
        description="Teach your AI agent to edit like you, in free DaVinci Resolve.",
    )
    parser.add_argument("--version", action="version", version=f"%(prog)s {__version__}")
    subparsers = parser.add_subparsers(dest="command", metavar="COMMAND")
    for name, help_text in COMMANDS.items():
        sub = subparsers.add_parser(name, help=help_text, description=help_text)
        if name == "learn":
            sub.add_argument("timeline", type=Path, help="a .drt exported from DaVinci Resolve")
            sub.add_argument(
                "--out",
                type=Path,
                default=Path("editlikeme-style"),
                help="folder for style.json and template.drt (default: editlikeme-style)",
            )
            sub.add_argument("--fps", type=float, help="timeline frame rate, if not the media's")
            sub.add_argument("--force", action="store_true", help="overwrite an existing style")
    return parser


def _learn(args: argparse.Namespace) -> int:
    try:
        path = write_style(Drt.read(args.timeline), args.out, fps=args.fps, overwrite=args.force)
    except (DrtError, OSError) as error:
        print(f"editlikeme learn: {error}", file=sys.stderr)
        return 1
    print(f"Saved your style to {path}")
    return 0


def main(argv: Sequence[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    if args.command is None:
        parser.print_help()
        return 0
    if args.command == "learn":
        return _learn(args)
    print(f"editlikeme {args.command}: not implemented yet.", file=sys.stderr)
    return NOT_IMPLEMENTED
