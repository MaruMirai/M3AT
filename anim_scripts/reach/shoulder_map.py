"""Where a real upper arm can point, against the chest (the shoulder girdle's own share included: the collar bone lifts
and swings with the arm, so this is the arm against the trunk, not the joint alone). Plain Python, no Blender: walk.py's
arm solver (arm_to's swivel search), the clip survey (reach/survey.py) and the draw planner use it.

A direction of the upper arm (shoulder to elbow) is given by two angles, on that arm's own side:
  elevation: from straight down (0) to straight up (180);
  plane: the way it is raised, round the vertical, 0 out to the side, +90 forward, -90 back, +-180 in across the body.
For each plane the map gives the most elevation a real shoulder reaches (PLANE_MOST), read between the rows. So the arm
can go 55 degrees straight back hanging (extension), but held level only 40 behind the side (horizontal abduction), and
overhead hardly behind at all; forward and out it goes all the way up; across the front to about level; in across the
body, in front or behind, only a little. Numbers from the usual clinical ranges (flexion 180, abduction 180 with the
girdle, extension 50-60, horizontal abduction 30-45, horizontal adduction 130-135 from the side), rounded, and loosened
a little: the chibi's clips should be judged against a supple shoulder, not a stiff one."""
import math

# (plane, most elevation), planes in order round from straight back to across the front. Both ends meet at +-180.
PLANE_MOST = [
    (-180.0, 30.0),   # in across behind the back
    (-135.0, 40.0),   # back and in (a hand behind the back)
    (-90.0, 60.0),    # straight back
    (-60.0, 85.0),
    (-40.0, 105.0),   # level, 40 behind the side
    (-20.0, 150.0),
    (0.0, 180.0),     # out to the side, all the way up (the girdle's share past 120)
    (90.0, 180.0),    # forward
    (120.0, 165.0),
    (140.0, 110.0),   # across the chest, a little above level
    (160.0, 60.0),
    (180.0, 30.0),    # in across the front of the body
]

def angles(d, out, forward, up):
    """The elevation and plane (degrees) of the direction d, given that arm's out, forward and up ways (each a 3-tuple or
    anything with x, y, z by index), all in the same frame."""
    dot = lambda a, b: a[0] * b[0] + a[1] * b[1] + a[2] * b[2]
    n = math.sqrt(dot(d, d)) or 1.0
    z = dot(d, up) / n
    elevation = math.degrees(math.acos(max(-1.0, min(1.0, -z))))
    plane = math.degrees(math.atan2(dot(d, forward), dot(d, out)))
    return elevation, plane

def most_elevation(plane):
    """The most elevation (degrees) the map allows in that plane."""
    p = (plane + 180.0) % 360.0 - 180.0
    for (p0, e0), (p1, e1) in zip(PLANE_MOST, PLANE_MOST[1:]):
        if p0 <= p <= p1:
            s = (p - p0) / (p1 - p0)
            return e0 + (e1 - e0) * s
    return PLANE_MOST[-1][1]

def over(elevation, plane):
    """How many degrees the direction is past the map (0 or less inside): the elevation past the plane's most. Near
    straight down every plane is allowed (the plane means little there), so it is never over below 30."""
    return elevation - max(30.0, most_elevation(plane))
