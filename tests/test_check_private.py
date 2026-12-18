import importlib.util
from pathlib import Path

SCRIPT = Path(__file__).resolve().parent.parent / "scripts" / "check_private.py"
spec = importlib.util.spec_from_file_location("check_private", SCRIPT)
check_private = importlib.util.module_from_spec(spec)
spec.loader.exec_module(check_private)


def test_flags_windows_user_path():
    problems = check_private.check_file("a.py", 'p = "C:\\\\Users\\\\someone\\\\x.mkv"', [])
    assert len(problems) == 1


def test_flags_unix_home_path():
    assert check_private.check_file("a.md", "see /home/someone/videos", [])


def test_neutral_paths_and_mentions_pass():
    text = "Fixtures use C:/media/clip01.mkv. Never commit paths such as `C:/Users/`."
    assert check_private.check_file("AGENTS.md", text, []) == []


def test_media_only_allowed_in_fixtures():
    assert check_private.check_file("clip.mkv", "", [])
    assert check_private.check_file("tests/fixtures/clip.mkv", "", []) == []


def test_private_terms_are_case_insensitive():
    assert check_private.check_file("a.md", "Made by SecretName", ["secretname"])
