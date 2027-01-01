import pytest

from pinball.canvas import Canvas, lay_flat
from pinball.projection import Camera
from pinball.render import CAMERA
from pinball.table import LENGTH, WIDTH


@pytest.mark.parametrize("height", [0.0, 30.0])
@pytest.mark.parametrize("spot", [(60.0, 90.0), (257.0, 533.0), (450.0, 1000.0)])
def test_a_spot_on_the_canvas_shows_at_its_place_on_the_table(spot, height):
    camera = Camera(CAMERA)
    canvas = Canvas(0.0, WIDTH, 0.0, LENGTH)
    canvas.circle(spot, 6.0, (255, 255, 255))
    sprite = lay_flat(canvas, camera, height)
    x, y = sprite.image.get_bounding_rect().center
    expected = camera.project(*spot, height)
    assert (x + sprite.position[0], y + sprite.position[1]) == pytest.approx(expected, abs=1.5)
