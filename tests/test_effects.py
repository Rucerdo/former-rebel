"""What the abilities do (server/effects.py) against simulated bots, with its own clock; the game reads the messages."""

import math
import types

from gamefiles.emulator import Emulator
from server import bots as BT
from server import effects as E
from server import skills
from server.proxy import rd_varint
from server.scoreboard import uid_bytes, varint

e = Emulator()
e.uids = [bytes(16)] + [bytes([i % 255 + 1]) * 16 for i in range(1, 3000)]
T = [1000.0]
BT.time = types.SimpleNamespace(time=lambda: T[0])
E.time = BT.time
S = []
n = [10]
me = types.SimpleNamespace(v=40)
topped = []  # health on top of the usual one
P = types.SimpleNamespace(stage=11, falls=lambda team: 0)


class Player(types.SimpleNamespace):
    health = property(lambda self: me.v)


def mount(*pos, ally=None):
    """bots at those positions, without a mesh"""
    S.clear()
    Z = types.SimpleNamespace(RULES="", falls=lambda *a: None, Z=[], arena=None)
    g = BT.Bots(
        lambda o, b, q=None: S.append((o, b)),
        lambda: n[0],
        Z,
        lambda: (0, 0, 0),
        lambda: True,
        lambda d: False,
        P,
        None,
        len(pos),
        1 if ally else 0,
        thread=False,
    )
    for b, p in zip(g.L, (*pos, ally)):
        b.create(p, 0)
        b.who = 8  # none with a passive that changes what hits them
    J = Player(
        pos=lambda: (0, 0, 0),
        yaw=lambda: 0.0,
        lives=lambda: True,
        healing=lambda k: setattr(me, "v", min(100, me.v + k)),
        tops=lambda n, most=0: topped.append(n),
        spends=lambda n: setattr(me, "v", max(1, me.v - n)),
    )
    topped.clear()
    k = [500]
    q = []

    def spawn(f, p, gi, by=None):
        k[0] += 1
        return k[0]

    ef = E.Effects(lambda o, b, x: S.append((o, b)), spawn, q.append, J, g, lambda: T[0])
    return g, ef, q


def run_for(ef, s, dt=0.05):
    for _ in range(int(s / dt)):
        T[0] += dt
        ef.turn()


D = E.EQUIP
count = [0]


def throw(ef, what, *at, direction=(0, 0, 1), fuse=-1):
    """readies the ability and lets go of it: it lands there"""
    assert ef.use(D[what]) == what
    count[0] += 1
    t = dict(
        id=count[0],
        path=b"\0\0",
        fuse=fuse,
        direction=direction,
        origin=(0, 1.5, 0),
        at=at or (0, 0, 0),
        way=(0, 0, 1),
        normal=(0, 1, 0),
        turn=(0, 0, 0),
        count=1,
        flight=0.2,
    )
    return ef.thrown(t)


back = []
g, ef, q = mount((0, 0, 10))
ef.recharge = lambda script, seconds: back.append((E.DEF[script], seconds, round(T[0])))
assert ef.use(D["drone"]) == "drone"
run_for(ef, 3)
assert not ef.C and not q  # it does nothing until it is thrown
t0 = round(T[0])
assert throw(ef, "drone") == "drone" and ef.ready is None
assert ef.thrown(dict(id=count[0], path=b"\0\0", fuse=-1)) is None  # the game says it several times
run_for(ef, 1)
assert ef.C and ef.C[0].i == 501 and ef.C[0].pos[2] > 1
run_for(ef, 20)
assert g.L[0].health == 0
run_for(ef, 13)
assert q == [501] and not ef.C  # it lasts 30 s, and then it recharges
assert back == [("drone", 35, t0 + 30)], (back, t0)
g, ef, q = mount((6, 0, 6), (40, 0, 0))
throw(ef, "landmine", 0, 0, 1)
run_for(ef, 7)
assert g.L[0].health == 0 and g.L[1].health == 100 and q == [501], (g.L[0].health, q)
script_of = {v: k for k, v in skills.FIELDS.items()}


def field(ef, what):
    """the game starts the script of the ability by itself"""
    count[0] += 1
    u = uid_bytes(script_of[what])
    return ef.field([u, u, b"%d" % count[0], u, b""])


