"""The modes with one life, flags and a vehicle in a real room with two players, without the game: who falls does not come back until the next round, each player gets
their own notices, and whoever arrives halfway gets everything there is on the map."""

import math
import os
import time

os.environ.update(FR_RIVALS="0", FR_ALLIES="0", FR_BOTS_DELAY="0", FR_PREPARES="2", FR_MODE="bomb", FR_MAP="dumbo", FR_RESPAWN="1")
from server import equipment, room
from server.match_state import IN_GAME, PREPARES, ROUND_ENDED
from server.proxy import rd_varint
from tests.pretend_player import SELF, R, misread, put_in, zz

RESPAWN, KEY = b"\x9b\1", b"\x81\2"


def wait(until, seconds=12):
    t = time.time()
    while not until():
        assert time.time() - t < seconds, "it does not happen"
        time.sleep(0.03)


def stands_up(*players):
    """the game sends its orders again after coming back"""
    for _ in range(45):
        for c in players:
            c.order()
        time.sleep(0.005)
    time.sleep(0.2)


def last(c, op):
    return next((m for o, m in reversed(c.M) if o == op), None)


a, pa, ta = put_in("Ann", "1.1.1.1", dict(faction=2, loadout=0))
b, pb, tb = put_in("Bert", "2.2.2.2", dict(faction=8, loadout=3, character=1))
S = room._S
A, B = S.H
z = S.zones
z.BETWEEN, z.AGAIN = 1, 2.5
bomb = z.arena["bomb"]
far = tuple(bomb["starts"][1][0][:3])
pb.pos = far
wait(lambda: S.pvp.stage == IN_GAME and z.open)
assert (A.team, B.team, z.attacker) == (0, 1, 0)

# the detonator is Ann's: each one sees the carrier with their own numbers
pa.pos = tuple(bomb["detonator"])
wait(lambda: z.carrier == A.u)
time.sleep(0.2)
assert rd_varint(last(a, 489), 1)[0] == 2 and rd_varint(last(b, 489), 1)[0] == A.i

# she falls and does not come back, however much she asks for it
with S.k:
    A.wound(500)
assert not A.lives()
wait(lambda: S.pvp.stage == ROUND_ENDED)
assert S.pvp.points == [0, 1] and z.carrier is None and not z.detonator
x = len(a.M)
for _ in range(3):
    a.send_to(RESPAWN)
    time.sleep(0.1)
assert not A.lives() and not any(o == 155 for o, _ in a.M[x:])
with S.k:
    B.health = 40
wait(lambda: S.pvp.stage == PREPARES)
wait(lambda: any(o == 155 for o, _ in a.M[x:]))  # the next round brings her back
stands_up(a, b)
assert A.lives() and A.health == 100 and B.health == 100
wait(lambda: S.pvp.stage == IN_GAME and z.open)
print("one life fine")

# Bert attacks now, and holds the key at a terminal
assert z.attacker == 1
pa.pos = tuple(bomb["starts"][1][0][:3])
pb.pos = tuple(bomb["detonator"])
wait(lambda: z.carrier == B.u)
z.PLANTS = z.DEFUSES = 0.6
where = bomb["sites"][1][:3]
pb.pos = (where[0] + 2.8, where[1], where[2])
time.sleep(1.2)
assert z.armed is None  # too far without the key
key = lambda state: KEY + SELF + equipment.uid_wire(z.names[1]) + zz(0) + zz(state) + bytes(12)
b.send_to(key(0))
wait(lambda: z.armed == 1, 4)
b.send_to(key(2))
wait(lambda: not z.keys)
assert 30 < S.pvp.until - time.time() <= 40
pa.pos = (where[0], where[1], where[2] + 1.5)  # and Ann defuses it just by standing there
wait(lambda: z.defused, 4)
assert S.pvp.points == [1, 1] and S.scoreboard.J[A.u]["points"] >= 2000 and S.scoreboard.J[B.u]["points"] >= 2000
print("bomb fine")

