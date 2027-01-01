"""A dot-matrix display with its own font."""

from functools import cache

import pygame

from pinball.mesh import Color

_FONT = {
    "A": "0E 11 11 1F 11 11 11",
    "B": "1E 11 11 1E 11 11 1E",
    "C": "0E 11 10 10 10 11 0E",
    "D": "1E 11 11 11 11 11 1E",
    "E": "1F 10 10 1E 10 10 1F",
    "F": "1F 10 10 1E 10 10 10",
    "G": "0E 11 10 17 11 11 0F",
    "H": "11 11 11 1F 11 11 11",
    "I": "0E 04 04 04 04 04 0E",
    "J": "07 02 02 02 02 12 0C",
    "K": "11 12 14 18 14 12 11",
    "L": "10 10 10 10 10 10 1F",
    "M": "11 1B 15 15 11 11 11",
    "N": "11 19 15 13 11 11 11",
    "O": "0E 11 11 11 11 11 0E",
    "P": "1E 11 11 1E 10 10 10",
    "Q": "0E 11 11 11 15 12 0D",
    "R": "1E 11 11 1E 14 12 11",
    "S": "0F 10 10 0E 01 01 1E",
    "T": "1F 04 04 04 04 04 04",
    "U": "11 11 11 11 11 11 0E",
    "V": "11 11 11 11 11 0A 04",
    "W": "11 11 11 15 15 1B 11",
    "X": "11 11 0A 04 0A 11 11",
    "Y": "11 11 0A 04 04 04 04",
    "Z": "1F 01 02 04 08 10 1F",
    "0": "0E 11 13 15 19 11 0E",
    "1": "04 0C 04 04 04 04 0E",
    "2": "0E 11 01 06 08 10 1F",
    "3": "1E 01 01 0E 01 01 1E",
    "4": "02 06 0A 12 1F 02 02",
    "5": "1F 10 1E 01 01 11 0E",
    "6": "0E 10 10 1E 11 11 0E",
    "7": "1F 01 02 04 08 08 08",
    "8": "0E 11 11 0E 11 11 0E",
    "9": "0E 11 11 0F 01 01 0E",
    ",": "00 00 00 00 0C 04 08",
    ".": "00 00 00 00 00 0C 0C",
    ":": "00 0C 0C 00 0C 0C 00",
    "!": "04 04 04 04 04 00 04",
    "(": "02 04 08 08 08 04 02",
    ")": "08 04 02 02 02 04 08",
    "/": "01 01 02 04 08 10 10",
    "-": "00 00 00 1F 00 00 00",
}
"""Seven rows of five dots for each character."""
_SPACE = 3
_DOT_GAP = 0.42
"""Brightness of the gaps between the dots."""


class DotDisplay:
    def __init__(self, columns: int, rows: int, pitch: int, unlit: Color) -> None:
        """The pitch is the distance between two dots in pixels."""
        self._dots = pygame.Surface((columns, rows))
        self._unlit = unlit
        self._size = columns * pitch, rows * pitch
        self._grid = pygame.Surface(self._size)
        gap = round(255 * _DOT_GAP)
        self._grid.fill((gap, gap, gap))
        for x in range(columns):
            for y in range(rows):
                self._grid.fill((255, 255, 255), (x * pitch, y * pitch, pitch - 1, pitch - 1))
        self.clear()

    def clear(self) -> None:
        self._dots.fill(self._unlit)

    def fill(self, color: Color, area: tuple[int, int, int, int]) -> None:
        self._dots.fill(color, area)

    def write(self, text: str, x: int, y: int, scale: int, color: Color) -> None:
        for character in text.upper():
            if character != " ":
                self._dots.blit(_glyph(character, scale, color), (x, y))
            x += _advance(character) * scale

    def write_centered(self, text: str, y: int, scale: int, color: Color) -> None:
        self.write(text, (self._dots.width - text_width(text, scale)) // 2, y, scale, color)

    def write_right(self, text: str, right: int, y: int, scale: int, color: Color) -> None:
        self.write(text, right - text_width(text, scale), y, scale, color)

    def wrap(self, text: str) -> list[str]:
        """Split the text into lines that fit the display at scale 1."""
        lines = [""]
        for word in text.split():
            longer = f"{lines[-1]} {word}".strip()
            if text_width(longer, 1) <= self._dots.width - 4:
                lines[-1] = longer
            else:
                lines.append(word)
        return lines

    def draw(self, target: pygame.Surface, position: tuple[int, int]) -> None:
        picture = pygame.transform.scale(self._dots, self._size)
        picture.blit(self._grid, (0, 0), special_flags=pygame.BLEND_RGB_MULT)
        target.blit(picture, position)


def text_width(text: str, scale: int) -> int:
    return (sum(_advance(character) for character in text.upper()) - 1) * scale


@cache
def _rows(character: str) -> tuple[int, ...]:
    return tuple(int(row, 16) for row in _FONT[character].split())


@cache
def _columns(character: str) -> tuple[int, int]:
    """Return the first column and the width. All digits have the full width."""
    if character.isdigit():
        return 0, 5
    used = 0
    for row in _rows(character):
        used |= row
    first = 5 - used.bit_length()
    last = 4 - ((used & -used).bit_length() - 1)
    return first, last - first + 1


def _advance(character: str) -> int:
    return _SPACE if character == " " else _columns(character)[1] + 1


@cache
def _glyph(character: str, scale: int, color: Color) -> pygame.Surface:
    first, width = _columns(character)
    glyph = pygame.Surface((width * scale, 7 * scale))
    glyph.set_colorkey((0, 0, 0))
    for y, row in enumerate(_rows(character)):
        for x in range(width):
            if row >> (4 - first - x) & 1:
                glyph.fill(color, (x * scale, y * scale, scale, scale))
    return glyph