g, ef, q = mount((5, 0, 9), (30, 0, 9))
assert ef.use(D["swarm"]) == "swarm"
run_for(ef, 2)
assert not ef.C  # readying it is not using it
assert field(ef, "swarm") == "swarm"
run_for(ef, 6)
assert g.L[0].health == 0 and g.L[1].health == 100
run_for(ef, 18)
assert not ef.C
g, ef, q = mount((1, 0, 12), (20, 0, 12))
throw(ef, "incendiary")
run_for(ef, 10)
assert g.L[0].health < 60 and g.L[1].health == 100 and len(q) == 1
g, ef, q = mount((0, 0, 8))
throw(ef, "barrier", 0, 0, 2.2)
run_for(ef, 1)
b = g.L[0]
assert g.cover(b.pos, (0, 0, 0)) and not g.cover((9, 0, 8), (9, 0, 0))
b.look(T[0])
assert not b.seen
run_for(ef, 10)
assert not g.cover(b.pos, (0, 0, 0))
b.heading = math.pi
b.look(T[0])
assert b.seen
g, ef, q = mount((0, 0, 12), (0, 0, 30))
throw(ef, "cherry", 0, 0, 8)
run_for(ef, 1)
assert g.L[0].stunned > T[0] and g.L[0].slowed > T[0] + 2 and not g.L[1].stunned
g, ef, q = mount((0, 0, 12))
b = g.L[0]
b.heading = math.pi
throw(ef, "camouflage")
run_for(ef, 1)
b.look(T[0])
assert not b.seen
run_for(ef, 10)
b.look(T[0])
assert b.seen
g, ef, q = mount((0, 0, 30), ally=(2, 0, 0))
g.L[1].health = 20
me.v = 40
throw(ef, "biovida")
run_for(ef, 8)
assert me.v == 100 and g.L[1].health == 100 and not ef.C and not ef.boosts, (me.v, g.L[1].health)
me.v = 10
throw(ef, "biovida")
run_for(ef, 1.3)
assert 25 < me.v < 45 and "biovida" in ef.notices, me.v
ef.brake(5)
v = me.v
run_for(ef, 1)
assert me.v == v and not ef.boosts and "biovida" not in ef.notices  # a wound cuts it
me.v = 40
g, ef, q = mount((0, 0, 12))
field(ef, "lockup")
run_for(ef, 1.3)
b = g.L[0]
assert not b.stunned and b.human_time > T[0] + 18  # it moves and shoots, but without abilities
b.stunned, b.last = T[0] + 1, 0
b.turn()
assert not b.walks and not b.seen
g, ef, q = mount((0, 0, 9))  # the device of a rival in the middle of an EMP
ef.bot_uses(g.L[0], "turret")
ef.jam((0, 0, 9), 10, 7.5)
assert ef.C[0].jammed > T[0]
ef.jam((0, 0, 9), 10, 7.5, damage=600)
run_for(ef, 1)
assert not ef.C
g, ef, q = mount((0, 0, 8))
ef.recharge = lambda script, seconds: back.append((E.DEF[script], seconds))
back.clear()
throw(ef, "turret")
run_for(ef, 32)
assert g.L[0].health == 0
run_for(ef, 65)
assert not q and not back  # it lasts until it is broken
ef.C[0].ended = 0
run_for(ef, 3)
assert len(q) == 1 and back == [("turret", 40)]
throw(ef, "turret")
run_for(ef, 3)
throw(ef, "turret", 5, 0, 5)
run_for(ef, 3)
assert sum(c.what == "turret" for c in ef.C) == 1 and len(back) == 1  # one at a time, without recharging for the old one
g, ef, q = mount((0, 0, 3))
for _ in range(5):  # three at most
    throw(ef, "wire", 0, 0, 3)
    run_for(ef, 3)
assert sum(c.what == "wire" for c in ef.C) == E.WIRES and g.L[0].health < 100 and g.L[0].slowed
ef.use(D["aegis"])
run_for(ef, 2)
assert ef.brake(1490) == 0 and any(c.what == "aegis" for c in ef.C)
ef.brake(12)
run_for(ef, 0.1)
assert not any(c.what == "aegis" for c in ef.C)  # the bubble breaks
ef.outside()
assert ef.brake(12) == 12 and not ef.C
assert ef.use("1D1DB086611309B6000323CACACCBA1B") is None
v = 0
for o, b in S:
    if o in (315, 17):
        r = e.parse(o, b)
        assert r[1] and r[3] == 0, (o, b.hex())
        v += 1
g, ef, q = mount((0, 0, 10))
throw(ef, "drone")
run_for(ef, 2)
for o, b in S:
    if o in (315, 17):
        r = e.parse(o, b)
        assert r[1] and r[3] == 0, (o, b.hex())
        v += 1
print("good", v, "messages")
# grenades: they fly, explode with their original script and also hurt whoever throws them
from server import scripts

G = []
n0 = [700]
g, ef, q = mount((0, 0, 11), (9, 0, 30))
ef.paint = lambda a, p, d=None, o=None, r=None: G.append((a, p))
H = []
ef.me.wound = H.append
frag, adh, _, blind_until, landmine, _ = E.GRENADE
ef.launch(frag, (0, 1.5, 0), (0, 0.25, 0.97))
run_for(ef, 3.4)
assert not G
run_for(ef, 0.3)
z = G[0][1][2]
print("frag lands at %.1f m" % z)
assert G[0][0] == scripts.EXPLOSION and 8 < z < 30 and not ef.C and not H
g, ef, q = mount((0, 0, z))
ef.launch(frag, (0, 1.5, 0), (0, 0.25, 0.97))
run_for(ef, 4)
assert g.L[0].health == 0
ef.me.wound = H.append
ef.launch(frag, (0, 1.5, 0), (0, -1, 0))
run_for(ef, 4)
assert H == [140], H
assert [ef.shrapnel("frag", x) for x in (0, 0.75, 6)] == [140, 140, 35] and ef.shrapnel("landmine_p", 4) == 140
g, ef, q = mount((0, 0, 40))
ef.launch(landmine, (0, 1.5, 0), (0, 0.0, 1))
run_for(ef, 4)
p = ef.C and ef.C[0].pos
print("mine at", p)
g.L[0].pos = [p[0], 0, p[2] + 2]
run_for(ef, 0.6)
assert g.L[0].health == 100 and ef.C[0].hop  # it jumps before it explodes
run_for(ef, 0.4)
assert g.L[0].health == 0 and not ef.C
g, ef, q = mount((0, 0, 14), (1, 0, 14))
g.L[0].heading = math.pi
ef.launch(blind_until, (0, 1.5, 0), (0, 0.1, 1))
run_for(ef, 2)
assert g.L[0].health == 100 and g.L[0].stunned > T[0] and g.L[1].stunned < T[0]  # only whoever looks at it
X = []
f = scripts.ScriptRunner(lambda o, b, t: (X.append((o, b)), o == 26 and n0.__setitem__(0, n0[0] + b[1])), lambda: n0[0], 2)
f(scripts.EXPLOSION, (1, 2, 3))
f(scripts.EXPLOSION, (1, 2, 3))
f("nothing", (0, 0, 0))
assert [o for o, _ in X] == [26, 40, 26, 40] and X[0][1][1] == 2 and X[2][1][1] == 1
assert X[1][1][:6] == b"\2" + E.varint(700) + b"\0" + E.varint(701)
print("scripts fine", len(f.G))
# the devices, as the game sees them


