"""What each faction has all the time, and who appears on the minimap; every message goes through the reader of the game."""

import os

os.environ["FR_PREPARES"] = "0"
from gamefiles.emulator import Emulator
from server import attachments, passives, scoreboard, skills, tables, weapons
from server.bot_aim import Aim
from server.proxy import varint
from tests.bot_match import T, match

e = Emulator()
e.uids += [bytes([k & 255, k >> 8, 1] + [7] * 13) for k in range(900)]
for op, b in (
    (7, passives.op7(2, [(300, 2), (301, 22), (302, 0)])),
    (524, passives.op524(300, True)),
    (524, passives.op524(300, False)),
    (17, scoreboard.op17_falls(300, 2, 400, (1, 2, 3), 5000)),
    (40, varint(2) + varint(500) + b"\0" + varint(501) + bytes(7)),
    (45, skills.op45(2, 500, 501, 4)),
):
    assert e.parse(op, b)[1:] == (True, 1, 0), (op, e.parse(op, b)[1:])
G = tables.load("scripts")
assert all(s in G for s in passives.SCRIPT.values()) and all(s in G for _, s in skills.STATUS.values() if s)

s, p, z, g, board = match("deathmatch", 3, 3)
P = g.passives
clock = lambda: T[0]
P.watch = clock
while g.waiting or not all(b.alive() for b in g.L):
    T[0] += 0.3
    g.turn()
foes, mates = [b for b in g.L if b.team], [b for b in g.L if not b.team]
for k, b in enumerate(g.L):  # everybody still, far from each other
    b.who, b.pos, b.turn, b.health, b.ms = 8, [100.0 * k, 0, 0], lambda: None, 100, 7
passives.random.random = lambda: 0


def wait(seconds):
    for _ in range(round(seconds / 0.05)):
        T[0] += 0.05
        P.turn()


# Cleaners: 2 a second, for 4 seconds from the last bullet; not their teammates, nor with another faction
a, b, c = foes[0], mates[0], mates[1]
P.lights(a, b.u, a.weapon)
wait(5)
assert b.health == 100
a.who = passives.CLEANERS
P.lights(a, b.u, a.weapon)
P.lights(a, foes[1].u, a.weapon)
wait(2.1)
P.lights(a, b.u, a.weapon)
wait(6)
assert b.health == 100 - 2 * 6 and foes[1].health == 100 and not P.fires, b.health
b.health = 1
P.lights(a, b.u, a.weapon)
s.L.clear()
wait(1.1)
assert not b.alive() and board.J[a.u]["kills"] == 1
b.health = 100

# GS-Kommando: the head like the body
b.who = passives.GSK
assert P.helmet(b.u) and not P.helmet(c.u)
aim, w = Aim(3, next(iter(weapons.BOTS)), []), weapons.damage
aim.pellets = 1
weapons.damage = lambda weapon, d, head: 99 if head else 10
passives.random.gauss = lambda m, s: 0
from server import bot_aim

bot_aim.random.gauss, up = (lambda m, s: s), bot_aim.math.tan
bot_aim.math = type("m", (), dict(tan=staticmethod(lambda x: 0.55 / 0.7 / 10 / 1 if x else 0), radians=staticmethod(lambda x: x)))
bot_aim.random.gauss = lambda m, s: 0.55 if abs(s - 0.55 / 1) < 0.01 else 0
r = [aim.fire(0, 10, 1, helmet=x)[1] for x in (False, True)]
assert r == [True, True]
weapons.damage = w

# Libertad: themselves and the teammates around, not the others nor those who burn
b.who, c.who, a.who = 8, passives.LIBERTAD, 8
c.pos, b.pos, a.pos = [0, 0, 0], [5, 0, 0], [2, 0, 0]
mates[2].pos = [7, 0, 0]
for x in g.L:
    x.health = 50
wait(3.1)
assert c.health == b.health > 55 and a.health == mates[2].health == 50, [x.health for x in g.L]


# the minimap: a rival who shoots, for a second; not those of Echelon; teammates always, and also while they shoot
class You:
    u, i, team, faction, health = "you", 900, 0, 8, 100
    pos = staticmethod(lambda: (0, 0, 3))
    lives = staticmethod(lambda: True)


L = []
g.H[:] = [You]
m = passives.Minimap(g, lambda h, op, b: L.append((op, b)), clock)


def look(seconds=0.3):
    L.clear()
    T[0] += seconds
    m.turn()
    return [b for op, b in L if op == 524], [b for op, b in L if op == 7]


heard, seen = look()
assert not heard and len(seen) == 1 and all(varint(x.i) + b"\2" in seen[0] for x in mates)
assert look() == ([], [])
m.shot(a.u), m.shot(b.u)
heard, seen = look()
assert heard == [passives.op524(a.i, True)] and seen == [passives.op7(2, [(b.i, 22)])]
heard, seen = look(1)
assert heard == [passives.op524(a.i, False)] and seen == [passives.op7(2, [(b.i, 2)])]
a.who = passives.ECHELON
m.shot(a.u)
assert look() == ([], [])
a.who = 8
m.shot(a.u), look(), L.clear()
m.gone(a.i)  # they leave while they are heard: first off the minimap
m.gone(a.i)
assert L == [(524, passives.op524(a.i, False))]

quiet = next(u for u, x in attachments.ATTACHMENTS.items() if x["quiet"])
assert passives.silenced(weapons.M4, [(quiet, 0)]) and not passives.silenced(weapons.M4, [])
print("good")
