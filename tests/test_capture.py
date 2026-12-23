"""server/capture.py and modes.py (Domination and Occupy) without the game: simulated clock and position, and every message through the real reader."""

import os

from server import tables

os.environ["FR_PREPARES"] = "0"  # without waiting for closed doors
import os
import tempfile

from gamefiles.emulator import Emulator
from gamefiles.wire import uid_memory
from server import capture, equipment, modes
from server.capture import *
from server.match_state import Match

capture.F = os.path.join(tempfile.gettempdir(), "zones_test.json")
if os.path.exists(capture.F):
    os.remove(capture.F)
t = [0.0]
me = [None]
n = [10]
o = []


def send(op, b, x):
    o.append((op, b, x))
    if op == 26:
        n[0] += 2


def new_one(mode, arena):
    p = Match(send, watch=lambda: t[0])
    c = modes.create(mode, arena, send, lambda: n[0], p, lambda: me[0], watch=lambda: t[0])
    p.begins()
    c.charge()
    return p, c


def run_for(s):
    for _ in range(int(s * 4)):
        t[0] += 0.25
        p.turn()
        c.turn()


def centre(z):
    """a point inside the outline (the origin of the entity may be outside)"""
    x, y, w = z["pos"]
    import random

    for _ in range(9999):
        q = (x + random.uniform(-12, 12), y + 0.2, w + random.uniform(-12, 12))
        if inside(z, q):
            return q


# outlines: reasonable area, and the centre of the entity is usually inside
for m, M in modes.MAPS.items():
    for k, z in M["zones"].items():
        L = z["contour"]
        s = abs(sum(a * e - b * d for (a, b), (d, e) in zip(L, L[1:] + L[:1]))) / 2
        assert 30 < s < 400, (m, k, s)
        assert centre(z), (m, k)
p, c = new_one("domination", "midway")
p.limit = 40
A, B, C = c.Z
assert (A["i"], B["i"], C["i"]) == (10, 12, 14) and p.lasts == 600
a = centre(A)
run_for(3)
assert A["owner"] == 12 and p.points == [0, 0]
me[0] = a
run_for(5)
assert A["capture"] == 0 and 0.4 < A["prog"] < 0.6 and B["prog"] == 0, (A, B)
me[0] = (1700, 0, 0)
run_for(6)
assert 0.4 < A["prog"] < 0.6  # kept on leaving
me[0] = (a[0], a[1] + 8, a[2])
run_for(3)
assert 0.4 < A["prog"] < 0.6  # does not count on another floor
me[0] = a
run_for(5.25)
assert A["owner"] == 0 and p.points == [0, 0]
me[0] = None
run_for(6)
assert p.points[0] == 6, p.points
c.new_one((1, 2, 3))
assert fetch() == [[1, 2, 3]] and len(c.Z) == 4
run_for(35)
assert p.stage == 15 and p.points == [40, 0]  # reaches the limit and ends
run_for(27)
assert p.stage == 11 and A["owner"] == 12 and p.points == [0, 0]  # new match: zones at zero
c.outside()
assert fetch() == []
p, c = new_one("occupy", "zoo")
(z,) = c.Z
assert (p.limit, p.lasts) == (250, 300)
q = z["pos"]
me[0] = centre(z)
run_for(10)
assert z["owner"] == 0 and 8 <= p.points[0] <= 10, p.points
me[0] = None
run_for(1)
assert z["owner"] == 12
run_for(51)
(z,) = c.Z
assert z["pos"] != q
me[0] = centre(z)
run_for(5)
assert z["owner"] == 0
e = Emulator()
e.uids += [bytes([k & 255, 1] + [7] * 14) for k in range(1, 60)]
D = {(a, b): x for a, b, x in o if a != 26}
for (a, b), x in D.items():
    r = e.parse(a, b)
    assert r[1:] == (True, 1, 0), (x, b.hex(), r[1:])
L = [(a, b, x) for a, b, x in o if a == 43]
m = e.parse(43, L[0][1])[0]
assert e.read(m + 0x44C, 1) == b"\0"  # never postponed
places = {tuple(z["pos"]) for M in modes.MAPS.values() for z in M["zones"].values()}
assert len({tuple(capture.uids(18, 1, place)) for place in places}) == len(places)
# the three-zone maps: the zones of the game, and a point to return far from the rivals
p, c = new_one("occupy", "attica")
assert c.order == list("12345") and c.Z[0]["uid"] == modes.MAPS["attica"]["zones"]["1"]["uid"]
p, c = new_one("domination", "attica")
assert [z["uid"] for z in c.Z] == [modes.MAPS["attica"]["zones"][k]["uid"] for k in "ABC"]
rivals = [s[:3] for s in c.starts(1)]
c.people = lambda team: rivals if team else []
p.turn()
assert p.stage == IN_GAME
for _ in range(30):
    s = c.spawn_point(0)
    assert s in c.returns and min(math.dist(s[:3], q) for q in rivals) > 30
assert c.spawn_point(1) in c.starts(1)  # with no rival in sight, one of its own
assert not modes.fits("zonecontrol", "attica") and modes.fits("zonecontrol", "jorvik") and not modes.fits("x", "zoo")
assert modes.closest("zonecontrol", "attica") == "midway" and modes.closest("occupy", "attica") == "attica"
# mode and map in the table and in op267
from server import game_server as g

e3 = Emulator()
for mo in modes.MODES:
    for ma in modes.MAPS:
        assert e.parse(26, modes.op26_mode(mo, ma))[1:] == (True, 1, 0)
        entry = dict((o, b) for o, b, _ in g.start_msgs(mo, ma))
        e3.uids = [uid_memory(u) for u in equipment.uid_table(entry[26])]
        m = e3.parse(147, entry[147])
        assert m[1:] == (True, 1, 0) and e3.read(m[0] + 0x18, 16) == uid_memory(modes.MAPS[ma]["world"]), ma
e2 = Emulator()
e2.uids += [bytes([k & 255, 1] + [7] * 14) for k in range(1, 400)]
assert e2.parse(
    267,
    modes.op267(
        200,
        dict(tables.entry_messages())[267],
        "domination",
    ),
)[
    1:
] == (True, 1, 0)
os.remove(capture.F)
print("good:", len(o), "messages,", len(D), "distinct and valid,", len(L), "op43")
