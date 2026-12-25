"""server/flags.py without the game: Capture the Flag played by bots on a real map, rule by rule, and every message through the real reader."""

import math

from server import flags, modes
from server.announcer import FLAG_RETURNED, FLAG_SCORED, FLAG_TAKEN
from server.match_state import IN_GAME
from tests.bot_match import T, alone, match, run, turn
from tests.bot_match import valid as reads

valid = lambda s: reads(s, (25, 33, 401, 469, 470, 471, 486, 489))

for name, m in modes.MAPS.items():
    assert modes.fits("flags", name) == (not m["phases"]), name
    if "flags" in m:
        for team in (0, 1):  # each one with its base on its side
            home = [math.dist(m["flags"]["bases"][team], p[:3]) for p in m["flags"]["starts"][team]]
            away = [math.dist(m["flags"]["bases"][1 - team], p[:3]) for p in m["flags"]["starts"][team]]
            assert max(home) < min(away) and len(m["flags"]["returns"][team]) > 8, (name, team)

# a whole match, only with bots
s, p, z, g, board = match("flags", 4, 4)
assert p.limit == 4 and not p.kills and [x["owner"] for x in z.Z] == [0, 1]
run(p, z, g, 1000)
how = [t for op, _, t in s.L if op == 471]
assert p.stage != IN_GAME and len(how) > 20, (p.stage, p.points, len(how))
valid(s)
print("flags", p.points, "notices", len(how), "seconds", round(T[0] - 1000))

s, p, z, P, picks = alone("flags", ("me", 0, (0, 0, 0)), ("mate", 0, (5, 0, 0)), ("rival", 1, (900, 0, 0)))
A, B = z.arena["flags"]["bases"]
away = [500, 0, 500]
turn(p, z)
P["mate"].pos = list(A)
turn(p, z)
assert z.F[0]["home"] and z.F[1]["home"]  # one's own stays where it is
P["mate"].pos, P["me"].pos = away, list(B)
turn(p, z)
assert z.F[1]["who"] == "me" and not z.F[1]["home"] and picks == [("me", FLAG_TAKEN)] and z.insists("me")
assert z.wants(P["me"].pos, 0, "me") == A
P["rival"].pos = list(A)
turn(p, z)
assert z.F[0]["who"] == "rival"
P["rival"].pos = [A[0] + 20, A[1], A[2]]
P["me"].pos = list(A)
turn(p, z)
assert p.points == [0, 0] and z.F[1]["who"] == "me"  # the own one is not at home
gone = P.pop("rival")
z.falls("rival", 1, gone.pos)
turn(p, z)
assert z.F[0]["who"] is None and z.F[0]["at"] == gone.pos and not z.F[0]["home"]
P["mate"].pos = list(gone.pos)
turn(p, z)
assert z.F[0]["home"] and picks[-2:] == [("mate", FLAG_RETURNED), ("me", FLAG_SCORED)] and p.points == [1, 0] and z.F[1]["home"]
P["me"].pos = list(B)
turn(p, z)
P["me"].pos = [B[0] + 9, B[1], B[2]]
turn(p, z)
gone = P.pop("me")
z.falls("me", 0, gone.pos)
turn(p, z, flags.Flags.BACK - 2)
assert not z.F[1]["home"]
turn(p, z, 4)
assert z.F[1]["home"]  # by itself
P["me"] = gone
assert [op for op, _, _ in z.objects()].count(469) == 2
P["me"].pos = list(B)
p.sets(3)
turn(p, z, 6)
assert p.stage == IN_GAME and p.late  # somebody has a flag: the match goes on
P["me"].pos = list(A)
turn(p, z, 0.5)
assert p.points == [2, 0]
turn(p, z, 40)
assert p.stage != IN_GAME
z.take_off()
assert not z.F and not z.Z
assert {25, 401, 469, 470, 471, 486, 489} <= valid(s)
print("flags fine")
