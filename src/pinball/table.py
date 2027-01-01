"""Table layout. The origin is the bottom-left corner and `y` points away from the player."""

import math

from pinball.physics import (
    Arc,
    BellConfig,
    Bumper,
    CurrentArea,
    FlipperConfig,
    KickbackConfig,
    Lamp,
    LampConfig,
    PhysicsConfig,
    PlungerConfig,
    RampConfig,
    RampPoint,
    Slingshot,
    SpinnerConfig,
    TableConfig,
    Tripwire,
    Wall,
)

WIDTH = 514.0
LENGTH = 1067.0
LANE_X = 474.0

_SIDE_TOP = 810.0
_LANE_TOP = 840.0
_RAIL_BOUNCE = 0.5
_GUIDE_BOUNCE = 0.3
_FLIPPER_BOUNCE = 0.4

TOP_ARC = Arc(WIDTH / 2, _SIDE_TOP, WIDTH / 2, 0.0, math.pi, _RAIL_BOUNCE)
ORBIT_ARC = Arc(TOP_ARC.x, TOP_ARC.y, 183.0, math.radians(120), math.radians(60), _GUIDE_BOUNCE)

_PHYSICS = PhysicsConfig(
    step=0.001,
    gravity=1110.0,
    height_gravity=9810.0,
    ball_radius=13.5,
    ball_bounce=0.9,
    rest_speed=100.0,
)

type _Outline = tuple[tuple[float, float], ...]


def _mirror(outline: _Outline) -> _Outline:
    return tuple((LANE_X - x, y) for x, y in outline)


def _walls(outline: _Outline) -> list[Wall]:
    return [Wall(*a, *b, _GUIDE_BOUNCE) for a, b in zip(outline, outline[1:])]


def _slingshot(clam: _Outline) -> Slingshot:
    return Slingshot(Wall(*clam[0], *clam[-1], _GUIDE_BOUNCE), 900.0)


DOCK = ((0.0, 690.0), (25.0, 650.0), (25.0, 510.0), (0.0, 470.0))
"""The block behind the crates."""
ORBIT_RAIL = ((ORBIT_ARC.x - ORBIT_ARC.radius, _SIDE_TOP), (ORBIT_ARC.x - ORBIT_ARC.radius, 700.0))
REEF = ((LANE_X, 540.0), (464.0, 512.0), (464.0, 388.0), (LANE_X, 360.0))
"""The block behind the pearls."""
CHEST_CENTER = (290.0, 650.0)
CHEST_ANGLE = math.radians(-15)
"""The chest is turned, so that a ball cannot stop behind it."""
CHEST_SIZE = (48.0, 34.0)
_LEFT_RAIL = ((42.0, 310.0), (42.0, 213.3), (149.3, 156.2))
_LEFT_CLAM = ((80.0, 320.0), (80.0, 234.0), (125.0, 210.0))
RAILS = _LEFT_RAIL, _mirror(_LEFT_RAIL)
CLAMS = _LEFT_CLAM, _mirror(_LEFT_CLAM)
"""The line from the last corner to the first corner is the slingshot."""


def _chest_outline() -> _Outline:
    """Return the corners, from the front left corner counterclockwise."""
    half_width, half_depth = CHEST_SIZE[0] / 2, CHEST_SIZE[1] / 2
    cos, sin = math.cos(CHEST_ANGLE), math.sin(CHEST_ANGLE)
    return tuple(
        (CHEST_CENTER[0] + x * cos - y * sin, CHEST_CENTER[1] + x * sin + y * cos)
        for x, y in (
            (-half_width, -half_depth),
            (half_width, -half_depth),
            (half_width, half_depth),
            (-half_width, half_depth),
        )
    )


CHEST = _chest_outline()

