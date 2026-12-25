"""The pace of what the game receives, without the game: every order confirmed with its exact clock, and the bodies of the others with a steady one."""

import os
import random
import struct
import time

os.environ.update(FR_RIVALS="3", FR_ALLIES="2", FR_BOTS_DELAY="0", FR_PREPARES="1", FR_MODE="domination", FR_MAP="midway", FR_PREPARE="0", FR_BOT_ABILITIES="0")
from server import game_server as G
from server import room
from server.proxy import rd_varint, varint
from tests.pretend_player import f3, put_in, zz

signed = lambda v: (v >> 1) ^ -(v & 1)


def whole(n, d):
    return b"\xff" + varint(2 * n + 1) + b"\0" + zz(d) + bytes(4) + b"\x10\x20\x05" + varint(1000) + f3(1, 2, 3) + bytes(12) + b"\0\0\x7f\0\3"


# several orders in a message: the last one is confirmed, with the two pieces of its clock. If it brings something else than movement, the first
for base, L in ((587, (-318, -311, -304)), (15, (5, 12, 19)), (70000, (0, 7, 14))):
    m = b"\2" + zz(base) + b"\3" + whole(94, L[0]) + b"\x01" + varint(2 * 95 + 1) + b"\1" + zz(L[1]) + b"\1\2\3\4\1"
    last = b"\x46" + varint(2 * 96 + 1) + b"\2" + zz(L[2]) + b"\x10\x20\x05" + varint(1000) + f3(1, 2, 3)
    assert room.first_clock(m + last + b"\0\1") == (94, base + L[0])
    assert room.newest(m + last + b"\0\1") == (96, base + L[2])
    assert room.newest(m + last + b"\1\5\7\1") == (94, base + L[0])
assert room.newest(b"\2" + zz(5) + b"\0") is None
assert G.move_ack(b"\2" + zz(587) + b"\1" + whole(94, -318)) == varint(G.AGENT) + zz(94) + zz(269) + b"\0\0\0"

# their health goes in their own order, whatever they are doing: aiming, moving on something, using an ability...
plain = b"\2" + zz(587) + b"\1" + whole(94, -318)
for state, more in ((b"\0", b"\0"), (b"\1", b"\0"), (b"\3", b"\0"), (b"\x81\1", b"\1\1\5\x0e")):
    m = plain[:-4] + state + b"\x7f" + more + b"\3"
    e = plain[len(b"\2" + zz(587) + b"\1") : -5]
    assert G.heal(m, 40, 9000) == varint(G.AGENT) + b"\0\1" + e[:4] + zz(9000) + e[4 + len(zz(-318)) :] + zz(40) + state + b"\x7f\0\3", state
assert G.heal(plain[:-4]) is None and G.heal(b"\2\0\0") is None
assert G.since_correction(plain) == 587

# a shot says who it hits with bit 2 of the mark: a flying device brings only that one
U = ["5844454649414E54%016X" % (0x500000000 + n) for n in range(3)]
uid = lambda u: varint(int(u[16:], 16)) + varint(int(u[:16], 16))
m = b"\2" + bytes(9) + varint(G.AGENT_LOW) + varint(G.PERSONAL) + b"".join(f3(1, 2, 3) + bytes([mark]) + uid(u) + bytes(40) for mark, u in zip((1, 2, 3), U))
assert [u for u, _ in G.impacts(m, set(), U)] == U[1:]

a, pa, ta = put_in("Ann", "1.1.1.1", dict(faction=2, loadout=0))
b, pb, tb = put_in("Bert", "2.2.2.2", dict(faction=8, loadout=0))
t = time.time()
while (not room._S or len(room._S.H) < 2) and time.time() - t < 20:  # the map is loading
    time.sleep(0.05)
S = room._S
A, B = S.H
time.sleep(1.5)
x, y, k = len(a.M), len(b.M), a.k
t = time.time()
while time.time() - t < 3:
    pa.pos = (-1500.0 + (time.time() - t) * 2, 2.0, -460.0)
    a.order(((time.time() - t) * 2, 0, 0))
    b.order()
    time.sleep(random.choice((0.002, 0.012, 0.03)))  # an uneven network
