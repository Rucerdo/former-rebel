"""Everybody against everybody, without the game: two players in a room, and each one's game has to believe that they are alone in their team."""

import os
import time

os.environ.update(
    FR_RIVALS="2",
    FR_ALLIES="2",
    FR_BOTS_DELAY="0",
    FR_PREPARES="1",
    FR_RESPAWN="1",
    FR_BOT_ABILITIES="0",
    FR_RIVAL_AIM="0",
    FR_MODE="freeforall",
    FR_MAP="attica",
)
from server import game_server as G
from server import room
from server.match_state import ENDED, IN_GAME
from server.proxy import rd_varint
from tests.pretend_player import misread, put_in, zz


# two players: the game of each one
def wait(what, seconds=15):
    t = time.time()
    while not what():
        assert time.time() - t < seconds, "it does not come"
        time.sleep(0.03)


def points(c):
    m = [m for o, m in c.M if o == 33][-1]
    a, i = rd_varint(m, 0)
    return a >> 1, rd_varint(m, i)[0] >> 1


def sides(c):
    """{position of each one: team}, as that game has been told last"""
    r = {}
    for o, m in c.M:
        if o == 35:
            _, i = rd_varint(m, 0)
            who, i = rd_varint(m, i)
            _, i = rd_varint(m, i)
            r[who] = rd_varint(m, i)[0] >> 1
    return r


a, pa, ta = put_in("Ann", "1.1.1.1", dict(faction=2, loadout=0))
b, pb, tb = put_in("Bert", "2.2.2.2", dict(faction=8, loadout=0))
S = room._S
wait(lambda: len(S.H) == 2 and S.pvp.stage == IN_GAME and all(x.u for x in S.rv.L))
A, B = S.H
assert len({A.team, B.team, *(x.team for x in S.rv.L)}) == 5 and len(S.rv.L) == 3
for c, other in ((a, B), (b, A)):
    L = sides(c)
    assert L[G.AGENT] == 0 and L[other.i] == 1 and all(L[x.i] == 1 for x in S.rv.L), L
    assert next(m for o, m in c.M if o == 147)[G.equipment.TEAM_147] == 0
    for m in (m for o, m in c.M if o == 32):
        assert other.title.encode() not in m or zz(1) in m
assert B.u in S.rv.targets(A.team) and A.u in S.rv.targets(B.team) and A.u not in S.rv.targets(A.team)

# Ann brings down Bert and a bot; Bert, nobody: each game has its own score
with S.k:
    S.rv.yours(B.u, 500, who=A)
    x = next(x for x in S.rv.L if x.alive())
    S.rv.yours(x.u, 500, who=A)
time.sleep(0.2)
others = max([0, *(S.scoreboard.J[q.u]["kills"] for q in S.rv.L)])
assert S.scoreboard.J[A.u]["kills"] == 2
assert points(a) == (2, others) and points(b) == (S.scoreboard.J[B.u]["kills"], 2), (points(a), points(b))
# nobody can change team here
team = A.team
with S.k:
    A.swap(1)
assert A.team == team

# they come back far from everybody
with S.k:
    spots = [S.zones.spawn_point(A.team) for _ in range(5)]
assert len({tuple(q[:3]) for q in spots}) == 5
# the end: for the one who wins it is their team, and for the other, the other one
with S.k:
    S.pvp.limit = 3
    S.scoreboard.J[A.u]["kills"] = 3
    S.pvp.counts()
wait(lambda: S.pvp.stage == ENDED)
time.sleep(0.2)
won = lambda c: [m for o, m in c.M if o == 278][-1]
assert won(a)[:2] == b"\1" + zz(0) and won(b)[:2] == b"\1" + zz(1)
for c in (a, b):
    bad, n, _ = misread(c)
    assert not bad and n > 30, bad[:4]

# to a mode with teams, on the same map: the game has to join again
told = []
pa.send_to = pb.send_to = lambda **d: "refused" in d and told.append(d["refused"])
with S.k:
    S.change("deathmatch", "attica")
wait(lambda: not S.living)
assert told == ["world"] * 2 and not S.failures, told
print("free for all fine")
