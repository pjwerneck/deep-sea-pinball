import dataclasses
import math

import pytest

from pinball.projection import Camera
from pinball.render import CAMERA, TABLE_AREA
from pinball.table import LENGTH, WIDTH

CORNERS = [(x, y) for x in (0.0, WIDTH) for y in (0.0, LENGTH)]


def test_table_corners_are_inside_the_table_area():
    camera = Camera(CAMERA)
    for x, y in CORNERS:
        assert TABLE_AREA.collidepoint(camera.project(x, y, 0.0))


def test_far_edge_is_narrower_than_near_edge():
    camera = Camera(CAMERA)

    def edge_width(y: float) -> float:
        return camera.project(WIDTH, y, 0.0)[0] - camera.project(0.0, y, 0.0)[0]

    assert edge_width(LENGTH) < edge_width(0.0)


def test_height_moves_a_point_up_the_screen():
    camera = Camera(CAMERA)
    assert camera.project(200.0, 400.0, 50.0)[1] < camera.project(200.0, 400.0, 0.0)[1]


def test_camera_straight_above_shows_no_perspective():
    camera = Camera(dataclasses.replace(CAMERA, tilt=math.pi / 2))
    assert camera.scale(LENGTH, 0.0) == pytest.approx(camera.scale(0.0, 0.0))


def test_config_rejects_a_flat_tilt():
    with pytest.raises(ValueError, match="tilt must be above 0"):
        dataclasses.replace(CAMERA, tilt=0.0)


@pytest.mark.parametrize("z", [0.0, 30.0])
@pytest.mark.parametrize("y", [0.0, 500.0, LENGTH])
def test_plane_y_is_the_reverse_of_project(y, z):
    camera = Camera(CAMERA)
    _, screen_y = camera.project(100.0, y, z)
    assert camera.plane_y(screen_y, z) == pytest.approx(y)
