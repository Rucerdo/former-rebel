"""The repetition of a death: the doubles whoever dies gets, their own orders on the way back, and the recording of the game put in order."""

import os
import struct
import sys
import time
import types

os.environ.update(
    FR_RIVALS="2",
    FR_ALLIES="1",
    FR_PREPARES="1",
    FR_MODE="freeforall",
    FR_MAP="attica",
    FR_RESPAWN="1",
    FR_BOT_ABILITIES="0",
    FR_RIVAL_AIM="0",
    FR_BOTS_DELAY="0",
)

from server import bridge, replay, room
from server.bots import op3
from server.match_state import IN_GAME
from server.proxy import rd_varint
from tests.pretend_player import R, put_in

# the recording: a memory of our own, with a queue that goes round
BASE, MANAGER, AT, ROOM, FIRST = 0x7000, 0x1000, 0x100000, 64, 50
memory = {}


def put(a, b):
    memory.update({a + k: x for k, x in enumerate(b)})


read = lambda a, n: bytes(memory.get(a + k, 0) for k in range(n))
process = types.ModuleType("companion.process")
process.B, process.write, process.rd = BASE, put, read
process.alive = process.d = process.q = process.client = process.ror = process.M = None
sys.modules["companion.process"] = process  # the real one looks for the open game
from companion import repetition as C

own, bot = bytes(range(16)), bytes(range(100, 116))
sent = []


def message(t, table, uid, pos=None):
    a = 0x200000 + len(sent) * 0x100
    put(a, struct.pack("<Q", BASE + table))
    put(a + (0x10 if table == C.ORDERS else 0x18), uid)
    if pos:
        put(a + 0x20, struct.pack("<QI", a + 0x40, 0x80000001))
        put(a + 0x40 + C.PLACE, struct.pack("<3f", *pos))
    put(AT + (FIRST + len(sent)) % ROOM * 16, struct.pack("<qQ", t, a))
    sent.append(a)
    return a


for t in range(12):
    message(t * 10, C.EQUIPMENT, bot)
kit = message(200, C.EQUIPMENT, own)
for t in range(5):
    message(300 + t, C.ORDERS, bot, (t, 0, 0))
young = [message(1000, C.ORDERS, own, (1, 2, 3)), message(1001, C.ORDERS, bot, (4, 5, 6)), message(1002, C.EQUIPMENT, bot)]
put(MANAGER + C.RECORDED, struct.pack("<QIII", AT, ROOM, FIRST, (FIRST + len(sent)) % ROOM))
put(MANAGER + 0xC8, bytes(x ^ 255 for x in own))
all_of_it = lambda: sorted(struct.unpack("<Q", read(AT + k * 16 + 8, 8))[0] for k in range(ROOM))
before = all_of_it()
put(MANAGER + 0x30, b"\2")
assert C.tidy(MANAGER, BASE, 900, read, put) == 0, "while it plays, nobody touches it"
put(MANAGER + 0x30, b"\1")
assert C.tidy(MANAGER, BASE, 900, read, put) == 7
assert [a for _, a in C.queue(MANAGER, read)[3]] == sent[2:12] + [kit] + young
assert all_of_it() == before, "no message is lost nor there twice"
assert C.tidy(MANAGER, BASE, 900, read, put) == 0
assert C.moves(MANAGER, BASE, (10, 20, 30), read, put) == 1
assert [struct.unpack("<3f", read(a + 0x40 + C.PLACE, 12)) for a in young[:2]] == [(11, 22, 33), (4, 5, 6)]


for turn in range(-31, 32):
    at, heading = replay.place(op3(300, 5, 160, (1, 2, 3), turn / 10, 2, 100))
    assert at == (1, 2, 3) and abs(heading - turn / 10) < 0.001 and replay.place(op3(300, 5, 160, (1, 2, 3), turn / 10 + 6.2832, 2, 100))[1] <= 3.1416, turn