# whoever falls out of the map in the middle of a round also waits
wait(lambda: S.pvp.stage == IN_GAME and z.open)
x = len(b.M)
b.send_to(RESPAWN)
wait(lambda: S.pvp.stage == ROUND_ENDED)
assert S.pvp.points == [2, 1] and not any(o == 155 for o, _ in b.M[x:])

# other modes of the same world, with a player who leaves and another one who arrives halfway
for mode, needs in (("elimination", ()), ("flags", (25, 469, 470)), ("hotshot", ())):
    with S.k:
        S.change(mode, "dumbo")
    stands_up(a, b)
    wait(lambda: S.pvp.stage == IN_GAME)
    wait(lambda: A.lives() and B.lives())
    if mode == "elimination":
        with S.k:
            S.zones.COMES = 0.5
        pa.pos = tuple(S.zones.arena["elimination"]["trophy"])
        wait(lambda: S.pvp.points == [1, 0])
    if mode == "flags":
        pa.pos = tuple(S.zones.base(1))
        wait(lambda: S.zones.F[1]["who"] == A.u)
        time.sleep(0.2)
        assert zz(63) in last(a, 471)[:2] and zz(61) in last(b, 471)[:2]  # YOU have it; it is stolen
        c, pc, tc = put_in("Cleo", "3.3.3.3", dict(faction=1, loadout=1))
        assert set(needs) <= {o for o, _ in c.M}
        pc.pos = far
        assert len(S.H) == 3 and S.H[2].lives()
        x = len(a.M)
        with S.k:
            A.wound(500)
        wait(lambda: S.zones.F[1]["at"])
        pa.pos = far
        a.send_to(RESPAWN)
        wait(lambda: any(o == 155 for o, _ in a.M[x:]))
        stands_up(a)
        assert A.lives()  # here they do come back
        x, before = len(b.M), time.time()
        with S.k:
            B.wound(500)
        wait(lambda: any(o == 155 for o, _ in b.M[x:]))  # without asking for it, on their own after 8 seconds
        assert 7.5 < time.time() - before < 9.5
        stands_up(b)
        assert B.lives()
        bad = misread(c)[0]
        assert not bad, bad[:4]
        c.q.put(b"")
        wait(lambda: len(S.H) == 2)
    print(mode, "fine")
for c in (a, b):
    bad, n, _ = misread(c)
    assert not bad and n > 30, bad[:4]
a.q.put(b"")
b.q.put(b"")
wait(lambda: not S.living)
assert S.failures == 0, [t for t in R if "FAILURE" in t][:1]

# the vehicle, in another world
os.environ.update(FR_MODE="escort", FR_MAP="midway")
a, pa, ta = put_in("Ann", "1.1.1.1", dict(faction=2, loadout=0))
S = room._S
A = S.H[0]
z = S.zones
wait(lambda: S.pvp.stage == IN_GAME)
assert math.dist(pa.pos, z.pos) > 6
pa.pos = tuple(z.pos)
wait(lambda: z.at > 2)
b, pb, tb = put_in("Bert", "2.2.2.2", dict(faction=8, loadout=3))
assert {27, 468, 490} <= {o for o, _ in b.M}
pb.pos = (0.0, 0.0, 0.0)


def beside():
    pa.pos = tuple(z.pos)
    return z.doing(A.u) == "EscortingPayload" and 398 in {o for o, _ in b.M}


wait(beside)
assert rd_varint(last(b, 489), 1)[0] == z.i
with S.k:
    S.change("tilt", "zoo")
stands_up(a, b)
wait(lambda: S.pvp.stage == IN_GAME)
z = S.zones
pa.pos = tuple(z.pos)
wait(lambda: z.at > z.long / 2 + 1)
for c in (a, b):
    bad, n, _ = misread(c)
    assert not bad and any(o == 79 for o, _ in c.M), bad[:4]
assert S.failures == 0
print("vehicles fine")
print("room modes fine")
