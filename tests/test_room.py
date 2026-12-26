"""Two players in the same room, without the game: real sessions (game_server) over pretend connections. Everything each one receives is read by the emulator with its own UID table."""

import os
import queue
import struct
import threading
import time

os.environ.update(
    FR_RIVALS="2",
    FR_ALLIES="2",
    FR_BOTS_DELAY="0",
    FR_PREPARES="1",
    FR_MODE="domination",
    FR_MAP="midway",
    FR_RESPAWN="1",
    FR_BOT_ABILITIES="0",
    FR_RIVAL_AIM="0",
)
from server import equipment as ER
from server import game_server as G
from server import modes, room, weapons
from server.proxy import rd_varint, varint
from tests.pretend_player import SELF, R, f3, misread, put_in

a, pa, ta = put_in("Ann", "1.1.1.1", dict(faction=2, loadout=0))
S = room._S
time.sleep(3)
assert len(S.H) == 1 and [sum(b.team == e for b in S.rv.L) for e in (0, 1)] == [2, 2] and all(b.placed for b in S.rv.L), [b.placed for b in S.rv.L]
b, pb, tb = put_in("Bert", "2.2.2.2", dict(faction=8, loadout=3, character=1))
A, B = S.H
print("teams", A.team, B.team, "bots", [b.team for b in S.rv.L])
assert (A.team, B.team) == (0, 1) and [sum(x.team == e for x in S.rv.L) for e in (0, 1)] == [2, 1]
assert (
    b.M[1][0] in (26, 147) and next(m for o, m in b.M if o == 147)[G.equipment.TEAM_147] == 2 and next(m for o, m in a.M if o == 147)[G.equipment.TEAM_147] == 0
)


def n32(c):
    return [m for o, m in c.M if o == 32]


assert any(b"Bert" in m for m in n32(a)) and any(b"Ann" in m for m in n32(b)) and not any(b"Ann" in m for m in n32(a)) and not any(b"Bert" in m for m in n32(b))
print("they see each other")
# walking
x = len(b.M)
for k in range(30):
    pa.pos = (-1500.0 + k * 0.1, 2.0, -460.0)
    a.order((k * 0.1, 0, 0))
    time.sleep(0.02)
time.sleep(0.2)
L = [m for o, m in b.M[x:] if o == 3 and rd_varint(m, 0)[0] == A.i]
P = [struct.unpack_from("<3f", m, m.index(b"\x10\x20\x05") + 5) for m in L]
print("Bert sees Ann walk", len(L), P[0], P[-1])
assert len(L) > 8 and P[-1][0] > P[0][0]
# jumping, crouching and changing weapon reach the other one; repeats do not
x = len(b.M)
PIS = "694566366196C7620002DF68CCF14EE3"
for g in ((5, 0x0E), (5, 0x0E), (6, 0x10), (7, 0x12), (8, 0x14)):
    a.order((3, 0, 0), b"\1\1" + varint(g[0]) + bytes([g[1]]))
    time.sleep(0.02)
time.sleep(0.2)
g = [m[m.index(b"\x7f\1\1") + 3 + (m[m.index(b"\x7f\1\1") + 3] > 127) + 1] for o, m in b.M[x:] if o == 3 and rd_varint(m, 0)[0] == A.i and b"\x7f\1\1" in m]
assert g == [0x0E, 0x10, 0x12, 0x14], g
x = len(b.M)
a.order((3, 0, 0), b"\1\7\x0c\2\0" + SELF + varint(7) + varint(9) + ER.uid_wire(PIS) + bytes(30))
time.sleep(0.2)
assert A.double.weapon == PIS and any(o == 153 for o, _ in b.M[x:])
print("jump and weapon change fine")
# Ann shoots Bert dead
M4 = weapons.M4
thread = ER.uid_wire


def shot(k, u):
    return (
        b"\1\x0c"
        + varint(64 + k)
        + SELF
        + varint(7)
        + varint(9)
        + thread(M4)
        + b"\0\1\x0a"
        + bytes([k])
        + b"\x36\1\x81\x32"
        + f3(1, 2, 3)
        + b"\x9a\3"
        + f3(4, 5, 6)
        + b"\2\0"
        + b"\3"
        + thread(u)
        + bytes(60)
    )


while S.pvp.stage != 11:
    time.sleep(0.1)
y = len(b.M)
x = len(a.M)
pb.pos = (-1490.0, 2.0, -460.0)
k = 0
while B.lives() and k < 12:
    k += 1
    a.order((3, 0, 0), shot(k, B.u))
    time.sleep(0.05)