def seen(*pos, **k):
    """the same with the real messages. Q = what is sent"""
    g, ef, q = mount(*pos, **k)
    Q, n = [], [700]

    def sends(o, b, t=None):
        Q.append((o, b))
        if o == 26:
            n[0] += b[1]

    ef.send, ef.paint = sends, scripts.ScriptRunner(sends, lambda: n[0], 2)
    ef.run, ef.uid_of = ef.paint.run, lambda i: f"{i:032X}"
    spawn = ef.spawn
    ef.spawn = lambda f, p, yaw, by=None, run=0: spawn(f, p, yaw)
    return g, ef, q, Q


def paths(Q, i):
    """where each path of that device begins and ends"""
    R = []
    for o, b in Q:
        if o == 28 and b.startswith(varint(i)):
            r = skills.Reader(b, len(varint(i)) + 1)
            r.signed(), r.floats(), r.signed(), r.floats(1), r.signed(), r.signed(), r.signed(), r.number(), r.signed()
            L = []
            for _ in range(r.number()):
                kind = r.signed()
                r.signed()
                L.append(r.floats())
                r.floats(6), r.signed(), r.floats(2)
                if kind:
                    r.floats(1), r.signed(), r.floats(3), r.signed(), r.signed(), [r.byte() for _ in range(r.number())], r.number()
                r.number()
            assert r.p == len(b)
            R.append((L[0], L[-1]))
    return R


g, ef, q, Q = seen((0, 0, 14))
throw(ef, "turret", 0, 0, 2)
run_for(ef, 2.2 + 0.1, 0.016)
i = ef.C[0].i
ops = [o for o, _ in Q]
assert ops.index(27 if 27 in ops else 40) < ops.index(39) and [ops.count(o) for o in (538, 541, 25)] == [1, 1, 1], ops
run_for(ef, 1, 0.016)
at = [b for o, b in Q if o == 17 and b[: len(varint(i)) + 2] == varint(i) + b"\2\2"]
trigger = [b[-1] for o, b in Q if o == 17 and b[: len(varint(i)) + 2] == varint(i) + b"\2\1" and len(b) == len(varint(i)) + 4]
assert len(at) > 15 and trigger[0] == 2 and [b[-1] for o, b in Q if o == 49][0] == 11, (len(at), trigger)
# broken: it stops at once, the game draws it, and what is left goes away
g2, ef2, q2, Q2 = seen((0, 0, 14))
throw(ef2, "turret", 0, 0, 2)
run_for(ef2, 3.5, 0.016)
i2, x = ef2.C[0].i, len(Q2)
ef2.wears(ef2.C[0], 9999)
run_for(ef2, 0.1, 0.016)
L, it = Q2[x:], varint(i2)
assert not ef2.C and [b[-1] for o, b in L if o == 49] == [2], L  # it lowers its weapon
assert (17, E.devices.fires(i2, False)) in L  # and lets go of the trigger
assert any(o == 40 and b.startswith(it) for o, b in L) and i2 not in q2, L
x = len(Q2)
run_for(ef2, 0.6, 0.016)
assert i2 in q2 and not [o for o, _ in Q2[x:] if o in (17, 49)]
ef.C[0].jammed = T[0] + 9
run_for(ef, 0.1, 0.016)
assert [b[-1] for o, b in Q if o == 49][-1] == 2  # without power it lowers its weapon
g, ef, q, Q = seen((0, 0, 9), (60, 0, 0))
throw(ef, "incendiary")
run_for(ef, 3, 0.016)
W = paths(Q, 501)
assert len(W) > 30 and all(math.dist(a[1], b[0]) < 1e-3 for a, b in zip(W, W[1:])) and 19 < W[-1][1][2] < 20.1, W[-3:]
assert max(math.dist(*x) for x in W) < 1.2 and 4 <= sum(c.what == "fire" for c in ef.C) <= 6 and g.L[0].health < 100
assert 502 in q  # and its second body
g, ef, q, Q = seen((60, 0, 0))
throw(ef, "drone")
run_for(ef, 12, 0.016)
c = next(c for c in ef.C if c.what == "drone")
assert c.air and len(c.air.corners) == 3 and 0 < math.dist(c.pos, c.air.middle) < 5.3 and 24 < c.air.middle[2] < 25.1, c.pos
g, ef, q, Q = seen((0, 0, 12))
throw(ef, "landmine")
run_for(ef, 2.3, 0.016)
assert not paths(Q, 501)
run_for(ef, 4, 0.016)
assert g.L[0].health < 100 and max(b[1] for _, b in paths(Q, 501)) > 1.2 and not ef.C and 25 in [o for o, _ in Q]
g, ef, q, Q = seen((0, 0, 60))
walker = [0.0]
ef.me.pos = lambda: (0, 0, walker[0])
throw(ef, "spider", 0, 0, 1)
for _ in range(500):
    walker[0] += 5 * 0.016
    run_for(ef, 0.0161, 0.016)
