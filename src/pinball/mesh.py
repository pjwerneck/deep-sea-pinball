"""Solid shapes, shaded once and kept as sprites."""

import math
from collections.abc import Sequence
from dataclasses import dataclass

import pygame

from pinball.projection import Camera

type Color = tuple[int, int, int]
type Point = tuple[float, float]
type Point3 = tuple[float, float, float]
type Section = Sequence[Point3]

BRASS = (226, 168, 74)

_OVERSAMPLE = 3
"""Sprites are drawn this many times larger and then reduced, for smooth edges."""
_LIGHT = (-0.45, 0.30, 0.84)
_FILL_LIGHT = (0.25, -0.77, 0.59)
_AMBIENT = 0.3
_FILL = 0.3
"""Strength of the weak light from the side of the player."""


@dataclass(frozen=True, slots=True)
class Material:
    color: Color
    shine: float
    """0 is matte and 1 is a mirror."""
    glow: float
    """Light that the material gives off."""
    opacity: float


def matte(color: Color) -> Material:
    return Material(color, 0.06, 0.0, 1.0)


def metal(color: Color) -> Material:
    return Material(color, 0.75, 0.0, 1.0)


def glowing(color: Color) -> Material:
    return Material(color, 0.2, 0.75, 1.0)


def glass(color: Color, opacity: float) -> Material:
    return Material(color, 0.5, 0.25, opacity)


@dataclass(frozen=True, slots=True)
class Face:
    points: tuple[Point3, ...]
    material: Material


@dataclass(frozen=True, slots=True)
class Sprite:
    image: pygame.Surface
    """The colors are already multiplied by the alpha."""
    position: tuple[int, int]

    def draw(self, target: pygame.Surface) -> None:
        target.blit(self.image, self.position, special_flags=pygame.BLEND_PREMULTIPLIED)


def skin(sections: Sequence[Section], material: Material) -> list[Face]:
    """Join each pair of neighbor sections with a strip of faces."""
    return [
        Face((a[i], a[i + 1], b[i + 1], b[i]), material)
        for a, b in zip(sections, sections[1:])
        for i in range(len(a) - 1)
    ]


def lathe(
    center: Point, profile: Sequence[Point], material: Material, segments: int = 40
) -> list[Face]:
    """Turn a profile of (radius, height) points around an upright axis."""
    angles = [math.tau * i / segments for i in range(segments + 1)]
    return skin(
        [
            [(center[0] + r * math.cos(a), center[1] + r * math.sin(a), z) for r, z in profile]
            for a in angles
        ],
        material,
    )


def prism_sides(outline: Sequence[Point], low: float, high: float, side: Material) -> list[Face]:
    closed = [*outline, outline[0]]
    return skin([[(x, y, low), (x, y, high)] for x, y in closed], side)


def flat(outline: Sequence[Point], height: float, material: Material) -> Face:
    return Face(tuple((x, y, height) for x, y in outline), material)


def rail(
    path: Sequence[Point], normals: Sequence[Point], height: float, radius: float, color: Color
) -> list[Face]:
    """Return a thin fence with a round metal bar on top."""
    fence = [(-radius * 0.5, 0.0), (-radius * 0.5, height - radius)]
    bar = [
        (-radius * math.cos(a), height + radius * math.sin(a))
        for a in (math.pi * i / 6 - math.pi / 4 for i in range(10))
    ]
    faces = []
    for profile in (fence, [(-x, z) for x, z in fence], bar):
        sections = [
            [(x + nx * side, y + ny * side, z) for side, z in profile]
            for (x, y), (nx, ny) in zip(path, normals)
        ]
        faces += skin(sections, metal(color))
    return faces


