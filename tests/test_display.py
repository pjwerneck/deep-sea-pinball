import pygame
import pytest

from pinball.display import DotDisplay, text_width
from pinball.rules import RULES, Game, Phase


@pytest.fixture
def display() -> DotDisplay:
    return DotDisplay(128, 64, 3, (0, 0, 0))


def lit_columns(display: DotDisplay) -> list[int]:
    """Return the columns of the display that have a bright dot."""
    picture = pygame.Surface((384, 192))
    display.draw(picture, (0, 0))
    return [
        x for x in range(128) if any(picture.get_at((3 * x, 3 * y))[0] > 200 for y in range(64))
    ]


def objectives() -> list[str]:
    game = Game(RULES)
    texts = []
    for zone in range(len(RULES.zones)):
        for phase in Phase:
            shots = len(RULES.zones[zone].shots) if phase is Phase.SALVAGE else 1
            for shot in range(shots):
                game._go_to(zone, phase, shot)
                texts.append(game.objective)
    return texts


NOTICES = [
    "Careful! One more nudge tilts the table",
    f"Back to the surface! Bonus {RULES.surfacing_bonus:,}",
    "All pearls lit! Ball save is on",
    "Harpoon! The ball stays in play",
    *(f"Treasure! Bonus {RULES.chest_bonus * zone.multiplier:,}" for zone in RULES.zones),
    *(f"Salvage collected! Down to {zone.name}" for zone in RULES.zones),
    *(f"Out of oxygen! Back to {zone.name}" for zone in RULES.zones),
]


@pytest.mark.parametrize("text", [*objectives(), *NOTICES])
def test_every_message_fits_in_three_lines(display, text):
    lines = display.wrap(text)
    assert " ".join(lines) == text
    assert len(lines) <= 3
    for line in lines:
        assert text_width(line, 1) <= 128
        display.write_centered(line, 0, 1, (255, 255, 255))


def test_centered_text_is_in_the_middle(display):
    display.write_centered("SALVAGE", 10, 2, (255, 255, 255))
    columns = lit_columns(display)
    assert columns[0] + columns[-1] == pytest.approx(127, abs=1)


def test_right_aligned_text_ends_at_the_right(display):
    display.write_right("1,000", 100, 10, 1, (255, 255, 255))
    assert lit_columns(display)[-1] == 99


def test_a_character_without_a_picture_is_an_error(display):
    with pytest.raises(KeyError):
        display.write("?", 0, 0, 1, (255, 255, 255))