c = next(c for c in ef.C if c.what == "spider")
assert 1 < math.dist(c.pos, ef.me.pos()) < 7 and len(paths(Q, 501)) < 20, (c.pos, walker, len(paths(Q, 501)))
walker = [walker[0]]
run_for(ef, 3, 0.016)
W = paths(Q, 501)
assert W[-1][0] == W[-1][1] and math.dist(c.pos, ef.me.pos()) < 3.1, (W[-1], c.pos, walker)  # it stops beside its owner
run_for(ef, 30)
g, ef, q, Q = seen((0, 0, 9))
throw(ef, "defence", 0, 0, 2)
run_for(ef, 1)
ef.C.append(E.Thing("frag", None, (0, 1, 3), 0, 3, T[0], v=[0, 0, 0], stop=True, far=0, by=g.L[0]))
run_for(ef, 0.1)
assert 389 in [o for o, _ in Q] and not any(c.what == "frag" for c in ef.C)
for o, b in {(o, b) for o, b in Q if o in (17, 25, 28, 48, 49, 389, 538, 541)}:
    assert e.parse(o, b)[1:] == (True, 1, 0), (o, b.hex())
g, ef, q, Q = seen((0, 0, 30))
ef.bot_uses(g.L[0], "wire")
run_for(ef, 0.5)
ef.C[0].k.due = 0
run_for(ef, 0.1)
(u, x), *more = ef.targets({}).items()  # the wire of a rival
assert not more and x["health"] == 1 and ef.targets({}, 1) == {}
assert ef.touches(u, 30, {}, (5, (1.0, 2.0, 3.0))) == 1 and ef.C  # bullets go through it
assert ef.touches(u, 30, {}, (5, (1.0, 2.0, 3.0)), True) == 2
(b,) = {b for o, b in Q if o == 149}  # and everybody is told that it has been hit
assert e.parse(149, b)[1:] == (True, 1, 0) and b.endswith(E.struct.pack("<3f", 1, 2, 3) + b"\1\0\0" + E.struct.pack("<f", 30))
run_for(ef, 0.1)
assert not ef.C and 401 in [o for o, _ in Q][-3:], [o for o, _ in Q][-4:]
print("devices fine")
from server import game_server as NG

assert e.parse(17, NG.ammo_of(300, 1))[1]
g, ef, q = mount((0, 0, 12))
g.H[0].wound = lambda n: H.append(n)
H.clear()
b = g.L[0]
b.bomb = 0
b.heading = math.pi
assert g.grenade == ef.roll
ef.roll(b, (0, 0, 0))
run_for(ef, 4.5)
print("the bot's takes from you", H)
assert H and H[0] > 50 and b.health == 100 and b.con is None and len(q) == 1
g, ef, q = mount((0, 0, 12), ally=(3, 0, 0))
ef.roll(g.L[1], (0, 0, 12))
run_for(ef, 4.5)
print("the teammate's leaves the rival at", g.L[0].health)
assert g.L[0].health < 60
m385 = bytes.fromhex(
    "00000000d49c85cae4a891a200a5839e899acc00d4dda7d9d6a0a1bc93009290"
    + "00" * 50
    + "fedab2c464dce34023da3a44"
    + "00" * 104
    + "b083879caf81b401ce8e918196cd94bcd601"
)
r = NG.impact(m385)
print(r)
assert r[0] == E.M79
g, ef, q = mount((0, 0, 10))
ef.shoot([0, 1.5, 0])
ef.impact(E.M79, [0, 0, 9])
assert g.L[0].health == 0 and not ef.C
g, ef, q = mount((0, 0, 30))
ef.shoot([0, 1.5, 0])
run_for(ef, 2)
print("m79 leaves the rival at", g.L[0].health)

# the smoke: it comes out where it lands, nobody sees through it for ten seconds and whoever is inside notices it
g, ef, q = mount((0, 0, 30))
assert ef.launch(E.MODEL["smoke"], [0, 1.5, 0], [0, 0.2, 0.9]) == "smoke"
run_for(ef, 3)
(cloud,) = ef.C
x, y, far = cloud.pos
assert cloud.what == "cloud" and 5 < far < 20 and abs(x) < 0.1
assert g.cover((0, 0, 0), (0, 0, 30)) and g.cover((0, 0, far), (0, 0, 30))
assert not g.cover((0, 0, 0), (0, 0, 2)) and not g.cover((6, 0, 0), (6, 0, 30)) and not g.cover((0, 5, 0), (0, 5, 30))
assert E.in_smoke(cloud.pos, (x, y - 1, far), 1.8) and not E.in_smoke(cloud.pos, (x, y - 2, far), 1.8)
run_for(ef, 10)
assert not ef.C and not g.cover((0, 0, 0), (0, 0, 30)) and g.L[0].health == 100
assert not ef.C
g, ef, q = mount((0, 0, 18), (0, 0, 80))
G.clear()
ef.paint = lambda a, p, d=None, o=None, r=None: G.append((a, d))
throw(ef, "intel")
run_for(ef, 16)
print(len(G), "marks")
assert len(G) == 4 and G[0][0] == scripts.MARK and not ef.C
# original objects: well-formed op43, op37, and the dead player's weapon on the ground

X = []
tab = [200]
gu = scripts.ScriptRunner(lambda o, b, t=None: (X.append((o, b)), o == 26 and tab.__setitem__(0, tab[0] + b[1])), lambda: tab[0], 2)
h = gu.object_uid("player_weapon_gadget_smoke_impact", (1, 2, 3), 0)
gu.objects[0].due = 0
gu.turn()
gu.ended(h)
assert [o for o, _ in X] == [26, 40, 26, 43, 37, 401]
# the game says what it has called the object: it gets it back with that name, once
h = gu.object_uid("player_weapon_gadget_frag_impact", (1, 2, 3), 3)
source, its = h[2].source, uid_bytes(scripts.new_name())
head = skills.SELF + source + skills.zz(7699)
ask = b"\xef\2\2" + head + b"\0" + head + b"\0\0" + bytes(24) + its + varint(0x935338A2)
assert skills.read_object(ask) == (source, 7699, its)
for bad in (ask[:-1], ask + b"\0"):
    try:
        skills.read_object(bad)
    except (ValueError, IndexError):
        continue
    raise SystemExit("it reads what it should not")
