"""server/rounds.py without the game: Team Elimination and Bomb played by bots on a real map, rule by rule, and every message through the real reader."""

import math
import types

from server import modes, rounds
from server.match_state import ENDED, IN_GAME, PREPARES, ROUND_ENDED
from tests.bot_match import T, alone, match, run, turn
from tests.bot_match import valid as reads

valid = lambda s: reads(s, (33, 271, 272, 401, 469, 471, 488, 489))

for name, m in modes.MAPS.items():
    assert modes.fits("bomb", name) == (not m["phases"]) and modes.fits("elimination", name) == ("elimination" in m), name
    if "bomb" in m:  # the detonator is where the attackers start
        near = [min(math.dist(m["bomb"]["detonator"], p[:3]) for p in L) for L in m["bomb"]["starts"]]
        assert near[0] < near[1] and all(len(L) > 3 for L in m["bomb"]["starts"]), name

# whole matches, only with bots
for mode, limit, seconds in (("elimination", 4, 1700), ("bomb", 6, 3000)):
    s, p, z, g, board = match(mode, 4, 4)
    assert p.limit == limit and not p.kills and p.rounds == 11
    alive = lambda: all(b.placed for b in g.L if b.health)
    run(p, z, g, seconds)
    assert p.stage == ENDED, (mode, p.points, p.stage)
    draws = sum(r[2] is None for r in p.done)
    assert max(p.points) == limit or draws == 3 or len(p.done) == 11, p.done
    assert sum(p.points) + draws == len(p.done) == p.round + 1
    deaths = [sum(board.J[b.u]["deaths"] for b in g.L if b.team == t) for t in (0, 1)]
    assert max(deaths) <= 4 * len(p.done), deaths  # one life
    valid(s)
    how = [t for op, _, t in s.L if op == 471]
    print(mode, p.points, "draws", draws, [round(r[1]) for r in p.done], {t: how.count(t) for t in sorted(set(how))})


# Team Elimination: the trophy, the draw and the last one standing
s, p, z, P, picks = alone("elimination", ("me", 0, (0, 0, 0)), ("mate", 0, (5, 0, 0)), ("rival", 1, (90, 0, 0)))
where = z.arena["elimination"]["trophy"]
turn(p, z, 50)
assert z.trophy is None and z.wants(None, 0) is None
turn(p, z, 6)
assert z.wants(None, 0) == where and z.trophy is None
turn(p, z, 10)
assert z.trophy is not None and [op for op, _, _ in z.objects()] == [43, 469]
P["rival"].pos = [where[0] + 1, where[1], where[2]]
turn(p, z)
assert p.points == [0, 1] and p.stage == ROUND_ENDED and z.trophy is None and picks[0][0] == "rival"
P["rival"].pos = [90, 0, 0]
turn(p, z, 5.5)
assert p.stage == PREPARES and p.round == 1
turn(p, z, 10.5)
assert p.stage == IN_GAME
mate = P.pop("mate")
turn(p, z)
assert p.stage == IN_GAME and "op471 notice 98" in [t for *_, t in s.L]
turn(p, z, 91)
assert p.points == [0, 1] and p.done[-1][2] is None  # nobody has touched it: a draw
turn(p, z, 16)
P.pop("rival")
turn(p, z)
assert p.points == [1, 1] and p.done[-1][2] == 0
P["rival"] = types.SimpleNamespace(u="rival", team=1, pos=[90, 0, 0], i=52)
for _ in range(2):
    assert p.stage != ENDED
    turn(p, z, 107)
assert p.stage == ENDED and p.winner() is None  # three draws end the match
valid(s)

# Bomb: pick it up, lose it, plant it, defuse it and let it explode
s, p, z, P, picks = alone("bomb", ("me", 0, (0, 0, 0)), ("mate", 0, (5, 0, 0)), ("rival", 1, (90, 0, 0)))
A, B = (s_[:3] for s_ in z.arena["bomb"]["sites"])
beside = lambda q, d=1.5: [q[0] + d, q[1], q[2]]
blown = []
z.paint = lambda *a: blown.append(a)
turn(p, z)
home = z.arena["bomb"]["detonator"]
assert z.detonator[1] == home and z.ROLES == (1, 2)
P["rival"].pos = list(home)
turn(p, z)
assert z.carrier is None  # the defenders cannot
P["rival"].pos, P["me"].pos = [90, 0, 0], list(home)
turn(p, z)
assert z.carrier == "me" and z.detonator is None and any(b[0] == 1 for op, b, _ in s.L if op == 489)
P["me"].pos = [home[0] + 3, home[1], home[2]]
turn(p, z)
gone = P.pop("me")
z.falls("me", 0, gone.pos)
turn(p, z)
assert z.carrier is None and z.detonator[1] == gone.pos
P["me"], P["mate"].pos = gone, list(gone.pos)
gone.pos = [500, 0, 500]
turn(p, z)
assert z.carrier == "mate"
P["mate"].pos = beside(A)
turn(p, z, 3)
P["mate"].pos = beside(A, 2.0)  # it moves: from the beginning
turn(p, z, 4)
assert z.armed is None and p.until - T[0] > 60
turn(p, z, 2.5)
assert z.armed == 0 and z.carrier is None and 38 < p.until - T[0] <= 40 and picks == [("mate", rounds.PLANT)]
P["mate"].pos = [500, 0, 500]
z.holds("rival", z.names[0], True)  # with the key, even while moving
for k in range(27):
    P["rival"].pos = beside(A, 2.9 - 0.4 * (k % 2))
    turn(p, z)
assert p.stage == IN_GAME
turn(p, z, 1)
assert p.points == [0, 1] and p.stage == ROUND_ENDED and z.defused and picks[-1] == ("rival", rounds.DEFUSE)
turn(p, z, 16)
assert p.stage == IN_GAME and z.attacker == 1 and z.ROLES == (2, 1) and z.armed is None and not z.defused
z.holds("rival", z.names[0], False)
P["rival"].pos = list(home)
turn(p, z)
P["rival"].pos = beside(B)
turn(p, z, 6)
assert z.armed == 1
gone = P.pop("rival")
turn(p, z)
assert p.stage == IN_GAME  # with the bomb planted, the attackers can fall
turn(p, z, 41)
assert p.points == [0, 2] and len(blown) == 1
P["rival"] = gone
turn(p, z, 16)
turn(p, z, 121)
assert p.points == [0, 3]  # nobody has planted it: the defenders win
turn(p, z, 16)
assert z.attacker == 1
P.pop("rival")
turn(p, z)
assert p.points == [1, 3]
z.take_off()
assert z.i is None and z.objects() == []
assert {43, 271, 401, 469, 471, 489} <= valid(s)
print("rounds fine")
