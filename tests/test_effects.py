from pinball.effects import Effects
from pinball.physics import BumperHit
from pinball.rules import NudgeTable


def test_a_hit_makes_bubbles_that_go_away():
    effects = Effects()
    effects.show(BumperHit(200.0, 800.0))
    assert effects.bubbles
    effects.advance(1.0)
    assert effects.bubbles == []


def test_a_nudge_shakes_the_picture_and_stops():
    effects = Effects()
    effects.show(NudgeTable(-220.0, 0.0))
    assert effects.shake[0] < 0
    effects.advance(1.0)
    assert effects.shake == (0, 0)
