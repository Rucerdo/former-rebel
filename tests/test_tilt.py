"""The Tilt of server/vehicle.py without the game: played by bots on a real map, rule by rule, and every message through the real reader."""

from server.match_state import ENDED, IN_GAME
from tests.bot_match import alone, match, run, turn
from tests.bot_match import valid as reads

valid = lambda s: reads(s, (27, 33, 79, 271, 272, 398, 399, 400, 468, 471, 472, 486, 488, 489, 490))

# a whole match, only with bots
s, p, z, g, board = match("tilt", 4, 4, "zoo")
assert z.starts(0) != z.starts(1)
far = []
run(p, z, g, 1000, lambda: far.append(z.at))
assert p.stage == ENDED and max(p.points) > 5 and max(far) - min(far) > 10, (p.stage, p.points)
valid(s)
print("tilt", p.points, "between", round(min(far)), "and", round(max(far)), "of", round(z.long))

away = [9000.0, 0.0, 0.0]
beside = lambda: [z.pos[0] + 1, z.pos[1], z.pos[2]]


def push(seconds, *who):
    for _ in range(round(seconds / 0.25)):
        for u in who:
            P[u].pos = beside()
        turn(p, z)


# Tilt: the furthest counts
s, p, z, P, picks = alone("tilt", ("me", 0, away), ("rival", 1, away), arena="zoo")
turn(p, z)
half = z.long / 2
assert z.at == half and all(z.metre(q[:3]) < half for q in z.starts(0)) and all(z.metre(q[:3]) > half for q in z.starts(1))
push(20, "me")
assert z.at > half + 35 and p.points[0] > 25 and p.points[1] == 0 and z.side() == 0
P["me"].pos = list(away)
turn(p, z, 0.5)
mine = p.points[0]
push(30, "rival")
assert z.at < half and p.points[0] == mine and 0 < p.points[1] < mine and z.side() == 1
push(2, "me", "rival")
assert z.speed == 0 and z.side() == 12
P["me"].pos = list(away)
while p.stage == IN_GAME:
    push(0.25, "rival")
assert p.points[1] == 100 and p.winner() == 1
valid(s)
print("tilt fine")