def render(camera: Camera, *layers: Sequence[Face]) -> Sprite:
    """Draw the layers in order. In each layer, near faces cover far faces."""
    corners = [
        camera.project(*point) for layer in layers for face in layer for point in face.points
    ]
    left = math.floor(min(x for x, _ in corners)) - 1
    top = math.floor(min(y for _, y in corners)) - 1
    width = math.ceil(max(x for x, _ in corners)) + 1 - left
    height = math.ceil(max(y for _, y in corners)) + 1 - top
    large = pygame.Surface((width * _OVERSAMPLE, height * _OVERSAMPLE), pygame.SRCALPHA)
    for layer in layers:
        for face in sorted(layer, key=lambda face: _distance(camera, face), reverse=True):
            outline = [
                ((x - left) * _OVERSAMPLE, (y - top) * _OVERSAMPLE)
                for x, y in (camera.project(*point) for point in face.points)
            ]
            pygame.draw.polygon(large, _shade(camera, face), outline)
    return Sprite(pygame.transform.smoothscale(large, (width, height)), (left, top))


def mix(a: Color, b: Color, share: float) -> Color:
    """Return the color that is this share of the way from a to b."""
    return tuple(round(x + (y - x) * share) for x, y in zip(a, b))


def reflect(normal: Point3, view: Point3) -> Point3:
    facing = 2 * _dot(normal, view)
    nx, ny, nz = normal
    vx, vy, vz = view
    return facing * nx - vx, facing * ny - vy, facing * nz - vz


def _surroundings(direction: Point3) -> float:
    """Return the brightness of the room in this direction, as a mirror shows it."""
    x, _, z = direction
    if z < 0:
        return 0.16 + 0.12 * z
    lamp = math.exp((_dot(direction, _LIGHT) - 1) * 22)
    strip = math.exp(-(((x - 0.55) / 0.13) ** 2)) * min(z * 2, 1.0)
    return 0.18 + 0.38 * z + 1.1 * lamp + 0.45 * strip


def unit(vector: Point3) -> Point3:
    x, y, z = vector
    length = math.hypot(x, y, z)
    return x / length, y / length, z / length


def _center(face: Face) -> Point3:
    count = len(face.points)
    xs, ys, zs = zip(*face.points)
    return sum(xs) / count, sum(ys) / count, sum(zs) / count


def _distance(camera: Camera, face: Face) -> float:
    _, y, z = _center(face)
    return camera.depth(y, z)


def _dot(a: Point3, b: Point3) -> float:
    return a[0] * b[0] + a[1] * b[1] + a[2] * b[2]


def _normal(points: Sequence[Point3]) -> Point3:
    nx = ny = nz = 0.0
    for (ax, ay, az), (bx, by, bz) in zip(points, [*points[1:], points[0]]):
        nx += (ay - by) * (az + bz)
        ny += (az - bz) * (ax + bx)
        nz += (ax - bx) * (ay + by)
    return unit((nx, ny, nz))


def _shade(camera: Camera, face: Face) -> tuple[int, int, int, int]:
    """Return the color of the face, multiplied by its alpha."""
    material = face.material
    x, y, z = _center(face)
    view = unit((camera.x - x, camera.y - y, camera.z - z))
    normal = _normal(face.points)
    facing = _dot(normal, view)
    if facing < 0:
        normal = -normal[0], -normal[1], -normal[2]
        facing = -facing
    light = (
        _AMBIENT
        + (1 - _AMBIENT) * max(_dot(normal, _LIGHT), 0.0)
        + _FILL * max(_dot(normal, _FILL_LIGHT), 0.0)
        + material.glow
    )
    mirror = _surroundings(reflect(normal, view))
    edge = (1 - facing) ** 3
    shine = material.shine + (1 - material.shine) * 0.35 * edge
    opacity = material.opacity + (1 - material.opacity) * min(0.8 * edge + 0.35 * mirror**3, 1.0)
    channels = (
        channel * light * (1 - shine) + (0.75 * channel + 64) * mirror * 1.35 * shine
        for channel in material.color
    )
    red, green, blue = (round(min(channel, 255.0) * opacity) for channel in channels)
    return red, green, blue, round(255 * opacity)