time.sleep(0.2)
C = [m for o, m in a.M[x:] if o == 36]
assert len(C) == a.k - k
for n, m in enumerate(C, k + 1):
    p = rd_varint(m, 0)[1]
    i, p = rd_varint(m, p)
    assert (signed(i), signed(rd_varint(m, p)[0])) == (n, 100 + 20 * n), n


def orders(c, since, i):
    """(number, clock, place) of the orders of that body"""
    L = []
    for o, m in c.M[since:]:
        if o == 3 and rd_varint(m, 0)[0] == i and m[rd_varint(m, 0)[1]] == 0x6A:
            n, p = rd_varint(m, rd_varint(m, 0)[1] + 3)
            ms, p = rd_varint(m, p + 1)
            L.append((n >> 1, signed(ms), struct.unpack_from("<3f", m, m.index(b"\xd7\4", p) + 2) if b"\xd7\4" in m else None))
    return L


for r in S.rv.L:
    L = orders(a, x, r.i)
    steps = [(q[0] - p[0], q[1] - p[1]) for p, q in zip(L, L[1:])]
    assert len(L) > 150 and set(steps) == {(1, 16)}, (len(L), set(steps))
    assert max(((p[2][0] - q[2][0]) ** 2 + (p[2][2] - q[2][2]) ** 2) ** 0.5 for p, q in zip(L, L[1:])) < 0.2  # no leaps
L = orders(b, y, A.i)  # a player, by the clock of their game and not by when it arrives
steps = [(q[0] - p[0], q[1] - p[1]) for p, q in zip(L, L[1:])]
assert len(L) > 100 and all(n == 1 and ms % 20 == 0 and ms < 100 for n, ms in steps), set(steps)

# hurt while they aim and move: the order that carries their health is one of the last ones, not an old one
AIMS = lambda n, p: b"\2" + zz(a.since) + b"\1" + whole(n, 100 + 20 * n - a.since)[:-5].replace(f3(1, 2, 3), f3(*p)) + b"\0\1\x7f\0\3"
for n in range(30):
    a.k += 1
    a.send_to(AIMS(a.k, (n, 0, 0)))
    time.sleep(0.01)
time.sleep(0.1)
x = len(a.M)
A.wound(30)
time.sleep(0.1)
(m,) = [m for o, m in a.M[x:] if o == 3 and m[0] == G.AGENT]
assert f3(29, 0, 0) in m and rd_varint(m, 4)[0] >> 1 == a.k and zz(70) + b"\1\x7f\0" in m

# two hits at once: the game only listens to the first health of each order, so the other goes with the next one
healths = lambda x: [(rd_varint(m, 4)[0] >> 1, m[m.rindex(b"\1\x7f\0") - 2 : m.rindex(b"\1\x7f\0")]) for o, m in a.M[x:] if o == 3 and m[0] == G.AGENT]


def soon(f):
    """whether it happens in a while, however busy the computer is"""
    t = time.time()
    while not f() and time.time() - t < 3:
        time.sleep(0.005)
    return f()


def another():
    """an order, and the answer of the server to it"""
    a.k += 1
    n = sum(o == 36 for o, _ in a.M)
    a.send_to(AIMS(a.k, (29, 0, 0)))
    assert soon(lambda: sum(o == 36 for o, _ in a.M) > n)


def settles():
    """before the match they are taken to their place every now and then: right after it there is a while without that"""
    since = a.since
    while a.since == since:
        another()
    another()


settles()
x = len(a.M)
A.wound(10), A.wound(10), A.wound(10)
assert soon(lambda: [(n, h[-1:]) for n, h in healths(x)] == [(a.k, zz(60)[-1:])]), healths(x)
another()
assert A.health == 40 and soon(lambda: [(n, h[-1:]) for n, h in healths(x)][1:] == [(a.k, zz(40)[-1:])]), healths(x)
another()
assert len(healths(x)) == 2

