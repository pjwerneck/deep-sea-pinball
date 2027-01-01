"""Pinhole camera. Converts table millimeters to screen pixels."""

import math
from dataclasses import dataclass


@dataclass(frozen=True)
class CameraConfig:
    target: tuple[float, float]
    """Table point at the center of the view."""
    distance: float
    tilt: float
    """Angle of the camera above the table. At pi/2 it looks straight down."""
    focal: float
    screen_center: tuple[float, float]

    def __post_init__(self) -> None:
        if not 0 < self.tilt <= math.pi / 2:
            raise ValueError(f"CameraConfig.tilt must be above 0 and up to pi/2, got {self.tilt}")
        if self.distance <= 0 or self.focal <= 0:
            raise ValueError(
                "CameraConfig distance and focal must be positive, "
                f"got {self.distance}, {self.focal}"
            )


class Camera:
    def __init__(self, config: CameraConfig) -> None:
        self.config = config
        self._sin = math.sin(config.tilt)
        self._cos = math.cos(config.tilt)
        self.x = config.target[0]
        self.y = config.target[1] - config.distance * self._cos

    def _depth(self, y: float, z: float) -> float:
        depth = self.config.distance + (y - self.config.target[1]) * self._cos - z * self._sin
        if depth <= 0:
            raise ValueError(f"point y={y}, z={z} is behind the camera")
        return depth

    def scale(self, y: float, z: float) -> float:
        """Return the pixels for each millimeter at this point."""
        return self.config.focal / self._depth(y, z)

    def project(self, x: float, y: float, z: float) -> tuple[float, float]:
        target_x, target_y = self.config.target
        center_x, center_y = self.config.screen_center
        scale = self.scale(y, z)
        up = (y - target_y) * self._sin + z * self._cos
        return center_x + (x - target_x) * scale, center_y - up * scale
