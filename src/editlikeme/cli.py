"""Command line interface."""

from __future__ import annotations

import argparse
import json
import sys
from collections.abc import Sequence
from pathlib import Path

from editlikeme import __version__
from editlikeme.analyze import analyze_audio, analyze_scenes, write_analysis
from editlikeme.drt import Drt, DrtError
from editlikeme.edit import build_edit, write_edit
from editlikeme.media import MediaError
from editlikeme.plan import PlanError, load_plan
from editlikeme.review import read_markers, review, write_review
from editlikeme.rules import RULES_NAME, RulesError, add_rule, load_rules
from editlikeme.style import write_style
from editlikeme.transcribe import MODELS, SherpaTranscriber, TranscribeError

COMMANDS = {
    "learn": "Learn your editing style from a timeline you already edited (.drt).",
    "edit": "Edit raw footage in your style and write a timeline to import (.drt).",
    "analyze": "Find silences, speech and what is said in raw footage (analysis.json).",
    "review": "Compare the edit with your final version and learn from your changes.",
    "remember": "Save a rule about how you edit, so the next edit follows it.",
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
        if name == "analyze":
            sub.add_argument("files", nargs="+", type=Path, help="raw files, in timeline order")
            sub.add_argument(
                "--out", type=Path, default=Path("editlikeme-analysis"), help="output folder"
            )
            sub.add_argument("--no-scenes", action="store_true", help="skip picture changes")
            sub.add_argument("--no-transcribe", action="store_true", help="only find silences")
            sub.add_argument(
                "--language", default="", help="spoken language, e.g. es (default: detect)"
            )
            sub.add_argument("--model", default="small", choices=MODELS, help="speech model size")
        if name == "edit":
            sub.add_argument("raw", type=Path, help="the raw timeline, a .drt from your project")
            sub.add_argument("--plan", type=Path, required=True, help="plan.json")
            sub.add_argument("--style", type=Path, required=True, help="folder made by `learn`")
            sub.add_argument("--analysis", type=Path, help="analysis.json, to check the plan fits")
            sub.add_argument(
                "--out", type=Path, default=Path("editlikeme-edit"), help="output folder"
            )
            sub.add_argument("--fps", type=float, help="timeline frame rate, if not in the style")
            sub.add_argument("--force", action="store_true", help="overwrite earlier output")
        if name == "review":
            sub.add_argument("edited", type=Path, help="edited.drt that `edit` produced")
            sub.add_argument("final", type=Path, help="your final version, exported as .drt")
            sub.add_argument("--markers", type=Path, help="markers.edl that `edit` produced")
            sub.add_argument(
                "--out", type=Path, default=Path("editlikeme-review"), help="output folder"
            )
            sub.add_argument("--fps", type=float, help="timeline frame rate, if not the media's")
        if name == "remember":
            sub.add_argument("rule", help="what to do next time")
            sub.add_argument("--why", default="", help="the reason")
            sub.add_argument("--style", type=Path, required=True, help="folder made by `learn`")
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


def _analyze(args: argparse.Namespace) -> int:
    try:
        transcriber = None
        if not args.no_transcribe:
            transcriber = SherpaTranscriber(args.model, args.language)
        analysis = analyze_audio(args.files, args.out / "work", transcriber=transcriber)
        if not args.no_scenes:
            analyze_scenes(analysis)
        path = write_analysis(analysis, args.out)
    except (MediaError, TranscribeError, OSError) as error:
        print(f"editlikeme analyze: {error}", file=sys.stderr)
        return 1
    print(f"Saved the analysis to {path}")
    return 0


def _edit(args: argparse.Namespace) -> int:
    try:
        for rule in load_rules(args.style):
            why = f" (why: {rule['why']})" if rule.get("why") else ""
            print(f"rule: {rule['rule']}{why}")
        duration = None
        if args.analysis:
            inputs = json.loads(args.analysis.read_text(encoding="utf-8"))["inputs"]
            duration = sum(entry["duration"] for entry in inputs)
        result = build_edit(
            Drt.read(args.raw), load_plan(args.plan), args.style, fps=args.fps, duration=duration
        )
        written = write_edit(result, args.out, overwrite=args.force)
    except (DrtError, PlanError, RulesError, OSError, KeyError, json.JSONDecodeError) as error:
        print(f"editlikeme edit: {error}", file=sys.stderr)
        return 1
    for warning in result.warnings:
        print(f"warning: {warning}", file=sys.stderr)
    for path in written:
        print(f"Wrote {path}")
    return 0


def _review(args: argparse.Namespace) -> int:
    try:
        edited, final = Drt.read(args.edited), Drt.read(args.final)
        markers = None
        if args.markers:
            fps = round(args.fps or _media_fps(edited))
            markers = read_markers(args.markers, fps)
        result = review(edited, final, fps=args.fps, markers=markers)
        path = write_review(result, args.out)
    except (DrtError, OSError) as error:
        print(f"editlikeme review: {error}", file=sys.stderr)
        return 1
    for line in result["summary"]:
        print(line)
    print(f"Saved the review to {path}")
    return 0


def _media_fps(drt: Drt) -> float:
    for track in drt.video_tracks:
        for item in track:
            if item.source_fps:
                return item.source_fps
    raise DrtError("the frame rate is unknown; pass --fps")


def _remember(args: argparse.Namespace) -> int:
    try:
        rules = add_rule(args.style, args.rule, args.why)
    except (RulesError, OSError) as error:
        print(f"editlikeme remember: {error}", file=sys.stderr)
        return 1
    print(f"Saved. {len(rules)} rule(s) in {args.style / RULES_NAME}")
    return 0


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
    if args.command == "review":
        return _review(args)
    if args.command == "remember":
        return _remember(args)
    if args.command == "edit":
        return _edit(args)
    if args.command == "analyze":
        return _analyze(args)
    if args.command == "learn":
        return _learn(args)
    return 0
