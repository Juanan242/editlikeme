from pathlib import Path

import pytest

from editlikeme.drt import Drt
from editlikeme.native import Template, add_title, add_transition

FIXTURES = Path(__file__).parent / "fixtures"
BASE = FIXTURES / "base.drt"
TEMPLATE = FIXTURES / "transition_title.drt"
ORIGIN = 216000


@pytest.fixture
def edited(tmp_path) -> Path:
    """A finished-looking edit built from the fixtures: cuts, transitions, titles, sounds, outro."""
    drt, template = Drt.read(BASE), Template.read(TEMPLATE)
    v1 = drt.video_tracks[0]
    first, second = v1.items
    v1.remove(second)
    v1.add_copy_of(first, start=ORIGIN + 180, duration=120)
    v1.add_copy_of(first, start=ORIGIN + 300, duration=120)
    v1.add_copy_of(first, start=ORIGIN + 420, duration=100)
    v1.add_copy_of(second, start=ORIGIN + 520, duration=60)
    push = template.transitions[0]
    add_transition(drt, template, push, 180)
    add_transition(drt, template, push, 300)
    add_transition(drt, template, push, 520, duration=20, centered=False)
    add_title(drt, template, "HELLO THERE", 6, 80)
    add_title(drt, template, "HI", 100, 60)
    drt.video_tracks[1].add_copy_of(first, start=ORIGIN + 200, duration=90)  # a gif-like overlay
    a1, a2 = drt.audio_tracks
    sound = a1.items[0]
    a2.remove(a2.items[0])
    a2.add_copy_of(sound, start=ORIGIN + 165, duration=40)
    a2.add_copy_of(sound, start=ORIGIN + 285, duration=40)
    return drt.save(tmp_path / "edited.drt")
