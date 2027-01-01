from typing import get_args

from pinball.physics import Event
from pinball.rules import Cue
from pinball.sound import SAMPLE_RATE, SOUNDS, Tone, build_samples


def test_every_event_and_cue_has_a_sound():
    assert set(SOUNDS) == {*get_args(Event.__value__), *Cue}


def test_every_sound_can_be_built():
    for tones in SOUNDS.values():
        assert max(build_samples(tones)) > 1000


def test_samples_have_the_length_of_the_tones():
    tone = Tone(start_hz=440, end_hz=440, seconds=0.5, volume=1.0, noise=0.0)
    assert len(build_samples((tone, tone))) == SAMPLE_RATE