# hit by somebody: their game is told from where, and right after it the health
settles()
x = len(a.M)
B.wound(1), setattr(A, "hit_by", (B.u, "F34855CA591AED8000012FFFE0DAEE06", (7, 0, 9), False)), A.wound(5)
time.sleep(0.1)
L = [(o, m) for o, m in a.M[x:] if o in (3, 22) and m[0] in (G.AGENT, B.i & 127 | 128 * (B.i > 127))]
assert [o for o, _ in L if o == 22] == [22] and f3(7, 1.2, 9) in next(m for o, m in L if o == 22) and L[-1][0] == 3 and A.hit_by is None, L
assert any(o == 513 for o, _ in a.M)  # and which emojis they have

# the melee attack: only somebody near, and once for each swing
STRIKES = lambda u, slow: varint(195) + varint(int(u[16:], 16)) + varint(int(u[:16], 16)) + f3(0, 0, 1) + bytes([1 + slow]) + b"\1\1"
near, B.pos, B.health = B.pos, lambda: (90, 0, 90), 100
a.send_to(STRIKES(B.u, 0))
time.sleep(0.6)
assert B.health == 100
B.pos = lambda: (*A.pos()[:2], A.pos()[2] + 1.5)
a.send_to(STRIKES(B.u, 0), STRIKES(B.u, 0))
time.sleep(0.2)
assert 30 <= B.health < 50, B.health  # some have a little more than the rest
B.pos = near

# they die, answer with an emoji, and come back where they have to be, at once and only once, although they keep aiming
A.wound(200)
time.sleep(0.2)
L = [o for o, _ in a.M[x:]]
assert not A.lives() and L.index(334) < L.index(480)
S.scoreboard.kill(B.u, A.u, "F34855CA591AED8000012FFFE0DAEE06")
i, event = S.scoreboard.last[A.u]
x, y = len(a.M), len(b.M)
a.send_to(varint(476) + varint(5) + varint(6) + event + room.SELF)
time.sleep(0.2)
(m,), (w,) = ([m for o, m in c.M[z:] if o == 476] for c, z in ((a, x), (b, y)))
assert m.endswith(varint(i) + varint(2)) and w.endswith(varint(i) + varint(A.i)) and A.u not in S.scoreboard.last
a.send_to(b"\x9b\1")
t = time.time()
while not A.lives() and time.time() - t < 12:
    a.k += 1
    a.send_to(AIMS(a.k, (9, 0, 9)))
    time.sleep(0.02)
there = struct.unpack_from("<3f", next(m for o, m in a.M[x:] if o == 155), len(varint(G.AGENT)))
for n in range(40):  # they walk from where they have been placed
    a.k += 1
    a.send_to(AIMS(a.k, (there[0], there[1], there[2] + n / 10)))
    time.sleep(0.01)
time.sleep(0.2)
L = [(o, m) for o, m in a.M[x:] if o in (36, 155)]
z = next(k for k, (o, _) in enumerate(L) if o == 155)
moves = [k for k, (o, m) in enumerate(L[z:]) if o == 36 and len(m) > 12]
assert A.lives() and len(moves) == 1 and moves[0] < 8, moves
# the first appearance: the game is told to load the place, and with the match on, that they have arrived. When it says so, nothing else to load
place = struct.unpack_from("<3f", [m for o, m in a.M if o == 36 and len(m) > 12][-1][-16:])
pa.pos = place
t = time.time()
while not any(o == 75 for o, _ in a.M) and time.time() - t < 15:
    if S.pvp.stage == G.IN_GAME and time.time() - t > 0.5:
        pa.pos = (place[0] + 5, *place[1:])
    a.order()
    time.sleep(0.03)
assert [o for o, _ in a.M if o in (452, 75, 300)] == [452, 75], [(o, m.hex()) for o, m in a.M if o in (452, 75, 300)]
for state in (1, 2, 2):
    a.send_to(varint(483) + varint(G.AGENT) + zz(state))
time.sleep(0.3)
assert [m for o, m in a.M if o == 300] == [varint(G.AGENT)] and sum(o == 75 for o, _ in a.M) == 1
print("good")