k = len(X)
assert gu.asked(None, *skills.read_object(ask)) and gu.asked(None, *skills.read_object(ask)) and not gu.asked(None, source, 1, its)
assert [o for o, _ in X[k:]] == [26, 43] and X[-2][1].endswith(its)
h[2].due = 0
gu.turn()
assert [b for o, b in X[k + 2 :] if o == 43] == [None]  # and nobody gets it twice
gu.hurt(h[2], 3.0)
gu.ended(h)
for o, b in X:
    if o in (43, 37, 401) and b:
        r = e.parse(o, b)
        assert r[1] and r[2] == 1 and r[3] == 0, (o, r)
g, ef, q = mount((0, 0, 10))
C = []
ef.object_uid = lambda n, p, m, o=None, gi=0, owner=None, **k: C.append((n, o)) or (2, len(C))
F = []
ef.ended = F.append
g.L[0].blow(200, (0, 0, 0), BT.SELF)
assert C == [(scripts.WEAPON, g.L[0].weapon)] and len(ef.ground) == 1
run_for(ef, 26)
assert F == [(2, 1)] and not ef.ground
g, ef, q = mount((0, 0, 14))
C.clear()
G.clear()
ef.object_uid = lambda n, p, m, o=None, gi=0, owner=None, **k: C.append((n, round(m, 1))) or (2, 1)
ef.paint = lambda *a, **k: G.append(a)
ef.launch(frag, (0, 1.5, 0), (0, 0.1, 1))
run_for(ef, 3)
print(C)
assert C[0][0].endswith("frag_impact") and not G
print("objects fine")
# picking up: the weapon goes away from the ground
assert (
    BT.op153_own(2, 201, 200).hex() == "0002c901c801000000000100010000220000000000000000ff"
    and BT.op437(2, 201, 100, 200).hex() == "02c9010000010e01c8019003000000"
)
g, ef, q = mount((0, 0, 30))
C = []
ef.object_uid = lambda n, p, m, o=None, gi=0, owner=None, **k: (2, 7)
F = []
ef.ended = F.append
ef.drop(E.__dict__.get("x", "DD5C99645E55979300030891AEDA3051"), (1, 0, 0))
run_for(ef, 0.3)
assert not ef.near
run_for(ef, 0.5)
assert ef.near
assert ef.pick_up() == ("DD5C99645E55979300030891AEDA3051", []) and F == [(2, 7)] and not ef.ground and ef.pick_up() is None
from server import weapons

print([weapons.title(u) for u in weapons.BOTS], weapons.title("DD5C99645E55979300030891AEDA3051"))
print("pickup fine")
g, ef, q = mount((0, 0, 14))
throw(ef, "defence", 0, 0, 1.2)
run_for(ef, 1)
H = []
g.H[0].wound = lambda n: H.append(n)
ef.roll(g.L[0], (0, 0, 1))
run_for(ef, 3)
assert not H and not [c for c in ef.C if c.what == "frag"]
print("defence fine")
g, ef, q = mount((0, 0, 30))
N = [0]
A = []


def ob(*a, **k):
    N[0] += 1
    A.append((N[0], a[0][-14:], k.get("steady")))
    return (2, N[0])


ef.object_uid = ob
F = []
ef.ended = F.append
feet = [0, 0, 0]
ef.me.pos = lambda: tuple(feet)
ef.latest = (2, 99)
ef.use(D["aegis"])
run_for(ef, 3)
feet[0] = 5
run_for(ef, 13)
print(len(A), "bubbles", F)
assert F == [(2, 99), (2, 1)] and len(A) == 1 and not ef.dome
g, ef, q = mount((0, 0, 3))
throw(ef, "wire", 0, 0, 3)
run_for(ef, 2)
assert g.L[0].health < 100
print("wire fine")
h = gu.object_uid("skill_ultimate_tankshield_deploy", (1, 2, 3), 0, stuck=True)
assert e.parse(43, gu.objects[-1].body(None, 9))[1:] == (True, 1, 0)
gu.objects[-1].due = 0
gu.turn()
gu.ended(h)
assert not gu.objects and X[-1][0] == 401
print("sphere fine")
X.clear()
gu("skill_player_skill015_deploy", (1, 2, 3), None, None, "skill_player_skill015_equip")
assert X[0][1][1] == 3
b = X[1][1]
i = tab[0] - 3
assert b.startswith(b"\2" + E.varint(i) + E.varint(i + 1) + E.varint(i + 2) + E.varint(i + 1) + b"\1"), b[:12].hex()
print("root fine")
g, ef, q = mount((0, 0, 12))
field(ef, "plating")
run_for(ef, 1)
g.H[0].attacker = (0, 0, 9)
assert ef.brake(20) == 0
g.H[0].attacker = (0, 0, -9)
assert ef.brake(20) == 20
run_for(ef, 10)
g.H[0].attacker = (0, 0, 9)
assert ef.brake(20) == 20
field(ef, "plating")
run_for(ef, 1)
ef.brake(800)
run_for(ef, 0.1)
assert ef.brake(20) == 20  # the shield breaks
print("shield fine")


# abilities of the bots: against you and against teammates; their devices break
def attacking(what, rival=(0, 0, 10), ally=None, s=8):
    g, ef, q = mount(rival, ally=ally)
    H = []
    g.H[0].wound = lambda n: H.append(n)
    b = g.L[0]
    b.heading = math.pi
    g.able(b, what, (0, 0, 0))
    run_for(ef, s)
    return g, ef, H


for what in ("molotov", "incendiary", "landmine", "drone", "turret"):
    g, ef, H = attacking(what, (0, 0, 7) if what != "incendiary" else (0, 0, 8))
    print(what, "takes from you", sum(H))
    assert H and g.L[0].health == 100, what