print("shots until down", k, "health", B.health)
assert not B.lives() and 2 <= k <= 8 and S.scoreboard.J[A.u]["kills"] == 1 and S.scoreboard.J[B.u]["deaths"] == 1
time.sleep(0.2)
assert any(o == 34 for o, _ in a.M[x:]) and any(o == 34 for o, _ in b.M[y:]) and any(o == 6 for o, _ in a.M[x:]) and not any(o == 6 for o, _ in b.M[y:])
print("kill, notice and feed fine")
# Bert comes back
b.send_to(b"\x9b\1")
time.sleep(1.2)
b.send_to(b"\x9b\1")
for _ in range(45):
    b.order()
    time.sleep(0.01)
time.sleep(0.3)
assert B.lives() and B.health == 100 and B.double.placed
print("Bert respawns")
# no friendly fire
S.rv.yours(S.rv.L[0].u, 50, who=A)
assert S.rv.L[0].team != 0 or S.rv.L[0].health == 100
# grenade from Bert next to Ann
N = S.rv.nav
z = S.zones.Z[0]["pos"]
pa.pos = tuple(N.ground(z, 3)[1])
q = next(q for q in iter(lambda: N.random_point(pa.pos, 5), 0) if q and 3 < __import__("math").dist(q, pa.pos) < 4.5 and N.straight(q, pa.pos))
with S.k:
    v = A.health
    B.ef.blow_up(list(q), "frag")
assert A.health < v, A.health
print("grenade from Bert to Ann", v, A.health)
with S.k:
    B.ef.begins("turret", tuple(q), 0)
v = A.health
time.sleep(1.5)
print("turret from Bert to Ann", v, A.health)
assert A.health == v and A.faction == 2, "devices do not see the Wolves"
A.faction = 8
until, least = time.time() + 6, v
while least == v and time.time() < until:  # it takes its time to aim, and meanwhile they may heal
    time.sleep(0.01)
    least = min(least, A.health)
A.faction = 2
print("and without the passive of the Wolves", v, least)
assert least < v
# the emulator reads everything
for q, c in (("Ann", a), ("Bert", b)):
    bad, n, size = misread(c)
    print(q, "messages", len(c.M), "distinct", n, "uid_table", size, "bad", len(bad), bad[:4])
    assert not bad and 0 <= S.n - size < 40
    drawn = [m for o, m in c.M if o == 43 and m[:2] == b"\3\x08"]
    assert len(drawn) >= len(S.zones.Z) and len(drawn) == len(set(drawn)), "the edge of each zone once, also for who arrives late"
    # consecutive orders from zero for each body
    N = {}
    for o, m in c.M:
        if o == 32:
            N.clear() if 0 else None
        if o == 3 and m[(p := rd_varint(m, 0)[1]) : p + 3] == b"\x6a\1\xff" and rd_varint(m, 0)[0] != 2:
            i = rd_varint(m, 0)[0]
            k = rd_varint(m, p + 3)[0] >> 1
            assert k == N.get(i, -1) + 1 or k == 0, (q, i, k, N.get(i))
            N[i] = k
            assert (m[-1] == 0x80) == (k == 0)
pb.alive = False
b.q.put(b"")
time.sleep(0.5)
assert len(S.H) == 1 and [sum(x.team == e for x in S.rv.L) for e in (0, 1)] == [2, 2]
print("Bert leaves: a bot takes the place")
a.q.put(b"")
time.sleep(0.5)
assert not S.living and S.failures == 0, [t for t in R if "FAILURE" in t][:1]
# a map of another world: everybody is sent to join again, and the next room is already in it
c, pc, tc = put_in("Ann", "1.1.1.1", dict(faction=2, loadout=0))
S = room._S
told = []
pc.send_to = lambda **d: "refused" in d and told.append(d["refused"])
assert S.living and S.arena == "midway"
with S.k:
    S.change("occupy", "jorvik")
assert S.living and S.arena == "jorvik" and not told, "the same world"
with S.k:
    S.change("domination", "dumbo")
time.sleep(0.5)
assert not S.living and told == ["world"] and not tc.is_alive(), told
c, pc, tc = put_in("Ann", "1.1.1.1", dict(faction=2, loadout=0))
assert room._S is not S and room._S.arena == "dumbo" and room._S.mode == "domination"
world = ER.uid_wire(modes.MAPS["dumbo"]["world"])
assert world in next(m for o, m in c.M if o == 26)
c.q.put(b"")
time.sleep(0.5)
print("another world fine")
print("room fine")
