"""server/kill_modes.py without the game: Team Deathmatch and Hot Shot played by bots on a real map, and every message through the real reader."""

import math
import os
import random
import types

os.environ["FR_PREPARES"] = "0"

from gamefiles.emulator import Emulator
from server import bots as BT
from server import kill_modes, modes
from server.match_state import IN_GAME, Match
from server.navigation import NavMesh
from server.scoreboard import Scoreboard

T = [1000.0]
clock = lambda: T[0]
BT.time = types.SimpleNamespace(time=clock)
random.seed(5)
OWN = (25, 33, 401, 469, 489)
e = Emulator()
e.uids += [bytes([k & 255, k >> 8, 1] + [7] * 13) for k in range(4000)]


class Sender:
    """what the room does: one message for everybody, or the one of each player"""

    def __init__(self):
        self.L, self.n, self.players = [], 100, []

    def __call__(self, op, b, text=None):
        self.L.append((op, b, text))
        self.n += b[1] if op == 26 else 0

    def each_one(self, op, f, text=None):
        for q in self.players or [None]:
            b = f(q)
            b is not None and self(op, b, text)


def match(mode, rivals, allies, arena="attica"):
    s = Sender()
    p = Match(s, watch=clock)
    z = modes.create(mode, arena, s, lambda: s.n, p, lambda: None, watch=clock)
    board = Scoreboard(s)
    g = BT.Bots(s, lambda: s.n, z, lambda: None, lambda: True, lambda *a: None, p, NavMesh(arena), rivals, allies, thread=False, scoreboard=board)
    p.begins()
    z.charge()
    g.create()
    while p.stage != IN_GAME:
        T[0] += 0.5
        p.turn()
    return s, p, z, g, board


def run(p, z, g, seconds, each=lambda: None):
    for _ in range(int(seconds / 0.05)):
        T[0] += 0.0501
        p.turn()
        z.turn()
        g.turn()
        each()
        if p.stage != IN_GAME:
            return


def valid(s):
    seen = {(op, b) for op, b, _ in s.L if op in OWN or op == 43 and len(b) < 90}
    for op, b in seen:
        assert e.parse(op, b)[1:] == (True, 1, 0), (op, b.hex())
    return {op for op, _ in seen}


# who can play them
for name, m in modes.MAPS.items():
    assert modes.fits("deathmatch", name) == modes.fits("hotshot", name) == (not m["phases"]), name
    assert m["phases"] or len(m["returns"]["domination"]) > 5, name

# Team Deathmatch: the points are the kills, there is nothing to take and the bots look for each other
s, p, z, g, board = match("deathmatch", 4, 4)
assert p.kills and p.limit == 100 and p.lasts == 600 and not z.Z
run(p, z, g, 180)
kills = {t: sum(board.J[b.u]["kills"] for b in g.L if b.team == t) for t in (0, 1)}
assert p.points == [kills[0], kills[1]] and min(p.points) > 3, (p.points, kills)
assert [op for op, _, _ in z.objects()] == [470]  # no zone and no piece
valid(s)
print("team deathmatch", p.points)

# Hot Shot: a kill gives nothing by itself, only what is picked up
s, p, z, g, board = match("hotshot", 4, 4)
assert not p.kills and p.limit == 125
hot = set()
run(p, z, g, 180, lambda: hot.add(z.hot))
assert min(p.points) > 3 and len(hot) > 1, (p.points, hot)
assert {25, 401, 469} <= valid(s)
print("hot shot", p.points, "Hot Shots:", len(hot - {None}))
z.take_off()
assert not z.bounties

# one by one
s = Sender()
me, mate, rival, other = (
    types.SimpleNamespace(u=u, team=t, pos=[x, 0, 0], i=i)
    for u, t, x, i in (("me", 0, 0, 50), ("mate", 0, 50, 51), ("rival", 1, 100, 52), ("other", 1, 150, 53))
)
s.players = [me, rival]
p = Match(s, watch=clock)
z = kill_modes.HotShot(s, lambda: s.n, p, lambda: None, watch=clock)
z.arena, z.returns = modes.MAPS["attica"], []
people = [me, mate, rival, other]
z.living = lambda: [(x.u, x.team, x.pos) for x in people]
z.index = lambda who, q: 2 if q and q.u == who else next(x.i for x in (me, mate, rival, other) if x.u == who)
picks, marks = [], []
z.picks = lambda who, points: picks.append((who, points))
z.paint = lambda title, pos, owner=None, hidden=None: marks.append((owner, hidden))
p.begins()
p.stage = IN_GAME


def turn(seconds=0.25):
    T[0] += seconds
    z.turn()


z.falls("other", 1, [0.5, 0, 0])
turn()
assert p.points == [1, 0] and picks == [("me", 50)] and not z.bounties  # a rival's
z.falls("mate", 0, [0.5, 0, 0])
turn()
assert p.points == [1, 0] and len(picks) == 1 and not z.bounties  # a teammate's: only taken away
z.falls("other", 1, [0.5, 9, 0])
turn()
assert len(z.bounties) == 1  # on another floor
assert z.wants([1, 0, 0], 0) == [0.5, 9, 0] and z.wants([90, 0, 0], 0) is None
assert [op for op, _, _ in z.objects()] == [43, 469, 25]
turn(kill_modes.STAYS + 1)
assert not z.bounties
for _ in range(2):
    z.falls("other", 1, [0.5, 0, 0])
    turn()
assert z.hot == "me" and p.points == [3, 0]
turn()
assert marks == [(50, "me")]
z.falls("other", 1, [0.5, 0, 0])
turn()
assert p.points == [6, 0]  # worth three to the Hot Shot
people.remove(me)
z.falls("me", 0, [100, 0, 0])
assert z.hot is None and len(z.bounties) == 3 and all(math.dist(b[0], [100, 0, 0]) < 1.5 for b in z.bounties)
turn()
assert p.points == [6, 3] and z.hot == "rival"
people.remove(rival)
turn()
assert z.hot is None and not z.held  # died alone
assert {25, 43, 401, 469, 489} <= valid(s)
print("kill modes fine")