g, ef, H = attacking("remedy", s=0.1)
g.L[0].health = 30
run_for(ef, 5)
assert g.L[0].health > 60 or math.dist(ef.C[0].pos, g.L[0].pos) < 5
g, ef, H = attacking("landmine", (0, 0, 13), s=0.2)
U = {ef.C[0].i: "X" * 32}
assert ef.targets(U) == {"X" * 32: dict(i=ef.C[0].i, health=5)}
assert not ef.touches("Y" * 32, 50, U)
assert [ef.touches("X" * 32, 25, U) for _ in range(3)] == [2, 1, 1]
run_for(ef, 1)
assert not H and not ef.C
g, ef, q = mount((0, 0, 12))
g.pvp = None
b = g.L[0]
b.who = 0
b.ability_id = "molotov"
b.human_time = 0
b.heading = math.pi
b.last = 0
b.think = 0
for _ in range(60):
    T[0] += 0.05
    b.turn()
assert any(c.what == "fire" and c.of == "molotov" for c in ef.C) and b.human_time > T[0]
print("bot abilities fine")

# the ones that hit whoever is in front
g, ef, q = mount((0, 0, 8), (8, 0, 0), (0, 0, 14))
ef.use(D["purifier"])
ef.fire(True)
run_for(ef, 1)
assert [b.health for b in g.L] == [0, 100, 100]
g.L[2].pos = [0, 0, 11]
run_for(ef, 0.15)
ef.fire(False)
v = g.L[2].health
run_for(ef, 1.2)
assert 0 < g.L[2].health < v  # out of the flames it still burns
g, ef, q = mount((0, 0, 3), (0, 0, 9), (3, 0, 0))
ef.use(D["aegis"])
ef.shotgun()
assert [b.health for b in g.L] == [0, 100, 100]
g, ef, q = mount((0, 0, 9), (0, 0, -9))
hands = []
ef.sidearm = hands.append
field(ef, "flash")
run_for(ef, 1)
ef.flashes(b"", skills.FLASH_ASKED)
assert g.L[0].stunned > T[0] and not g.L[1].stunned and hands == [True]
ef.draws("0" * 32)
run_for(ef, 2)
ef.draws(skills.SIDEARM)
run_for(ef, 0.1)
assert ef.C
ef.draws("0" * 32)
run_for(ef, 0.1)
assert not ef.C and hands == [True, False]

# whom they aim at: a device of a rival changes hands; a rival gets a visit
g, ef, q = mount((0, 0, 20))
ef.bot_uses(g.L[0], "turret")
run_for(ef, 0.1)
i, w = ef.C[0].i, "AB" * 16
asks = lambda node, u: dict(node=node, who=[uid_bytes("CD" * 16), uid_bytes(u)])
assert ef.aims(asks(skills.HIJACK, w), {i: w}) == [1]
assert ef.C[0].by is None and ef.C[0].i != i and q == [i]
assert ef.aims(asks(skills.HIJACK, w), {ef.C[0].i: w}) == []  # it is already yours
run_for(ef, 30)
assert g.L[0].health == 0
g, ef, q = mount((0, 0, 40))
went = []
ef.jump = lambda p, yaw: went.append((p, yaw))
ef.use(D["apple"])
assert ef.aims(asks(skills.APPLE, g.L[0].u), {}) == [1] and went == [((0, 0, 39), 0)] and g.L[0].health == 100
run_for(ef, 1.2)
assert g.L[0].health == 0

# a device that is shot says what it has left, and then it goes away
g, ef, q = mount((0, 0, 20))
ef.bot_uses(g.L[0], "drone")
run_for(ef, 0.1)
c, x = ef.C[0], len(S)
told = lambda: [(m[2:], m) for o, m, *_ in S[x:] if o == 17 and m.startswith(varint(c.i) + b"\2\x10")]
assert ef.touches("AB", 20, {c.i: "AB"}) == 1
assert ef.touches("AB", 10, {c.i: "AB"}) == 1 and ef.touches("AB", 40, {c.i: "AB"}) == 2
run_for(ef, 0.2)
L = []
for _, m in told():  # its health, each time with a later clock: the game does not believe it otherwise
    v, p = rd_varint(m, len(varint(c.i)) + 2)
    L.append((v >> 1, rd_varint(m, p)[0] >> 1))
assert [h for _, h in L] == [30, 20, 0] and 1 < L[0][0] < L[1][0] < L[2][0], L
assert not q and c not in ef.C  # the game plays how it breaks
run_for(ef, 3)
assert q == [c.i]

# a bullet that passes through a device counts, although the game only says that it goes near
g, ef, q = mount((0, 0, 20))
ef.bot_uses(g.L[0], "turret")
run_for(ef, 0.1)
c = ef.C[0]
(x, y, z), i = c.pos, {c.i: "AB"}
assert ef.crossed("AB", i, (x, y + 0.5, z - 10), (x, y + 0.5, z - 0.4)) and ef.crossed("AB", i, (x + 9, y + 1.4, z), (x - 3, y - 0.6, z))
assert not ef.crossed("AB", i, (x, y + 0.5, z - 10), (x, y + 0.5, z - 4)) and not ef.crossed("AB", i, (x + 1, y + 0.5, z - 10), (x + 1, y + 0.5, z + 9))
assert not ef.crossed("no", i, (x, y, z), (x, y, z))

# the bots break the devices of the rivals
b = types.SimpleNamespace(team=0, pos=[x, y, z - 5])
((k, p, blow),) = ef.to_break(b)
assert k == ("device", c.i) and not ef.to_break(g.L[0])
blow(100, b), blow(200, b)
run_for(ef, 0.1)
assert c not in ef.C and not ef.to_break(b)

