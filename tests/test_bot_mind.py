"""How the bots behave as people do, on a real map and without the game: cover, waiting, revenge, reloads and emojis."""

import math
import os
import random
import time
import types

os.environ.update(FR_RIVAL="3", FR_BOT_ABILITIES="0")
from server import bot_mind, bots, tables, weapons
from server.room import mesh_nav
from server.scoreboard import Scoreboard

random.seed(5)
bots.WEAPON = weapons.M4
nav = mesh_nav("echelon")
S = []
now = [time.time()]
bots.time = types.SimpleNamespace(time=lambda: now[0])  # a clock of its own: it does not have to wait
Z = types.SimpleNamespace(ALONE=False, Z=[], ONE_LIFE=False, RESPAWN=5, falls=lambda *a: None, wants=lambda *a: None, spawn_point=lambda *a: (0, 0, 0, 0))
n = [500]


def table():
    n[0] += 10
    return n[0]


F = Scoreboard(lambda o, b, t=None: S.append((o, b, t)), table)
you = [None]
g = bots.Bots(
    lambda o, b, t=None: S.append((o, b, t)), table, Z, lambda: you[0], lambda: you[0] is not None, lambda d: False, None, nav, 3, 0, thread=False, scoreboard=F
)
F.join_up(g.H[0].u, 2, "You", 0, b"\0\0")

# two spots that see each other, ten metres apart or more
while True:
    a = nav.random_point([sum(v[k] for v in nav.V) / len(nav.V) for k in range(3)], 60)
    b = a and nav.random_point(a, 16)
    if b and 10 < math.dist(a, b) < 16 and abs(a[1] - b[1]) < 1 and nav.shows(a, b) and nav.ground(a)[0] not in nav.traps:
        break
A, B, C = g.L
for k, x in enumerate(g.L):
    x.create(list(a), math.atan2(b[0] - a[0], b[2] - a[2]))


def run_for(x, seconds, each=lambda: None):
    for _ in range(int(seconds / 0.05)):
        now[0] += 0.05
        x.turn()
        each()


# badly hurt, it gets out of sight and comes back when it is well
hidden, slowest, came_out = 0, 0, 0
for _ in range(12):
    you[0] = list(b)
    A.create(list(a), math.atan2(b[0] - a[0], b[2] - a[2]))
    A.mind.bold, A.mind.again, A.bomb, A.think = 0.2, 0, now[0] + 99, 0
    run_for(A, 0.4)
    assert A.seen
    A.blow(65)
    out = [0]
    t = time.perf_counter()
    for _ in range(100):
        now[0] += 0.05
        k = time.perf_counter()
        A.turn()
        slowest = max(slowest, time.perf_counter() - k)
        out[0] += not nav.shows(A.pos, b)
    hidden += out[0] > 20
    run_for(A, 8)
    came_out += A.health == 100 and not A.mind.refuge
print("hides", hidden, "and comes out", came_out, "of 12; slowest turn %.0f ms" % (slowest * 1000))
assert hidden >= 7 and came_out >= 9
A.create(list(a), 0)  # a bold one that is well stays
A.mind.bold = 1
assert not A.mind.hurt(60, True) and not A.mind.hurt(100, False) and bot_mind.Mind(1).hurt(1, True) is False

# somebody goes out of sight: now and then it waits for them, looking there
waited = 0
for _ in range(20):
    you[0] = list(b)
    B.create(list(a), math.atan2(b[0] - a[0], b[2] - a[2]))
    B.mind.bold, B.bomb, B.think = 0.1, now[0] + 99, 0
    run_for(B, 0.4)
    p = list(B.pos)
    you[0] = None
    B.hunt = (list(b), now[0] + 8)
    run_for(B, 0.6)
    off = abs(bots.apart(math.atan2(b[0] - B.pos[0], b[2] - B.pos[2]), B.heading))
    waited += math.dist(p, B.pos) < 2.5 and off < 0.5
print("waits", waited, "of 20")
assert 5 <= waited <= 20

# nobody around: it reloads what is missing, and the others see it
B.create(list(a), 0)
B.aim.left = 3
x = len(S)
run_for(B, 3)
assert B.aim.left == B.aim.clip and any(o == 17 and m == bots.reloads(B.i, 3, 5 * B.aim.clip) for o, m, _ in S[x:])

# on the way it looks aside now and then
B.create(list(a), 0)
m = bot_mind.Mind(3)
L = [m.aside(k * 0.05) for k in range(2400)]
assert 0.05 < sum(v is not None for v in L) / len(L) < 0.3 and all(abs(v) < 1.2 for v in L if v is not None)

# whoever sees a teammate fall goes for the one who did it
you[0] = list(b)
B.create(list(a), 0), C.create(list(a), 0)
B.mind.bold, B.seen, B.hunt = 0.9, 0, None
g.yours(C.u, 500)
assert B.hunt and B.hunt[0] == list(b) and B.alert

# emojis: beside the kill, once, and only for the last one
tables.load.cache_clear()
kept, tables.load = tables.load, lambda name: {"77CAF215622AA1200002FACC4954B1CE": "Approval", "77CAF215622AA1450002FB2828F973C3": "Funny"}
bot_mind.ANSWERS = 1
C.create(list(a), 0)
g.answers.clear()
x = len(S)
g.yours(C.u, 500)
i, event = F.last[C.u]
assert len(g.answers) == 1 and not any(o == 476 for o, *_ in S)
now[0] += 3
g.waiting = []
g.turn()
(m,) = [m for o, m, _ in S[x:] if o == 476]
assert m.endswith(bots.varint(i) + bots.varint(C.i)) and C.u not in F.last
F.reacts(C.u, "77CAF215622AA1200002FACC4954B1CE")
assert sum(o == 476 for o, *_ in S) == 1
F.last[C.u] = i, event
F.reacts(C.u, b"\1\2", b"another")
assert sum(o == 476 for o, *_ in S) == 1
tables.load = kept
print("good")
