"""server/zone_control.py without the game: the three phases with the original zones, and every message through the real reader."""

import os
import struct

os.environ["FR_PREPARES"] = "0"  # without waiting for closed doors
import os

from gamefiles.emulator import Emulator
from server import modes
from server.capture import inside
from server.match_state import ENDED, IN_GAME, PREPARES, ROUND_ENDED, Match, op271, op486

t = [0.0]
me = [None]
n = [10]
o = []


def send(op, b, x):
    o.append((op, b, x))
    if op == 26:
        n[0] += b[1]  # the first byte is a zero; then how many


p = Match(send, watch=lambda: t[0])
c = modes.create("zonecontrol", "midway", send, lambda: n[0], p, lambda: me[0], watch=lambda: t[0])


def run_for(s):
    for _ in range(int(s * 4)):
        t[0] += 0.25
        p.turn()
        c.turn()


p.begins()
c.charge()
assert p.limit == 500 and p.lasts == 180
Z = {z["title"]: z for z in c.Z}
import random


def en(k):
    z = Z[k]
    x, y, w = z["pos"]
    while 1:
        q = (x + random.uniform(-9, 9), y, w + random.uniform(-9, 9))
        if inside(z, q):
            return q


a = c.spawn_point()
assert 1640 < a[0] < 1680, a
p.falls(1)
assert p.points == [0, 0]  # kills give no points
me[0] = en("C")
run_for(10)
assert Z["C"]["prog"] == 0  # locked
me[0] = en("A")
run_for(30)
assert 0.4 < Z["A"]["prog"] < 0.6
me[0] = None
run_for(50)
assert 0.4 < Z["A"]["prog"] < 0.6  # what was done stays
run_for(20)
q = p.until
me[0] = en("A")
run_for(31)
assert Z["A"]["owner"] == 0 and p.points == [100, 0] and p.until == q + 90 and Z["C"]["locked"]
me[0] = None
c.people = {0: [en("B")] * 3, 1: []}.get
run_for(19)
assert Z["B"]["owner"] == 1
run_for(2)
c.people = lambda e: []  # three take it in 20 s
assert c.phase == 1 and not Z["C"]["locked"] and Z["D"]["locked"] and Z["E"]["locked"]
for k in ("C", "D", "E"):
    me[0] = en(k)
    run_for(60.5)
assert p.points == [500, 0] and p.stage == ROUND_ENDED and p.beat > 200, (p.points, p.stage)
me[0] = None
whole = p.beat
# second round: the others attack, with no more time than the first ones took
run_for(8.5)
assert p.stage == PREPARES and p.round == 1 and c.attacker == 1 and Z["A"]["owner"] == 0 and Z["C"]["locked"] and p.points == [500, 0]
b = c.spawn_point(1)
assert 1640 < b[0] < 1680 and not 1640 < c.spawn_point(0)[0] < 1680, b
run_for(5)
assert p.stage == IN_GAME and p.until - t[0] <= 180
rivals = {}
c.people = lambda e: rivals.get(e, [])
rivals[0] = [en("A")]
run_for(10)
assert Z["A"]["prog"] == 0  # the defenders take nothing
rivals.clear()
for k in "ABCDE":
    rivals[1] = [en(k)] * 3
    run_for(20.5)
assert p.points == [500, 500] and p.stage == ENDED and p.winner() == 1  # everything, and quicker
rivals.clear()
run_for(28)
assert p.stage == IN_GAME and p.round == 0 and c.attacker == 0 and c.phase == 0 and Z["A"]["owner"] == 1 and Z["C"]["locked"] and p.points == [0, 0]

# overtime: it does not end while somebody is on a zone, and the bar takes 5 s to empty
run_for(165)
me[0] = en("A")
run_for(20)
assert p.stage == IN_GAME and p.late and p.late[3] and t[0] > p.until
me[0] = None
run_for(3)
assert p.stage == IN_GAME and 1.5 < p.late[0] < 2.6 and not p.late[3]
me[0] = en("A")
run_for(1)
left = p.late[0]
me[0] = None
run_for(left + 1.5)
assert p.stage == ROUND_ENDED and not p.late and 30 < p.points[0] < 50 and p.beat is None
part = p.points[0]
run_for(14)
assert p.stage == IN_GAME
rivals[1] = [en("A")]
run_for(part * 0.6 + 2)
assert p.stage == ENDED and p.points == [part, part + 1] and p.winner() == 1  # it got further: there is nothing else to play
rivals.clear()
run_for(28)
run_for(181)
assert p.stage == ROUND_ENDED  # nobody comes near: no overtime
run_for(14 + 181)
assert p.stage == ENDED and p.winner() is None
e = Emulator()
e.uids += [bytes([k & 255, k >> 8] + [7] * 14) for k in range(1, 900)]
D = {(a, b): x for a, b, x in o if a != 26}
for (a, b), x in D.items():
    r = e.parse(a, b)
    assert r[1:] == (True, 1, 0), (x, b.hex(), r[1:])
print("good:", len(o), "messages,", len(D), "distinct and valid")
# rounds and overtime as the game reads them
m = e.parse(271, op271([(180, 95.5, 0, [500, 0])], 120))[0]
assert e.read_u32(m + 0x18) == 2 and [e.read_u32(m + 0xA8 + 4 * k) for k in range(3)] == [1, 0, 0]  # two rounds, and one won by the first team
r = e.read_u64(m + 0x10)
assert [e.read_u32(r + x) for x in (0x10, 0x20, 0x28)] == [1, 180000, 95500] and e.read_u32(e.read_u64(r + 0x30)) == 500
for stopped in (False, True):
    m = e.parse(486, op486(0.5, 0.2, stopped))[0]
    assert struct.unpack("<2f2?", e.read(m + 0x10, 10)) == (0.5, struct.unpack("<f", struct.pack("<f", 0.2))[0], True, stopped)