# the drones fly over what cannot be walked, and only a wall stops them
for what, wall, lasts, least, most in (("incendiary", 99, 1, 5, 21), ("drone", 8, 3, 5, 7.9)):
    g, ef, q = mount((0, 0, 60))
    g.nav = types.SimpleNamespace(
        ground=lambda p, r=3: (None, None),
        walls=types.SimpleNamespace(hits=lambda a, b, wall=wall: [2] if b[2] > wall else []),
        shows=lambda a, b: False,
        reaches=lambda a, b: False,
    )
    throw(ef, what)
    run_for(ef, lasts)
    c = ef.C[0]
    assert least < (c.air.middle if c.air else c.pos)[2] <= most and c.pos[2] <= wall, (what, c.pos)

# the Shock Punch and the Shuriken
g, ef, q = mount((0, 0, 5), (0, 0, 20))
ef.bot_uses(g.L[0], "turret")
field(ef, "punch")
run_for(ef, 0.6)
assert g.L[0].stunned > T[0] and not g.L[1].stunned and all(c.what != "turret" for c in ef.C), ef.C
g, ef, q = mount((0.3, 0, 20), (3, 0, 10))
throw(ef, "shuriken", 0, 1, 40)
run_for(ef, 1)
assert g.L[0].health == 0 and g.L[1].health == 100, [b.health for b in g.L]

# what is readied and put away comes back
g, ef, q = mount((0, 0, 40))
back.clear()
ef.recharge = lambda script, seconds: back.append((E.DEF[script], seconds))
ef.use(D["barrier"])
ef.draws("0" * 32)
run_for(ef, 2)
assert back == [("barrier", 0)] and throw(ef, "barrier", fuse=3000) is None
print("the rest of the abilities fine")

# --- as in the game: what was compared with its own scripts and sheets
WALL = types.SimpleNamespace(
    ground=lambda p, r=3: (0, (p[0], 0.0, p[2])),
    walls=types.SimpleNamespace(hits=lambda a, b: [2] if b[2] > 20 else [], clear=lambda a, b: True),
    shows=lambda a, b: True,
    reaches=lambda a, b: True,
    straight=lambda a, b: True,
    route_to=lambda a, b: [a, b],
)

# the Saw Launcher: its saws go through people, once each, and come back from the walls weaker
g, ef, q = mount((0, 0, 8), (0, 0, 12), (6, 0, 8))
g.nav = WALL
assert ef.use(D["saw"]) == "saw"
ef.saw([0, 1.4, 0], (0, 0, 1))
run_for(ef, 0.6)
assert [b.health for b in g.L] == [0, 0, 100], [b.health for b in g.L]
g, ef, q = mount((0, 0, 60))
g.nav = WALL
ef.saw([0, 1.4, 0], (0, 0, 1))
run_for(ef, 1)
c = ef.C[0]
assert c.bounces == 1 and c.v[2] < 0 and c.pos[2] < 20
run_for(ef, 10)
assert not ef.C
ef.impact(E.SAW, [0, 0, 60])  # the game may say it too: they are not counted twice
assert g.L[0].health < 100  # but without saws under way it does count
g, ef, q = mount((0, 0, 9))
ef.bot_uses(g.L[0], "turret")
run_for(ef, 0.1)
g.L[0].pos = [30, 0, 30]
ef.saw([0, 0.6, 0], (0, 0, 1))
run_for(ef, 0.6)
c = next(c for c in ef.C if c.what == "turret")
assert c.health == E.HOLD["turret"] - E.CUTS[0], c.health

# the Killstar: each burst has to be answered or the game puts it away; it is paid with health, and it heals when it stops
g, ef, q, Q = seen((0, 0, 30))
me.v = 100
ef.latest = (2, 650)
assert ef.use(D["killstar"]) == "killstar"
for _ in range(10):
    ef.fires_star()
    run_for(ef, 0.06, 0.02)
assert me.v == 80 and [b for o, b in Q if o == 42] == [skills.op42(2, 650, 32015)]
run_for(ef, 0.5)
assert [b for o, b in Q if o == 42][1:] == [skills.op42(2, 650, 32016)] and me.v == 80
run_for(ef, 1)
assert me.v == 100
for _ in range(60):
    ef.fires_star()
assert me.v == 1 and "overheat" in ef.notices
run_for(ef, 2.3)
assert me.v == 1
run_for(ef, 1)
assert me.v > 20 and "overheat" not in ef.notices
run_for(ef, 20)
assert ef.star is None
for o, b in {(o, b) for o, b in Q if o in (42, 45)}:
    assert e.parse(o, b)[1:] == (True, 1, 0), (o, b.hex())

# what the game says of a grenade counts: where it falls, when, and the fuse that it has left
g, ef, q = mount((0, 0, 40))
land = dict(id=1, path=b"p", fuse=2000, direction=(0, 0, 1), origin=(0, 1.5, 0), at=(0, 0, 26), flight=0.9)
sticky = E.MODEL["sticky_grenade"]
ef.launch(sticky, (0, 1.5, 0), (0, 0, 1), b"p")
assert ef.lobbed(land) == "sticky_grenade" and ef.lobbed(land) is None
run_for(ef, 1)
assert math.dist(ef.C[0].pos, (0, 0, 26)) < 0.1
run_for(ef, 1.7)
assert ef.C
run_for(ef, 0.3)
assert not ef.C  # two seconds from where it sticks
g, ef, q = mount((0, 0, 13))
ef.launch(sticky, (0, 1.5, 0), (0, 0, 1), b"p")
ef.lobbed(land)
at, up = 0.0, ef.C[0]
while not up.holds and at < 1:
    run_for(ef, 0.02, 0.02)
    at += 0.02
    g.L[0].pos = [0, max(0, up.pos[1] - 1), 13]
