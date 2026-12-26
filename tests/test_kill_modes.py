"""server/kill_modes.py without the game: Team Deathmatch and Hot Shot played by bots on a real map, and every message through the real reader."""

import math
import types

from server import kill_modes, modes
from server.announcer import POINTS
from server.match_state import ENDED, IN_GAME, Match
from tests.bot_match import Sender, T, clock, match, run
from tests.bot_match import valid as reads

valid = lambda s: reads(s, (25, 33, 401, 469, 489))

# who can play them
for name, m in modes.MAPS.items():
    assert modes.fits("deathmatch", name) == modes.fits("freeforall", name) == modes.fits("hotshot", name) == (not m["phases"]), name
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

# Free For All: all of them bring down and are brought down, and it ends when one gets to the limit
s, p, z, g, board = match("freeforall", 3, 3)
assert len({b.team for b in g.L}) == 6 and not p.kills and p.limit == 30
p.limit = 8
run(p, z, g, 600, until=lambda: p.stage == ENDED)
kills = sorted((j["kills"] for j in board.J.values()), reverse=True)
assert p.stage == ENDED and kills[0] == 8 and p.seen() == kills[:2] and sum(k > 0 for k in kills) > 3, kills
assert sum(kills) == sum(j["deaths"] for j in board.J.values())
best = max(board.J.values(), key=lambda j: j["kills"])
assert p.winner() == best["team"]
reads(s, (33, 34, 35, 278, 285))
print("free for all", kills)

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
z.picks = lambda who, what, n: picks.append((who, POINTS[what] * n))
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
