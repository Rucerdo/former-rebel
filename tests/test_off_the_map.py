"""Whoever jumps off the map dies, and nobody who is on it does."""

import os
import struct
import time

os.environ.update(FR_RIVALS="1", FR_ALLIES="0", FR_PREPARES="1", FR_MODE="freeforall", FR_MAP="attica", FR_RESPAWN="1", FR_BOT_ABILITIES="0", FR_RIVAL_AIM="0")

from server import game_server as G
from server import modes, room
from server.match_state import IN_GAME
from tests.pretend_player import R, put_in


def wait(f, seconds=20):
    until = time.time() + seconds
    while not f() and time.time() < until:
        time.sleep(0.05)
    assert f(), R[-6:]


for arena in ("attica", "echelon", "jorvik"):
    nav, m = room.mesh_nav(arena), modes.MAPS[arena]
    spots = [z["pos"] for z in m["zones"].values()] + [p[:3] for side in ("attack", "defence") for phase in m[side] for p in phase]
    assert all(nav.under(p) < 1 for p in spots), arena
    assert not [
        i for i, t in enumerate(nav.T) if i not in nav.traps and nav.under([sum(nav.V[k][axis] for k in t[:3]) / 3 for axis in range(3)]) >= G.DEEP
    ], arena

a, pa, ta = put_in("Ann", "1.1.1.1", dict(faction=2, loadout=0))
S = room._S
wait(lambda: S.pvp.stage == IN_GAME and S.H and S.H[0].lives())
A = S.H[0]


def moves(p, seconds):
    until = time.time() + seconds
    while time.time() < until:
        pa.pos = p
        a.order()
        time.sleep(0.03)


def comes_back(n):
    """it respawns, for the time number n, and walks away from there"""
    wait(lambda: sum(o == 155 for o, _ in a.M) == n)
    x, y, z = struct.unpack_from("<3f", [m for o, m in a.M if o == 155][-1], 1)
    moves((x, y, z), 1.6)
    while not any(o == 75 for o, _ in a.M):  # the first appearance is over
        moves((x, y, z), 0.2)
    moves((x + 2, y, z), 1)
    return x + 2, y, z


with S.k:
    A.wound(500)
x, y, z = comes_back(1)
assert A.lives()
moves((x, y - 4, z), 1)  # down some stairs
assert A.lives()
deaths = S.scoreboard.J[A.u]["deaths"]
moves((x, y - 40, z), 1)
row = S.scoreboard.J[A.u]
assert not A.lives() and row["deaths"] == deaths + 1 and row["kills"] == 0 and any("falls off the map" in t for t in R), (A.lives(), row, R[-5:])
comes_back(2)
assert A.lives()
assert S.scoreboard.J[A.u]["deaths"] == deaths + 1
print("good", flush=True)
os._exit(0)
