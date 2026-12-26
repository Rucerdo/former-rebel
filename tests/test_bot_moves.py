"""How a bot moves and aims (server/bot_moves.py, bot_aim.py): what a real player's game sent, jumps and slides told whole and in order, and an aim that settles."""

import math
import random
import struct

from server import bot_moves as M
from server import bots as BT
from server import weapons
from server.bot_aim import Aim

# recorded from a player: looking to 272 degrees and running straight on; in the air
assert BT.heading_bytes(math.radians(272), math.radians(272)).startswith(b"\0" + BT.zz(3195) + b"\0" + BT.zz(32767))
assert BT.heading_bytes(math.radians(260), math.radians(215))[:4] == BT.zz(-2259) + BT.zz(2259)  # to the front and left
assert BT.heading_bytes(1, None)[:4] == bytes(4) and BT.gesture(-0x40, M.IN_AIR) == bytes.fromhex("010010")


def tell(m, t, s, step=lambda t: None):
    """the gestures and states of the orders of s seconds, 20 per second"""
    L = []
    for _ in range(round(s * 20)):
        t += 0.05
        step(t)
        L.append((m.state, m.take_gestures(t), m.lift(t)))
    return L


m = M.Moves()
m.jump(10)
L = tell(m, 10, 1)
assert [k for _, g, _ in L for k in g] == [M.JUMP, M.IN_AIR, M.FALLS, M.ENDS] and 0.45 < max(h for _, _, h in L) <= M.JUMP_HEIGHT and L[-1][2] == 0
m = M.Moves()
gone = [0]


def step(t):
    d = m.pace(M.SPRINT, 0.05)
    gone[0] += d
    m.moved(t, d, 0.0)


tell(m, 0, 1, step)
assert m.state == M.SPRINTS and 6.2 < gone[0] < 6.6
m.slide(1)
L = tell(m, 1, 2, step)
assert [k for _, g, _ in L for k in g] == [M.SLIDE, M.SLIDE_ENDS, M.JUMP, M.IN_AIR, M.FALLS, M.ENDS], L
assert 6 <= sum(s == M.SLIDES for s, _, _ in L) <= 9 and m.state == M.SPRINTS
m.slide(3)
assert m.slides is None  # not again so soon
assert abs(M.towards(3.0, -3.0, 0.1) - 3.1) < 1e-9 and abs(M.towards(0, 0.05, 0.1) - 0.05) < 1e-9
# the game cuts the match if something appears with an angle beyond half a turn
g = 3.0
for _ in range(20):
    g = M.towards(g, -2.0, 0.1)
    assert -math.pi <= g <= math.pi
yaw = lambda m: struct.unpack("<4f", m[:16])[3]
for g, right in ((3.1, 3.1), (3.3, 3.3 - 2 * math.pi), (-4, 2 * math.pi - 4), (0, 0)):
    assert abs(yaw(BT.op27((1, 2, 3), g, 1, 2, 3, 100)) - right) < 1e-5
    assert abs(yaw(BT.op32((1, 2, 3), g, 1, 2, 100, 0, 1, 3, 4, 5)) - right) < 1e-5

random.seed(4)


def kills_in(level, weapon, d):
    """average seconds until 100 of health are gone, standing still"""
    s = 0
    for _ in range(150):
        a, t, health = Aim(level, weapon), 0.0, 100
        while health > 0 and t < 60:
            t += 0.05
            if a.can(t, t):
                health -= a.fire(t, d, a.error(t, False, 0))[0]
        s += t / 150
    return s


for u in weapons.BOTS:
    s = [[round(kills_in(n, u, d), 1) for d in (5, 12, 25)] for n in (1, 2, 3)]
    print(weapons.title(u), s)
    assert s[0][1] > s[1][1] > s[2][1], "harder kills sooner"
    assert s[1][0] > 0.7, "no chance to answer"
a = Aim(2, weapons.M4)
assert a.error(0, False, 0) > 2 * a.error(5, False, 0) and a.error(5, True, 90) > 2 * a.error(5, False, 0)
print("good")
