import subprocess
import sys

import pytest

from editlikeme import __version__
from editlikeme.cli import COMMANDS, NOT_IMPLEMENTED, main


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


@pytest.mark.parametrize("command", sorted(set(COMMANDS) - {"learn", "analyze", "edit"}))
def test_placeholder_commands_fail_clearly(command, capsys):
    assert main([command]) == NOT_IMPLEMENTED
    assert "not implemented yet" in capsys.readouterr().err


def test_runs_as_module():
    result = subprocess.run(
        [sys.executable, "-m", "editlikeme", "--version"],
        capture_output=True,
        text=True,
        check=False,
    )
    assert result.returncode == 0
    assert __version__ in result.stdout
