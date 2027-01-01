"""Flat pictures in table millimeters, and the way to lay them on the table."""

import math
import random
from collections.abc import Sequence

import pygame

from pinball.mesh import Color, Point, Sprite
from pinball.projection import Camera

PIXELS_PER_MM = 3
_OVERSAMPLE = 3
_JOINTS = 24


class Canvas:
    """A picture seen from straight above. The colors are already multiplied by the alpha."""

    def __init__(self, left: float, right: float, bottom: float, top: float) -> None:
        self.left, self.right = left, right
        self.bottom, self.top = bottom, top
        size = round((right - left) * PIXELS_PER_MM), round((top - bottom) * PIXELS_PER_MM)
        self.image = pygame.Surface(size, pygame.SRCALPHA)

    def blank(self) -> "Canvas":
        """Return an empty canvas for the same area."""
        return Canvas(self.left, self.right, self.bottom, self.top)

    def at(self, x: float, y: float) -> Point:
        return (x - self.left) * PIXELS_PER_MM, (self.top - y) * PIXELS_PER_MM

    def polygon(self, points: Sequence[Point], color: Color) -> None:
        pygame.draw.polygon(self.image, color, [self.at(*point) for point in points])

    def circle(self, center: Point, radius: float, color: Color) -> None:
        pygame.draw.circle(self.image, color, self.at(*center), radius * PIXELS_PER_MM)

    def ring(self, center: Point, radius: float, width: float, color: Color) -> None:
        """Draw a ring. The radius is the outer one."""
        pygame.draw.circle(
            self.image,
            color,
            self.at(*center),
            radius * PIXELS_PER_MM,
            max(round(width * PIXELS_PER_MM), 1),
        )

    def stroke(self, points: Sequence[Point], width: float, color: Color) -> None:
        """Draw a line with round joints and ends."""
        for a, b in zip(points, points[1:]):
            length = math.dist(a, b)
            nx, ny = (a[1] - b[1]) / length * width / 2, (b[0] - a[0]) / length * width / 2
            self.polygon(
                [
                    (a[0] + nx, a[1] + ny),
                    (b[0] + nx, b[1] + ny),
                    (b[0] - nx, b[1] - ny),
                    (a[0] - nx, a[1] - ny),
                ],
                color,
            )
        for point in points:
            self.circle(point, width / 2, color)

    def text(self, text: str, center: Point, height: float, color: Color, angle: float) -> None:
        """Write a centered line of text. The height is for capital letters."""
        font = pygame.font.Font(None, round(height * PIXELS_PER_MM * 1.5))
        image = font.render(text, True, color).premul_alpha()
        image = pygame.transform.rotozoom(image, math.degrees(angle), 1.0)
        area = image.get_rect(center=self.at(*center))
        self.image.blit(image, area, special_flags=pygame.BLEND_PREMULTIPLIED)

    def add(self, other: "Canvas", flags: int) -> None:
        self.image.blit(other.image, (0, 0), special_flags=flags)

    def blurred(self, radius: float) -> "Canvas":
        result = self.blank()
        result.image = blur(self.image, radius * PIXELS_PER_MM)
        return result


def lay_flat(canvas: Canvas, camera: Camera, z: float) -> Sprite:
    """Show the canvas in perspective, as a sheet at height `z`.

    The camera does not turn sideways, so each screen row shows one row of the canvas.
    """
    corners = [
        camera.project(x, y, z)
        for x in (canvas.left, canvas.right)
        for y in (canvas.bottom, canvas.top)
    ]
    left = math.floor(min(x for x, _ in corners))
    top = math.floor(min(y for _, y in corners))
    width = math.ceil(max(x for x, _ in corners)) - left
    height = math.ceil(max(y for _, y in corners)) - top
    source_width, source_height = canvas.image.get_size()
    large = pygame.Surface((width * _OVERSAMPLE, height * _OVERSAMPLE), pygame.SRCALPHA)
    for row in range(height * _OVERSAMPLE):
        y = camera.plane_y(top + (row + 0.5) / _OVERSAMPLE, z)
        source_row = math.floor((canvas.top - y) * PIXELS_PER_MM)
        if not 0 <= source_row < source_height:
            continue
        start = (camera.project(canvas.left, y, z)[0] - left) * _OVERSAMPLE
        end = (camera.project(canvas.right, y, z)[0] - left) * _OVERSAMPLE
        rows = min(2, source_height - source_row)
        source = canvas.image.subsurface((0, source_row, source_width, rows))
        strip = pygame.transform.smoothscale(source, (round(end) - round(start), 1))
        large.blit(strip, (round(start), row), special_flags=pygame.BLEND_PREMULTIPLIED)
    return Sprite(pygame.transform.smoothscale(large, (width, height)), (left, top))


def gradient(size: tuple[int, int], colors: Sequence[Color]) -> pygame.Surface:
    """Return a picture that goes through the colors from top to bottom."""
    strip = pygame.Surface((2, len(colors)), pygame.SRCALPHA)
    for row, color in enumerate(colors):
        strip.fill(color, (0, row, 2, 1))
    return pygame.transform.smoothscale(strip, size)


def noise(
    size: tuple[int, int], cells: tuple[int, int], rng: random.Random, low: int
) -> pygame.Surface:
    """Return soft gray clouds from `low` to white."""
    small = pygame.Surface(cells, pygame.SRCALPHA)
    for x in range(cells[0]):
        for y in range(cells[1]):
            shade = rng.randint(low, 255)
            small.set_at((x, y), (shade, shade, shade))
    return pygame.transform.smoothscale(small, size)


def blur(image: pygame.Surface, radius: float) -> pygame.Surface:
    """Blur by a reduction first, because a wide blur of a large picture is slow."""
    shrink = max(radius / 4, 1.0)
    width, height = image.get_size()
    small = pygame.transform.smoothscale(
        image, (max(round(width / shrink), 2), max(round(height / shrink), 2))
    )
    small = pygame.transform.gaussian_blur(small, round(min(radius, 4)))
    return pygame.transform.smoothscale(small, (width, height))


def arc_points(center: Point, radius: float, start: float, sweep: float) -> list[Point]:
    angles = [start + sweep * i / _JOINTS for i in range(_JOINTS + 1)]
    return [(center[0] + radius * math.cos(a), center[1] + radius * math.sin(a)) for a in angles]


def turned(points: Sequence[Point], center: Point, angle: float) -> list[Point]:
    """Return the points after a turn around the origin and a move to the center."""
    cos, sin = math.cos(angle), math.sin(angle)
    return [(center[0] + x * cos - y * sin, center[1] + x * sin + y * cos) for x, y in points]
