import shlex
import subprocess
import sys
from pathlib import Path

import pytest

from editlikeme import __version__
from editlikeme.cli import COMMANDS, build_parser, main


def test_version(capsys):
    with pytest.raises(SystemExit) as exit_info:
        main(["--version"])
    assert exit_info.value.code == 0
    assert capsys.readouterr().out.strip() == f"editlikeme {__version__}"


def test_no_command_prints_help(capsys):
    assert main([]) == 0
    out = capsys.readouterr().out
    for name in COMMANDS:
        assert name in out


@pytest.mark.parametrize("command", sorted(COMMANDS))
def test_every_command_explains_itself(command, capsys):
    with pytest.raises(SystemExit) as exit_info:
        main([command, "--help"])
    assert exit_info.value.code == 0
    assert command in capsys.readouterr().out


def test_runs_as_module():
    result = subprocess.run(
        [sys.executable, "-m", "editlikeme", "--version"],
        capture_output=True,
        text=True,
        check=False,
    )
    assert result.returncode == 0
    assert __version__ in result.stdout


def test_the_skill_only_uses_commands_and_options_that_exist():
    skill = (Path(__file__).parents[1] / "skills" / "editlikeme" / "SKILL.md").read_text("utf-8")
    commands = [
        shlex.split(line)
        for line in skill.splitlines()
        if line.startswith("editlikeme ") and not line.startswith("editlikeme `")
    ]
    assert {words[1] for words in commands} == set(COMMANDS)
    parser = build_parser()
    for words in commands:
        parser.parse_args(words[1:])
