"""A player uses every ability in a real session, without the game: they say what the game says when it readies one, lets go of it or aims with it, and the server has to answer.
What it answers is read by the emulator (except the messages whose values it cannot read)."""

import os
import struct
import time

os.environ.update(FR_RIVALS="0", FR_ALLIES="0", FR_PREPARES="1", FR_MODE="domination", FR_MAP="midway", FR_COOLDOWN="1", FR_PREPARE="0")
from server import devices, effects, room, skills, tables
from server import equipment as ER
from server.equipment import SELF, uid_wire
from server.game_server import AEGIS
from server.proxy import rd_varint, varint
from tests.pretend_player import R, f3, misread, put_in, zz

a, pa, ta = put_in("Ann", "1.1.1.1", dict(faction=2, loadout=0))
b, pb, tb = put_in("Bert", "2.2.2.2", dict(faction=8, loadout=0))
S = room._S
A, B = S.H
E = effects.EQUIP
count = [0]
RIFLE = "694566366196C7620002DF68CCF14EE3"


def name():
    """a UID that nobody has used"""
    count[0] += 1
    return f"{0x5844454649414E54:016X}{0x100000000 + count[0]:016X}"


def readies(c, what):
    s = uid_wire(E[what])
    c.send_to(b"\x28" + SELF + s + s + uid_wire(name()) + bytes(8))
    time.sleep(0.15)


def lets_go(c, what, at, fuse=-1):
    """the action 13, that the game repeats in several messages"""
    t = b"\x0d" + varint(count[0] % 100 + 1) + SELF + uid_wire(skills.object_of(E[what])) + b"\0\0" + uid_wire(name())
    t += f3(*at) + f3(0, 0, 1) + zz(1000) + zz(fuse) + zz(0) + b"\1\1\0" + varint(1)
    t += f3(*at) + f3(0, 0, 1) + zz(200) + struct.pack("<f", 1) + b"\0" + b"\0\0" + b"\0\0" + f3(0, 1, 0)
    t += f3(0, 0, 0) + bytes(24)
    for _ in range(3):
        c.order((0, 0, 0), t)
        time.sleep(0.03)


def wields(c, weapon):
    c.order((0, 0, 0), b"\1\7\x0c\2\0" + SELF + varint(7) + varint(9) + uid_wire(weapon) + bytes(30))
    time.sleep(0.1)


scripts = {k: uid_wire(u) for k, u in tables.load("scripts").items()}


def uids_of(c):
    """the UID table of that player, as it is written"""
    return [uid_wire(u) for o, m in c.M if o == 26 for u in ER.uid_table(m)]


def since(c, x):
    return [o for o, _ in c.M[x:]]


assert A.lives() and B.lives(), R[-5:]
at = A.pos()
back = []
gives = A.ef.recharge
A.ef.recharge = lambda script, seconds: back.append((script, seconds))
for what, D in skills.DEPLOYS.items():
    x, y = len(a.M), len(b.M)
    readies(a, what)
    assert 40 in since(a, x) and 547 not in since(a, x) and not A.ef.C, what
    n = since(a, x).count(40)
    lets_go(a, what, at)
    time.sleep(D.delay + 0.45)
    L = since(a, x)
    assert L.count(547) == 1 and L.count(40) > n, (what, L)
    assert (39 in L) == bool(D.node), (what, L)
    assert (42 in L) == bool(D.waits or D.place) and (38 in L) == bool(D.shown), (what, L)
    assert 40 in since(b, y) and 547 not in since(b, y), (what, since(b, y))  # the others see it too
    for o in (28, 538, 541):  # the same for the two of them
        assert (o in L) == (o in since(b, y)), (what, o)
    assert (538 in L) == (what in devices.GUN) and (25 in since(b, y)) == (what in ("drone", "turret", "incendiary", "remedy")), (what, since(b, y))
    if what == "incendiary":  # the fire of its owner starts here; that of the others, with its second body
        fire, body = (
            next(i for i, u in enumerate(uids_of(a)) if u == scripts[x]) for x in ("skill_drone_flamethrower_shoot", "skill_player_drone_flamethrower_proxy")
        )
        starts = lambda c, x: [rd_varint(m, rd_varint(m, 0)[1])[0] for o, m in c.M[x:] if o == 40]
        assert fire in starts(a, x) and body not in starts(a, x) and body in starts(b, y) and fire not in starts(b, y)
        assert since(a, x).count(27) == 2
    for c in A.ef.C:
        c.ended = 0
    time.sleep(0.3)
    assert back.pop() == (E[what], D.cool) and not back, (what, back)
print("the thrown ones fine")

