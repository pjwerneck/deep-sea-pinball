"""Table layout. The origin is the bottom-left corner and `y` points away from the player."""

import math

from pinball.physics import (
    Arc,
    BellConfig,
    Bumper,
    CurrentArea,
    FlipperConfig,
    Lamp,
    LampConfig,
    PhysicsConfig,
    PlungerConfig,
    RampConfig,
    RampPoint,
    Slingshot,
    TableConfig,
    Tripwire,
    Wall,
)

WIDTH = 514.0
LENGTH = 1067.0
LANE_X = 474.0

_SIDE_TOP = 810.0
_LANE_TOP = 840.0
_ORBIT_RADIUS = 183.0
_RAIL_BOUNCE = 0.5
_GUIDE_BOUNCE = 0.3
_FLIPPER_BOUNCE = 0.4

TOP_ARC = Arc(WIDTH / 2, _SIDE_TOP, WIDTH / 2, 0.0, math.pi, _RAIL_BOUNCE)
_ORBIT_ARC = Arc(
    TOP_ARC.x, TOP_ARC.y, _ORBIT_RADIUS, math.radians(120), math.radians(60), _GUIDE_BOUNCE
)
_ORBIT_X = TOP_ARC.x - _ORBIT_RADIUS

_PHYSICS = PhysicsConfig(
    step=0.001,
    gravity=1110.0,
    height_gravity=9810.0,
    ball_radius=13.5,
    ball_bounce=0.9,
    rest_speed=100.0,
)

_LEFT_SLINGSHOT_FACE = Wall(80.0, 320.0, 125.0, 210.0, _GUIDE_BOUNCE)
_LEFT_GUIDES = (
    Wall(42.0, 310.0, 42.0, 213.3, _GUIDE_BOUNCE),
    Wall(42.0, 213.3, 149.3, 156.2, _GUIDE_BOUNCE),
    Wall(80.0, 320.0, 80.0, 234.0, _GUIDE_BOUNCE),
    Wall(80.0, 234.0, 125.0, 210.0, _GUIDE_BOUNCE),
)


def _mirror(wall: Wall) -> Wall:
    return Wall(LANE_X - wall.ax, wall.ay, LANE_X - wall.bx, wall.by, wall.bounce)


TABLE = TableConfig(
    physics=_PHYSICS,
    walls=(
        Wall(0.0, 0.0, 0.0, _SIDE_TOP, _RAIL_BOUNCE),
        Wall(WIDTH, 0.0, WIDTH, _SIDE_TOP, _RAIL_BOUNCE),
        TOP_ARC,
        Wall(LANE_X, 0.0, LANE_X, _LANE_TOP, _RAIL_BOUNCE),
        _ORBIT_ARC,
        Wall(_ORBIT_X, _SIDE_TOP, _ORBIT_X, 700.0, _GUIDE_BOUNCE),
        Wall(0.0, 690.0, 25.0, 650.0, _GUIDE_BOUNCE),
        Wall(25.0, 650.0, 25.0, 510.0, _GUIDE_BOUNCE),
        Wall(25.0, 510.0, 0.0, 470.0, _GUIDE_BOUNCE),
        *_LEFT_GUIDES,
        *map(_mirror, _LEFT_GUIDES),
    ),
    bumpers=(
        Bumper(240.0, 815.0, 25.0, 900.0),
        Bumper(340.0, 815.0, 25.0, 900.0),
        Bumper(290.0, 895.0, 25.0, 900.0),
    ),
    slingshots=(
        Slingshot(_LEFT_SLINGSHOT_FACE, 900.0),
        Slingshot(_mirror(_LEFT_SLINGSHOT_FACE), 900.0),
    ),
    crates=(
        Wall(30.0, 515.0, 30.0, 555.0, _GUIDE_BOUNCE),
        Wall(30.0, 560.0, 30.0, 600.0, _GUIDE_BOUNCE),
        Wall(30.0, 605.0, 30.0, 645.0, _GUIDE_BOUNCE),
    ),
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
    orbit=Tripwire(*TOP_ARC.point_at(_ORBIT_ARC.start), *_ORBIT_ARC.point_at(_ORBIT_ARC.start)),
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
