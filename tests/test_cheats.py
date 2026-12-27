"""The cheats of a match on one's own, without the game: the magazine is filled up before it runs out, the damage arrives reduced they heal with each kill and they go faster."""

import os
import struct
import time

os.environ.update(FR_RIVALS="1", FR_ALLIES="0", FR_BOTS_DELAY="60", FR_PREPARES="0", FR_MODE="deathmatch", FR_MAP="midway", FR_BOT_ABILITIES="0")
os.environ.update(FR_ENDLESS="1", FR_HARM="0.25", FR_SPEED="1.5", FR_HEALS="0.15", FR_REGENERATE="0")
from server import attachments, room
from server import game_server as G
from server.bots import op437
from server.proxy import rd_varint
from tests.pretend_player import fires, misread, put_in, wait

a, pa, ta = put_in("Ann", "1.1.1.1", dict(faction=2, loadout=0))
S = room._S
wait(lambda: S.H and S.H[0].lives())
A = S.H[0]
ammo = lambda: [m for o, m in a.M if o == 437]
pa.orders.append("equip")  # what their launcher asks for on entering
wait(lambda: len(ammo()) >= 2)
time.sleep(1)
u = attachments.weapons_of(0)[0]
P = attachments.fitted(u, 0)
clip = attachments.clip(u, P) + G.BULLETS  # with that many, the game never sees the end of the magazine
assert G.BULLETS > 500 and any(o == 17 and m.endswith(struct.pack("<f", G.BULLETS)) for o, m in a.M)
full = lambda m: m == op437(G.AGENT, rd_varint(m, 1)[0], clip, attachments.reserve(u, P))
given = next(m for m in ammo() if full(m))


def shoots(k, left):
    n = len(ammo())
    for _ in range(3):  # the game repeats it until the acknowledgement
        a.send_to(b"\2" + bytes(9) + fires(u, k, [((4, 5, 6), None, False)], left=left))
    time.sleep(0.3)
    return ammo()[n:]


assert shoots(1, clip - 1) == [] and shoots(2, clip // 2 + 1) == []
assert shoots(3, clip // 2) == [given] and shoots(4, 0) == [given]

with S.k:
    A.wound(40)
assert A.health == 90
with S.k:
    A.wound(1)
assert A.health == 89  # nobody hits for nothing
with S.k:
    A.health = 70
    S.rv.note_down(A.u, S.rv.L[0].u)
assert A.health == 85  # and with each kill they get some back
with S.k:
    A.health = 90
    A.kills()
    assert A.health == 100  # never more than all of it
    A.health = 89
G.HARM = 0
with S.k:
    A.wound(500)
assert A.health == 89 and A.lives()
faster = [m for o, m in a.M if o == 17 and m[:5] == b"\2\1\0\0\1"]
assert len(faster) == 2 and faster[1].endswith(struct.pack("<f", 0.5))
bad, n, _ = misread(a)
assert not bad and n > 20, bad[:4]
print("good")
