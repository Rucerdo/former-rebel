"""The end of a match in a real room, without the game: the scene of the best player and the emojis that the players of a team give each other."""

import math
import os
import time

os.environ.update(FR_RIVALS="2", FR_ALLIES="1", FR_BOTS_DELAY="0", FR_PREPARES="0", FR_MODE="domination", FR_MAP="attica", FR_RESPAWN="1")
from server import match_state, mvp, room, tables
from server.match_state import ENDED, IN_GAME, PRESENTS, RESULTS
from server.proxy import rd_varint, varint
from tests.pretend_player import misread, put_in

match_state.SCENE = 1.5
mvp.bot_mind.ANSWERS = 1


def wait(until, seconds=15):
    t = time.time()
    while not until():
        assert time.time() - t < seconds, "it does not happen"
        time.sleep(0.03)


a, pa, ta = put_in("Ann", "1.1.1.1", dict(faction=2, loadout=0, character=1))
b, pb, tb = put_in("Bert", "2.2.2.2", dict(faction=8, loadout=3))
S = room._S
wait(lambda: len(S.H) == 2 and S.pvp.stage == IN_GAME)
A, B = S.H
stages = tables.load("maps")["attica"]["stages"]
pa.pos, pb.pos = ((s[0] + 1, s[1], s[2]) for s in stages)  # each one beside a different stage


def end(best):
    """the match is over and they are the best"""
    for u in S.scoreboard.J:
        S.scoreboard.J[u].update(points=0, kills=0)
    with S.k:
        S.scoreboard.J[best].update(points=9000, kills=9)
        S.pvp.points = [1, 0] if S.scoreboard.J[best]["team"] == 0 else [0, 1]
        n = len(a.M), len(b.M)
        S.pvp.ends()
        S.pvp.until = time.time() + 0.5
    return n


x, y = end(A.u)
assert S.pvp.stage == ENDED and S.show.i
i = S.show.i
wait(lambda: S.pvp.stage == PRESENTS)
time.sleep(0.2)
for c, stage, since in ((a, stages[0], x), (b, stages[1], y)):
    M = c.M[since:]
    (body,) = [m for o, m in M if o == 32 and b"Ann" in m]
    pos = match_state.struct.unpack_from("<4f", body)
    assert math.dist(pos[:3], stage[:3]) < 0.1 and abs(pos[3] - math.radians(stage[3])) < 0.01, (pos, stage)
    assert [o for o, _ in M if o in (285, 32, 115)] == [285, 32, 115, 115]
    L = [m for o, m in M if o == 115]
    assert L == [mvp.op115(S.show.scene, mvp.READY), mvp.op115(S.show.scene, mvp.PLAYS, i)]

# an emoji for somebody of the team, once; not for oneself nor for a rival
wire = lambda u: varint(int(u[16:], 16)) + varint(int(u[:16], 16))
emoji = next(iter(tables.load("emojis")))
mate = next(u.u for u in S.rv.L if u.team == A.team)
x = len(a.M)
for to in (B.u, A.u, mate, mate):
    a.send_to(b"\xec\3" + wire(to) + room.SELF + wire(emoji))
wait(lambda: any(o == 491 for o, _ in a.M[x:]))
time.sleep(0.2)
(m,) = [m for o, m in a.M[x:] if o == 491]
assert m[:1] == b"\1" and rd_varint(m, 1)[0] == S.scoreboard.J[mate]["i"] and not any(o == 491 for o, _ in b.M)

# on the results the scene goes away, and the bots give theirs
wait(lambda: S.pvp.stage == RESULTS)
time.sleep(0.2)
assert S.show.i is None and a.M[-1][0] != 32 and any(o == 79 and rd_varint(m, 1)[0] == i for o, m in a.M)
S.show.waiting = [(0, q) for _, q in S.show.waiting]
wait(lambda: S.show.given.get(mate))
assert S.show.given[mate][0] == A.u
time.sleep(0.2)
assert mvp.AGENT in [rd_varint(m, 1)[0] for o, m in a.M if o == 491]

# a bot can be the best too, and a map without stages goes straight to the results
with S.k:
    S.pvp.begins()
wait(lambda: S.pvp.stage == IN_GAME)
q = S.rv.L[0]
end(q.u)
assert S.show.i
with S.k:
    S.show.ends()
wait(lambda: S.pvp.stage == RESULTS)
for c in (a, b):
    bad, n, _ = misread(c)
    assert not bad and n > 20, (n, bad[:4])
assert S.failures == 0
print("the best player fine")
