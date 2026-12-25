"""How the devices of server/devices.py move by themselves, without the game: the barrel of the turret and the rounds of the drone."""

import math
import random

from server import devices

random.seed(3)
DT = 0.05


def settles(what, degrees, most=5):
    """seconds until it fires at somebody that far to one side, and the most it goes past them"""
    b, t, past = devices.Barrel(what, 0), 0, 0
    b.follows("a", t)
    while t < most:
        t += DT
        off = b.swings(math.radians(degrees), DT)
        past = max(past, math.degrees(b.yaw) - degrees)
        if b.fires(off, t):
            return t, past
    raise AssertionError((what, degrees))


for what in devices.SWINGS:
    waits = devices.SWINGS[what][3]
    near, half = settles(what, 2), settles(what, 179)
    assert waits <= near[0] <= waits + 2 * DT and near[0] < half[0] < 1.8 and max(near[1], half[1]) < 0.01, (what, near, half)
assert settles("drone", 179)[0] < settles("turret", 179)[0]

# whoever crosses to the other side makes it stop first; and somebody who walks past stays in its sights
b = devices.Barrel("turret", 0)
for _ in range(8):
    b.swings(math.radians(120), DT)
spin = b.spin
b.swings(math.radians(-60), DT)
assert 0 < b.spin < spin
b, t, fired = devices.Barrel("turret", 0), 0, 0
for k in range(80):
    t += DT
    b.follows("a", t)
    fired += b.fires(b.swings(math.atan2(-10 + 5 * t, 10), DT), t)
assert fired > 60, fired
b.follows(None, t)
assert not b.fires(0, t) and b.spin == 0
rate = lambda what, d: sum(devices.Barrel(what, 0).reaches(d) for _ in range(2000)) / 2000
assert rate("drone", 30) == 1 and rate("turret", 5) > 0.95 and 0.2 < rate("turret", 30) < 0.7 < rate("turret", 12)

# the drone: its corners keep away from the walls, it never crosses one, and it only dashes with somebody in sight
walls = [lambda p: p[0] > 3, lambda p: p[2] < -1]
for blocked in ([], walls[:1], walls, [lambda p: math.hypot(p[0], p[2]) > 0.8]):
    free = lambda a, b, L=blocked: not any(w([p + (q - p) * k / 60 for p, q in zip(a, b)]) for w in L for k in range(61))
    r = devices.Patrol([0, 2, 0], 0.4, free)
    assert len(r.corners) == 3 or blocked
    for dodges, most, least in ((False, 1.51, 1), (True, 21, 5)):
        p, t, been, fastest = [0, 2, 0], 0, set(), 0
        for _ in range(600):
            t += DT
            q = r.turn(p, t, DT, dodges)
            assert free(p, q) and q[1] == 2, (p, q)
            fastest = max(fastest, math.dist(p, q) / DT)
            p = q
            been |= {k for k, x in enumerate(r.corners) if math.dist(x, p) < 0.1}
        assert been == set(range(len(r.corners))) and fastest <= most and (fastest > least or not r.corners), (dodges, been, fastest)
print("devices fine")
