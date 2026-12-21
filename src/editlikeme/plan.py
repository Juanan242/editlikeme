"""The plan an agent (or a person) writes for ``editlikeme edit``.

``plan.json`` says what to do with the raw timeline. Every time is in seconds
from the start of the raw timeline, as in ``analysis.json``, before anything is
cut. See ``docs/plan-format.md``.
"""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from pathlib import Path

__all__ = ["MARKER_KINDS", "Marker", "Outro", "Plan", "PlanError", "load_plan"]

FORMAT_VERSION = 1
MARKER_KINDS = {"doubt": "Yellow", "section": "Blue", "title": "Green", "check": "Purple"}
_KEYS = {
    "format",
    "remove",
    "mute",
    "mute_track",
    "transitions",
    "titles",
    "overlays",
    "outro",
    "markers",
}


class PlanError(Exception):
    """The plan cannot be used. The message says what to fix."""


@dataclass(frozen=True)
class Marker:
    time: float
    note: str
    kind: str = "check"


@dataclass(frozen=True)
class Outro:
    transition: str | None = None


@dataclass
class Plan:
    remove: list[tuple[float, float]] = field(default_factory=list)
    mute: list[tuple[float, float]] = field(default_factory=list)
    mute_track: str | None = None
    transitions: list[dict] = field(default_factory=list)
    titles: list[dict] = field(default_factory=list)
    overlays: list[dict] = field(default_factory=list)
    outro: Outro | None = None
    markers: list[Marker] = field(default_factory=list)

    @classmethod
    def from_dict(cls, data: object) -> Plan:
        if not isinstance(data, dict):
            raise PlanError("the plan must be a JSON object")
        if data.get("format") != FORMAT_VERSION:
            raise PlanError(f'the plan needs "format": {FORMAT_VERSION}')
        unknown = set(data) - _KEYS
        if unknown:
            raise PlanError(
                f"unknown keys in the plan: {sorted(unknown)}; allowed: {sorted(_KEYS)}"
            )
        plan = cls(
            remove=_ranges(data.get("remove", []), "remove"),
            mute=_ranges(data.get("mute", []), "mute"),
            mute_track=data.get("mute_track"),
            transitions=[
                _entry(e, "transitions", ["name", "at"]) for e in _list(data, "transitions")
            ],
            titles=[
                _entry(e, "titles", ["text", "start", "duration"]) for e in _list(data, "titles")
            ],
            overlays=[_entry(e, "overlays", ["name", "start"]) for e in _list(data, "overlays")],
            markers=[_marker(e) for e in _list(data, "markers")],
        )
        if data.get("outro"):
            outro = data["outro"]
            if outro is True:
                plan.outro = Outro()
            elif isinstance(outro, dict) and set(outro) <= {"transition"}:
                plan.outro = Outro(outro.get("transition"))
            else:
                raise PlanError('"outro" is true or {"transition": "<name>"}')
        if plan.mute and not plan.mute_track:
            raise PlanError('"mute" needs "mute_track", for example "A2"')
        for entry in plan.titles:
            if not str(entry["text"]).strip():
                raise PlanError("a title has no text")
            _positive(entry["duration"], "a title duration")
        for entry in plan.transitions:
            _number(entry["at"], "a transition time")
            if "duration" in entry:
                _positive(entry["duration"], "a transition duration")
        for entry in [*plan.titles, *plan.overlays]:
            _number(entry["start"], "a start time")
        return plan


def load_plan(path: str | Path) -> Plan:
    try:
        data = json.loads(Path(path).read_text(encoding="utf-8"))
    except FileNotFoundError as error:
        raise PlanError(f"{path} does not exist") from error
    except json.JSONDecodeError as error:
        raise PlanError(f"{path} is not valid JSON: {error}") from error
    return Plan.from_dict(data)


def _list(data: dict, key: str) -> list:
    value = data.get(key, [])
    if not isinstance(value, list):
        raise PlanError(f'"{key}" must be a list')
    return value


def _number(value: object, what: str) -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float)) or value < 0:
        raise PlanError(f"{what} must be a number of seconds, zero or more: {value!r}")
    return float(value)


def _positive(value: object, what: str) -> float:
    number = _number(value, what)
    if number <= 0:
        raise PlanError(f"{what} must be more than zero: {value!r}")
    return number


def _ranges(value: object, key: str) -> list[tuple[float, float]]:
    if not isinstance(value, list):
        raise PlanError(f'"{key}" must be a list')
    found = []
    for item in value:
        if not isinstance(item, dict) or "start" not in item or "end" not in item:
            raise PlanError(f'every item of "{key}" needs "start" and "end": {item!r}')
        start, end = _number(item["start"], "start"), _number(item["end"], "end")
        if end <= start:
            raise PlanError(f'in "{key}", the end must be after the start: {start}-{end}')
        found.append((start, end))
    found.sort()
    for (a_start, a_end), (b_start, _) in zip(found, found[1:], strict=False):
        if b_start < a_end:
            raise PlanError(f'ranges in "{key}" overlap: {a_start}-{a_end} and {b_start}-...')
    return found


def _entry(item: object, key: str, required: list[str]) -> dict:
    if not isinstance(item, dict):
        raise PlanError(f'every item of "{key}" must be an object: {item!r}')
    missing = [name for name in required if name not in item]
    if missing:
        raise PlanError(f'an item of "{key}" is missing {missing}: {item!r}')
    return dict(item)


def _marker(item: object) -> Marker:
    entry = _entry(item, "markers", ["time", "note"])
    kind = entry.get("kind", "check")
    if kind not in MARKER_KINDS:
        raise PlanError(f"unknown marker kind {kind!r}; use one of {sorted(MARKER_KINDS)}")
    if not str(entry["note"]).strip():
        raise PlanError("a marker has no note")
    return Marker(_number(entry["time"], "a marker time"), str(entry["note"]).strip(), kind)