def watched(*states):
    L, now = list(states), [0]

    def sleep(s):
        now[0] += s

    return C.watch(lambda: L.pop(0) if len(L) > 1 else L[0], lambda: now[0], sleep)


assert [watched(1, 1, 2, 2, 0), watched(1, 0), watched(1), watched(0), watched(1, 2)] == ["ended", "respawned", "does not start", "not asked for", "too long"]


# the match
def wait(f, seconds=20):
    until = time.time() + seconds
    while not f() and time.time() < until:
        time.sleep(0.05)
    assert f(), R[-6:]


scripts = []
bridge.Bridge.script = lambda pu, *x: scripts.append(x)
a, pa, ta = put_in("Ann", "1.1.1.1", dict(faction=2, loadout=0))
assert not pa.replays, "off unless FR_REPEATS says so"
pa.replays = True
S = room._S
wait(lambda: S.pvp.stage == IN_GAME and S.H and S.H[0].lives())
A = S.H[0]


def moves(seconds):
    until = time.time() + seconds
    while time.time() < until:
        pa.pos = tuple(c + d for c, d in zip(A.pos(), (0.02, 0, 0)))
        a.order(tuple(c - 100 for c in pa.pos))
        time.sleep(0.02)


def dies(killer):
    """what their game gets on asking for the repetition"""
    n = len(a.M)
    scripts.clear()
    with S.k:
        S.scoreboard.kill(killer, A.u, room.weapons.M4)
        A.wound(500)
    assert not A.lives()
    a.send_to(b"\xa8\4")
    moves(0.5)
    return [m for o, m in a.M[n:] if o == 32 and marked(m)]


def marked(m):
    """whether it is of a double: the byte after the two names"""
    p = 16
    for _ in range(2):
        _, p = rd_varint(m, p)
        n, p = rd_varint(m, p)
        p += n + 1
    return m[p] & 4


wait(lambda: (moves(0.2), any(x.placed for x in S.rv.L))[1])
enemy = next(x for x in S.rv.L if x.placed)
moves(1)
assert not dies(enemy.u) and ("respawn_button", 0) in scripts and not any(x[:2] == ("repetition", 2) for x in scripts), (scripts, "alive for too short a time")
wait(lambda: (moves(0.2), A.lives())[1])
moves(1)
assert ("repetition", 1, 0, 0, 0) in scripts
n = len(a.M)
moves(replay.FROM + 0.5)
echoed = [m for o, m in a.M[n:] if o == 3 and rd_varint(m, 0)[0] == replay.SELF]
assert 15 < len(echoed) < 30, len(echoed)
enemy = next(x for x in S.rv.L if x.placed and x.alive() and S.replay.lives[x.i][-1].t < time.time() - replay.FROM - 0.2)
S.replay.lives[enemy.i][-1].dressed[:] = [time.time() - 5]
L = dies(enemy.u)
who = [rd_varint(m, 16)[0] for m in L]
assert replay.SELF in who and enemy.i in who and A.i not in who and len(set(who)) == len(who), who
asked = [x for x in scripts if x[:2] == ("repetition", 2)]
assert len(asked) == 1 and all(abs(x - 100000) < 2000 for x in asked[0][2:]) and ("respawn_button", 0) not in scripts, scripts
assert all(-3.1416 < struct.unpack_from("<f", m, 12)[0] < 3.1416 for m in L), "the game leaves the match with any other heading"
x, y, z = struct.unpack_from("<3f", next(m for m in L if rd_varint(m, 16)[0] == replay.SELF))
assert abs(x - A.pos()[0]) < 8 and abs(y - A.pos()[1]) < 1
moves(1.5)
assert ("respawn_button", 0) not in scripts, "the equipment that comes meanwhile does not take it away"
assert S.replay.doubles(A, A.i, enemy.i, time.time(), [(0, time.time())]) is None, "whoever took their things while the game was not recording"
print("good", flush=True)
os._exit(0)
