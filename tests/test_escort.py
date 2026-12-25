"""The Escort of server/vehicle.py without the game: played by bots on a real map, rule by rule, and every message through the real reader."""

import math

from server import modes
from server.announcer import CHECKPOINT, ESCORTED, STOPPED
from server.match_state import ENDED, IN_GAME, ROUND_ENDED
from tests.bot_match import T, alone, match, run, turn
from tests.bot_match import valid as reads

valid = lambda s: reads(s, (27, 33, 79, 271, 272, 398, 399, 400, 468, 471, 472, 486, 488, 489, 490))

for name, m in modes.MAPS.items():
    assert modes.fits("escort", name) == modes.fits("tilt", name) == bool(m["phases"]), name
    if not m["phases"]:
        continue
    path = m["escort"]["path"]
    long = sum(map(math.dist, path, path[1:]))
    ways = [s["at"] / long for s in m["escort"]["stops"] if not s["last"]]
    assert 200 < long < 400 and len(ways) == 2 and 0.2 < ways[0] < 0.5 < ways[1] < 0.9, (name, long, ways)
    assert all(math.dist(a, b) < 2.5 for a, b in zip(path, path[1:])), name
    assert all(len(L) > 3 for side in ("attack", "defence") for L in m["escort"][side]), name
    begins = [min(math.dist(path[0], p[:3]) for p in m["escort"][side][0]) for side in ("attack", "defence")]
    assert begins[0] < begins[1], (name, begins)

# whole match, only with bots
s, p, z, g, board = match("escort", 4, 4, "midway")
assert p.limit == 1000 and p.rounds == 2 and p.lasts == 300
far = []
run(p, z, g, 3000, lambda: far.append(z.at))
assert p.stage == ENDED and z.attacker == 1 and max(far) > 40, (p.stage, p.points, max(far))
valid(s)
print("escort", p.points, "furthest", round(max(far)), "of", round(z.long), [round(r[1]) for r in p.done], "to beat", p.beat)

# Escort, one by one
away = [9000.0, 0.0, 0.0]
s, p, z, P, picks = alone("escort", ("me", 0, away), ("mate", 0, away), ("rival", 1, away), arena="midway")
stops = z.arena["escort"]["stops"]
turn(p, z)
assert z.at == 0 and z.ROLES == (1, 2) and [op for op, _, _ in z.objects()] == [27, 468, 490]
beside = lambda: [z.pos[0] + 1, z.pos[1], z.pos[2]]


def push(seconds, *who):
    for _ in range(round(seconds / 0.25)):
        for u in who:
            P[u].pos = beside()
        turn(p, z)


push(10, "me")
assert 18 < z.at < 21 and z.speed == 2 and z.doing("me") == "EscortingPayload" and p.points[0] == int(1000 * z.progress)
push(5, "mate")  # and still me, where it was
one = z.at
P["me"].pos = list(away)
push(4, "me", "mate")
assert z.speed == 2 * 1.15
push(5, "me", "rival")
P["mate"].pos = list(away)
stands = z.at
push(5, "me", "rival")
assert z.at == stands and z.speed == 0 and z.doing("rival") == "DefendingPayload"
P["rival"].pos = list(away)
before = p.until
while z.reached == 0:
    push(0.25, "me")
assert z.at == stops[0]["at"] and p.until - before == stops[0]["extra"] and z.phase == 1 and ("me", CHECKPOINT) in picks
assert z.starts(0) == z.arena["escort"]["attack"][1] and z.starts(1) == z.arena["escort"]["defence"][1]
push(4, "me")
assert z.at == stops[0]["at"]  # it waits
push(12, "me")
there = z.at
assert there > stops[0]["at"] + 15
P["me"].pos = list(away)
turn(p, z, 19)
assert z.at >= there
turn(p, z, 40)
assert z.at == stops[0]["at"] and z.speed == 0  # back, but only to the stop
assert {ESCORTED, STOPPED, CHECKPOINT} <= {what for _, what in picks}
while p.stage == IN_GAME and p.until - T[0] > 3:
    turn(p, z)
while p.stage == IN_GAME and p.until > T[0] - 20:  # over time with somebody at it
    push(0.25, "me")
assert p.stage == IN_GAME and p.late
P["me"].pos = list(away)
turn(p, z, 9)
assert p.stage == ROUND_ENDED and p.beat is None
first = p.points[0]
while p.stage != IN_GAME:
    turn(p, z)
assert z.attacker == 1 and z.at == 0 and z.phase == 0 and z.reached == 0 and p.points == [first, 0]
while p.stage == IN_GAME and T[0] < 9e4:
    push(0.25, "rival")
assert p.stage == ENDED and p.winner() == 1 and p.points[1] > first and z.at < z.long  # a bit further is enough
z.take_off()
assert z.i is None and not z.objects()
assert {27, 79, 271, 398, 399, 400, 468, 471, 486, 489, 490} <= valid(s)

# with everything done, the second attack plays against the clock
s, p, z, P, picks = alone("escort", ("me", 0, away), ("rival", 1, away), arena="esperanza")
while p.stage == IN_GAME:
    push(0.25, "me")
assert p.points[0] == 1000 and p.beat and z.at == z.long
while p.stage != IN_GAME:
    turn(p, z)
turn(p, z)
assert 472 in valid(s)
while p.stage == IN_GAME:
    push(0.25, "me", "rival")  # stopped all the time
assert p.stage == ENDED and p.winner() == 0

print("escort fine")
