"""Rules learned from the creator's corrections, kept next to ``style.json``.

After a ``review`` the agent asks the creator why they made the important
changes and saves the answers here with ``editlikeme remember``. ``edit`` prints
them, and the agent reads them before it writes the next plan.
"""

from __future__ import annotations

import json
from datetime import date
from pathlib import Path

__all__ = ["RULES_NAME", "RulesError", "add_rule", "load_rules"]

RULES_NAME = "rules.json"
FORMAT_VERSION = 1


class RulesError(Exception):
    """``rules.json`` cannot be used."""


def load_rules(style_dir: str | Path) -> list[dict]:
    """The rules of a style; an empty list if there are none yet."""
    path = Path(style_dir) / RULES_NAME
    if not path.exists():
        return []
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        rules = data["rules"]
        if data["format"] != FORMAT_VERSION or not all(isinstance(r["rule"], str) for r in rules):
            raise RulesError(f"{path} is not a rules file this version understands")
    except (json.JSONDecodeError, KeyError, TypeError) as error:
        raise RulesError(f"{path} is not a valid rules file: {error}") from error
    return rules


def add_rule(style_dir: str | Path, rule: str, why: str = "") -> list[dict]:
    """Save a rule (replacing one with the same text) and return all of them."""
    rule, why = rule.strip(), why.strip()
    if not rule:
        raise RulesError("the rule is empty")
    directory = Path(style_dir)
    if not directory.is_dir():
        raise RulesError(f"{directory} is not a style folder; run `editlikeme learn` first")
    rules = [r for r in load_rules(directory) if r["rule"] != rule]
    rules.append({"rule": rule, "why": why, "added": date.today().isoformat()})
    data = {"format": FORMAT_VERSION, "rules": rules}
    (directory / RULES_NAME).write_text(
        json.dumps(data, indent=2, ensure_ascii=False) + "\n", encoding="utf-8"
    )
    return rules