TABLE = TableConfig(
    physics=_PHYSICS,
    walls=(
        Wall(0.0, 0.0, 0.0, _SIDE_TOP, _RAIL_BOUNCE),
        Wall(WIDTH, 0.0, WIDTH, _SIDE_TOP, _RAIL_BOUNCE),
        TOP_ARC,
        Wall(LANE_X, 0.0, LANE_X, _LANE_TOP, _RAIL_BOUNCE),
        ORBIT_ARC,
        *(
            wall
            for outline in (
                ORBIT_RAIL,
                DOCK,
                REEF[:2],
                REEF[2:],
                RAILS[0],
                CLAMS[0],
                RAILS[1],
                CLAMS[1],
            )
            for wall in _walls(outline)
        ),
    ),
    bumpers=(
        Bumper(240.0, 815.0, 25.0, 900.0),
        Bumper(340.0, 815.0, 25.0, 900.0),
        Bumper(290.0, 895.0, 25.0, 900.0),
    ),
    slingshots=tuple(_slingshot(clam) for clam in CLAMS),
    crates=(
        Wall(30.0, 515.0, 30.0, 555.0, _GUIDE_BOUNCE),
        Wall(30.0, 560.0, 30.0, 600.0, _GUIDE_BOUNCE),
        Wall(30.0, 605.0, 30.0, 645.0, _GUIDE_BOUNCE),
    ),
    # The pearls are the whole face of the reef, so they have no edges that stop a rolling ball.
    pearls=tuple(_walls(((464.0, 388.0), (464.0, 429.0), (464.0, 471.0), (464.0, 512.0)))),
    chest=tuple(_walls((*CHEST, CHEST[0]))),
    spinner=SpinnerConfig(
        line=Tripwire(0.0, 775.0, ORBIT_RAIL[0][0], 775.0),
        radius=18.0,
        friction=1.8,
        lowest_speed=1.0,
    ),
    kickback=KickbackConfig(trigger=Tripwire(42.0, 230.0, 0.0, 230.0), speed=1900.0),
    bell=BellConfig(x=150.0, y=800.0, radius=20.0, eject_vx=205.0, eject_vy=-600.0),
    ramp=RampConfig(
        path=(
            RampPoint(347.0, 528.0, 0.0, 60.0),
            RampPoint(376.0, 606.0, 45.0, 60.0),
            RampPoint(379.0, 638.0, 56.0, 56.0),
            RampPoint(370.0, 668.0, 62.0, 50.0),
            RampPoint(348.0, 689.0, 64.0, 46.0),
            RampPoint(318.0, 696.0, 64.0, 42.0),
            RampPoint(110.0, 683.0, 57.0, 40.0),
            RampPoint(83.0, 672.0, 55.0, 40.0),
            RampPoint(66.0, 650.0, 53.0, 40.0),
            RampPoint(61.0, 623.0, 51.0, 40.0),
            RampPoint(61.0, 300.0, 30.0, 38.0),
        ),
        bounce=0.1,
        exit_speed=200.0,
    ),
    orbit=Tripwire(*TOP_ARC.point_at(ORBIT_ARC.start), *ORBIT_ARC.point_at(ORBIT_ARC.start)),
    gate=Tripwire(LANE_X, _LANE_TOP, *TOP_ARC.point_at(math.radians(15))),
    lamps={
        Lamp.CRATES: LampConfig(105.0, 470.0, math.radians(125)),
        Lamp.BELL: LampConfig(185.0, 610.0, math.radians(97)),
        Lamp.ORBIT: LampConfig(112.0, 570.0, math.radians(115)),
        Lamp.RAMP: LampConfig(328.0, 478.0, math.radians(69)),
    },
    current_area=CurrentArea(left=0.0, right=LANE_X, bottom=350.0, top=650.0),
    left_flipper=FlipperConfig(
        pivot_x=146.0,
        pivot_y=150.0,
        length=68.0,
        radius=7.0,
        rest_angle=math.radians(-28),
        raised_angle=math.radians(32),
        lift_acceleration=1100.0,
        drop_acceleration=400.0,
        bounce=_FLIPPER_BOUNCE,
    ),
    right_flipper=FlipperConfig(
        pivot_x=328.0,
        pivot_y=150.0,
        length=68.0,
        radius=7.0,
        rest_angle=math.radians(208),
        raised_angle=math.radians(148),
        lift_acceleration=1100.0,
        drop_acceleration=400.0,
        bounce=_FLIPPER_BOUNCE,
    ),
    plunger=PlungerConfig(
        left=LANE_X, right=WIDTH, rest_y=100.0, travel=60.0, pull_speed=60.0, stiffness=1900.0
    ),
    ball_start=((LANE_X + WIDTH) / 2, 100.0 + _PHYSICS.ball_radius),
    drain_y=0.0,
)