fields = {v: k for k, v in skills.FIELDS.items()}
for what, F in skills.FIELD.items():
    x, y = len(a.M), len(b.M)
    readies(a, what)
    s, p = uid_wire(fields[what]), uid_wire(E[what])
    a.send_to(b"\x28" + SELF + s + p + uid_wire(name()) + p + b"\1\4bool\4true\0\0\0\0\0")
    time.sleep(F.starts + min(0.4, F.lasts / 2))
    assert any(c.what == what for c in A.ef.C), (what, A.ef.C, R[-6:])
    L = since(a, x)
    assert L.count(40) >= 2 and L.count(40) - since(b, y).count(40) in (0, 1, 2), (what, L)  # the marks are only for their team
    assert (342 in L) == (what in skills.SHIELD), (what, L)
    x = len(a.M)
    for c in A.ef.C:
        c.ended = 0
    time.sleep(0.3)
    assert 37 in since(a, x), what
    A.ef.locked = B.ef.locked = 0
    assert back == ([(E[what], F.cool)] if F.cool else []), (what, back)
    back.clear()
print("the ones that start by themselves fine")

# the one of their own faction comes back to the hand
A.ef.recharge = gives
pa.orders.append("equip")
time.sleep(1.5)
readies(a, "drone")
lets_go(a, "drone", at)
time.sleep(0.7)
x = len(a.M)
A.ef.C[0].ended = 0
time.sleep(1.6)
assert 153 in since(a, x) and 15 in since(a, x), since(a, x)

# without abilities, none starts, and what was in the hand comes back afterwards
readies(b, "drone")
B.ef.lock(1, "jammed")
time.sleep(0.2)
x = len(b.M)
readies(b, "drone")
assert 37 in since(b, x) and 40 not in since(b, x), since(b, x)
time.sleep(1.2)
assert 45 in since(b, 0)
readies(b, "drone")
assert 40 in since(b, x)
wields(b, RIFLE)

# whom they aim at
s = uid_wire(name())
x = len(a.M)
a.send_to(b"\x86\3" + SELF[:0] + zz(5) + SELF + s + zz(skills.HIJACK) + b"\0" + varint(1) + uid_wire(name()) + varint(1) + f3(*at) + f3(*at))
time.sleep(0.2)
assert 390 in since(a, x), R[-4:]
a.send_to(b"\x86\3\1")  # cut short
readies(a, "purifier")
a.send_to(b"\xc6\3" + SELF + uid_wire(skills.object_of(E["purifier"])) + b"\1\0" + f3(0, 0, 1))
time.sleep(0.2)
assert A.ef.flames and A.ef.flames[2] and ta.is_alive(), R[-4:]
fired = []
A.ef.shotgun = lambda: fired.append(1)  # the one of the AEGIS says its shots in the same way
for on in (b"\1", b"\0", b"\1"):
    a.send_to(b"\xc6\3" + SELF + uid_wire(AEGIS) + on + b"\0" + f3(0, 0, 1))
time.sleep(0.2)
assert len(fired) == 2, fired

# each saw starts a script that says where it leaves and where to
s, x, y = uid_wire(tables.load("scripts")["skill_buzzsaw_trajectory"]), len(a.M), len(b.M)
where = skills.landing((at[0], at[1] + 1.4, at[2]), (0, 0, 0), effects.SAW)
a.send_to(b"\x28" + SELF + s + bytes(2) + uid_wire(name()) + bytes(2) + b"\1" + skills.text("SkillScriptDeployInfoDataType") + skills.text(where) + bytes(5))
time.sleep(0.2)
assert 40 in since(a, x) and 40 in since(b, y), (since(a, x), since(b, y))  # everybody sees it
assert A.ef.before.get("a saw") and not A.ef.expected - {"hijack"} and ta.is_alive(), R[-4:]

# the Killstar: every shot costs health, and each burst is answered once
readies(a, "killstar")
assert A.ef.star, R[-4:]
health, x = A.health, len(a.M)
for k in range(5):
    t = b"\1\x0c" + varint(64 + k) + SELF + varint(7) + varint(9) + uid_wire(effects.KILLSTAR) + b"\0\1\x0a" + bytes([k]) + b"\x36\1\x81\x32"
    for _ in range(2):  # and the game repeats them
        a.order((0, 0, 0), t + f3(1, 2, 3) + b"\x9a\3" + f3(4, 5, 6) + b"\0\0" + bytes(60))
time.sleep(0.2)
assert A.health == health - 5 * effects.STAR[1] and since(a, x).count(42) == 1, (health, A.health, since(a, x), [m.hex() for o, m in a.M[x:] if o in (3, 42)])
time.sleep(0.4)
assert since(a, x).count(42) == 2
print("the others fine")

for c in (a, b):
    c.M = [(o, m) for o, m in c.M if o not in (15, 38, 42)]  # their values are read by the script, not by the message
    bad, n, uids = misread(c)
    assert not bad, bad[:4]
    print("good", n, "messages")