assert up.holds is g.L[0]
g.L[0].pos = [5, 0, 5]  # and it goes with whoever carries it
run_for(ef, 0.1)
assert math.dist(up.pos, (5, 1, 5)) < 0.01
run_for(ef, 2)
assert g.L[0].health == 0
g, ef, q = mount((0, 0, 40))
ef.launch(E.MODEL["frag"], (0, 1.5, 0), (0, 0, 1), b"p")
ef.lobbed(land | dict(fuse=0))
me.wound = None
run_for(ef, 0.1)
assert not ef.C  # held for too long

# an EMP ends what is under way, but not the Ultras; the Lockout ends those too, wherever they are
for what, by_emp, by_lockout in (("intel", True, True), ("camouflage", True, True), ("medic", False, True), ("swarm", False, True), ("plating", True, True)):
    for name, ends in (("jammed", by_emp), ("lockup", by_lockout)):
        g, ef, q = mount((0, 0, 40))
        ef.use(D[what])
        field(ef, what) if what in skills.FIELD else throw(ef, what)
        run_for(ef, 3)
        assert any(c.what == what for c in ef.C), what
        ef.lock(6, name)
        run_for(ef, 0.1)
        assert ends != any(c.what == what for c in ef.C), (what, name)
        assert what != "camouflage" or not ef.invisible
g, ef, q = mount((0, 0, 30))
ef.bot_uses(g.L[0], "biovida")
run_for(ef, 0.1)
assert ef.boosts
ef.jam((0, 0, 30), 10, 7.5)
run_for(ef, 0.1)
assert not ef.boosts and not ef.C

# Medico Supremo: room for more health, only for whoever is inside
g, ef, q = mount((0, 0, 40), ally=(1, 0, 1))
me.v, g.L[1].health = 100, 10
field(ef, "medic")
ef.me.health > 0 and ef.brake(500)
assert ef.brake(500) == 99  # nobody dies while they put it down
run_for(ef, 3)
assert g.L[1].health == 100 and topped.count(25) > 4 and None not in topped
feet = [20, 0, 0]
ef.me.pos = lambda: tuple(feet)
run_for(ef, 0.5)
assert topped[-1] is None

# an ADS stops what is thrown too, but not through a wall
for clear in (True, False):
    g, ef, q = mount((0, 0, 40))
    back = []
    ef.recharge = lambda script, seconds: back.append(E.DEF[script])
    ef.bot_uses(g.L[0], "defence")
    c = ef.C[0]
    c.pos = [0, 0, 6]
    run_for(ef, 1)
    g.nav = types.SimpleNamespace(**vars(WALL) | {"walls": types.SimpleNamespace(hits=lambda a, b: [] if clear else [2], clear=lambda a, b: clear)})
    throw(ef, "cherry", 0, 0, 5)
    run_for(ef, 0.25)
    assert any(c.what == "cherry" for c in ef.C) != clear and back == (["cherry"] if clear else []), (clear, back, [c.what for c in ef.C])

# the fire goes on for a while out of it, and does not let them heal
g, ef, q = mount((0, 0, 5))
ef.sets_fire(g.L[0], "purifier")
run_for(ef, 6)
assert 15 <= g.L[0].health <= 35, g.L[0].health
ef.notice("burns", 1)
assert ef.festers()
run_for(ef, 1.2)
assert not ef.festers()

# a blast hurts the devices of the rivals
g, ef, q = mount((0, 0, 9))
ef.bot_uses(g.L[0], "turret")
run_for(ef, 0.1)
ef.blow_up(list(ef.C[0].pos), "frag")
assert ef.C[0].health == E.HOLD["turret"] - 140

# a mine takes less from whoever is crouching; the Hidden Blade makes the Eagle Vision last; the Killstar put away without firing is over
g, ef, q = mount((0, 0, 40))
ef.launch(landmine, (0, 1.5, 0), (0, 0.0, 1))
run_for(ef, 4)
g.L[0].moves.state = E.CROUCHES
g.L[0].pos = [0, 0, ef.C[0].pos[2] + 2]
run_for(ef, 1)
assert g.L[0].health == 100 - E.CROUCHED, g.L[0].health
g, ef, q = mount((0, 0, 40))
field(ef, "eagle")
run_for(ef, 20)
ef.refreshes()
run_for(ef, 20)
assert any(c.what == "eagle" for c in ef.C)
run_for(ef, 6)
assert not ef.C
ef.use(D["killstar"])
ef.draws(E.KILLSTAR)
run_for(ef, 3)
assert ef.star
ef.draws("0" * 32)
run_for(ef, 0.2)
assert ef.star is None
ef.use(D["killstar"])
ef.draws("0" * 32)  # at once: it waits a little, and is over too
run_for(ef, 1)
assert ef.star
run_for(ef, 2)
assert ef.star is None

# the bubble of the AEGIS and its shots, as a real match sent them
bubble = bytes.fromhex(
    "ef020201d49c85cae4a891a258e5fa9288e19b1becfe85b7ee94b4de9301fe080201d49c85cae4a891a258e5fa9288e19b1becfe85b7ee94b4de9301fe0803bc0298029c0203"
    "04626f6f6c0566616c736504626f6f6c0566616c736505666c6f617401305b57a4c49afd8440768e4b440101d49c85cae4a891a258b8cec2baeda48f018282bbd9d6a0a1bc9301a2c19e9201"
)
assert skills.read_object(bubble)[1] == 575
weapon, on = skills.read_fire(bytes.fromhex("c60301d49c85cae4a891a25886bbfff3aae0bd01ddc5acfbc5d4c0c5d6010100c8291fbf796747be0a3642bf"))
assert skills.hexa(weapon) == NG.AEGIS and on
print("as in the game")
