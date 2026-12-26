"""test_navigation.py [MAP]: on every map there is a route from each spawn point to each zone of its phase, it stays on the mesh and ends where it should."""

import math
import sys
import time
import types

from server import tables
from server.bots import Bots
from server.navigation import NavMesh
from server.room import mesh_nav

MP = tables.maps()
bad = 0
for k, m in MP.items():
    if len(sys.argv) > 1 and k not in sys.argv[1:]:
        continue
    t = time.time()
    M = mesh_nav(k)
    t1 = time.time() - t
    ways = Bots(None, None, types.SimpleNamespace(ALONE=False), None, None, None, None, M, 0, thread=False)
    n = f = 0
    worst = 0
    rat = []
    for b in ("attack", "defence"):
        for i, L in enumerate(m[b]):
            for p in (L[0], L[-1]):
                for z in m["phases"][i] if m["phases"] else m["zones"]:
                    q = ways.footing(m["zones"][z])
                    t = time.time()
                    c = M.route_to(p[:3], q)
                    worst = max(worst, time.time() - t)
                    n += 1
                    if not c:
                        f += 1
                        print("  no route", k, b, i, z, [round(v) for v in p[:3]], [round(v) for v in q], M.ground(p[:3])[0], M.ground(q)[0])
                        continue
                    l = sum(map(math.dist, c, c[1:]))
                    rat.append(l / max(1, math.dist(p[:3], q)))
                    if math.dist(c[-1], q) > 4:
                        f += 1
                        print("  ends far away", k, z, c[-1], q)
    bad += f
    print("%s: loading %.1f s, %d routes, %d fail, average detour x%.2f, slowest %.2f s" % (k, t1, n, f, sum(rat) / max(1, len(rat)), worst), flush=True)
assert not bad, bad


class Wall:
    """a wall between x = 1 and x = 1.2, from a height to another"""

    def __init__(self, low, high):
        self.low, self.high = low, high

    def full(self, p):
        return (p[:, 0] > 1) & (p[:, 0] < 1.2) & (p[:, 1] > self.low) & (p[:, 1] < self.high)


# two floors 60 cm apart, with a jump from one to the other: a high wall in between closes it; a low one, a window or a beam overhead do not
def two_floors():
    M = NavMesh.__new__(NavMesh)
    M.V = [(-3, 0, -2), (0.8, 0, -2), (0.8, 0, 2), (1.4, 0, -2), (1.4, 0, 2), (5, 0, 2)]
    M.T, M.E, M.G = [[0, 1, 2, -1, -1, -1], [3, 4, 5, -1, -1, -1]], {}, {(x, z): [0, 1] for x in range(-2, 3) for z in range(-2, 2)}
    M.J = {0: [(1, (0.8, 0, -2), (0.8, 0, 2))], 1: [(0, (1.4, 0, -2), (1.4, 0, 2))]}
    return M


for low, high, open_ in ((0, 3, False), (0, 1.3, True), (-1, -0.5, True), (2.2, 3, True), (0, 0.9, True), (0.4, 3, False)):
    M = two_floors()
    M.respect(Wall(low, high))
    way = M.route_to((0, 0, -0.5), (2, 0, 0.9))
    assert bool(way and way[-1][0] > 1.4) == open_, (low, high, way)
print("good")
