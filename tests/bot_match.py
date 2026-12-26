"""A whole match played by bots on a real map, without the game or the network: for the tests of the modes. Every message goes through the real reader of the game."""

import os
import random
import types

os.environ["FR_PREPARES"] = "0"

from gamefiles.emulator import Emulator
from server import bots as BT
from server import modes
from server.match_state import IN_GAME, Match
from server.navigation import NavMesh
from server.scoreboard import Scoreboard

T = [1000.0]
clock = lambda: T[0]
BT.time = types.SimpleNamespace(time=clock)
random.seed(5)
e = Emulator()
e.uids += [bytes([k & 255, k >> 8, 1] + [7] * 13) for k in range(9000)]


class Sender:
    """what the room does: one message for everybody, or the one of each player"""

    def __init__(self):
        self.L, self.n, self.players = [], 100, []

    def __call__(self, op, b, text=None):
        self.L.append((op, b, text))
        self.n += b[1] if op == 26 else 0

    def each_one(self, op, f, text=None):
        for q in self.players or [None]:
            b = f(q)
            b is not None and self(op, b, text)


def match(mode, rivals, allies, arena="attica"):
    s = Sender()
    p = Match(s, watch=clock)
    z = modes.create(mode, arena, s, lambda: s.n, p, lambda: None, watch=clock)
    board = Scoreboard(s)
    g = BT.Bots(s, lambda: s.n, z, lambda: None, lambda: True, lambda *a: None, p, NavMesh(arena), rivals, allies, thread=False, scoreboard=board)
    board.facing = bool(z.RULES)
    p.board = board if z.RULES else None
    p.begins()
    z.charge()
    g.create()
    while p.stage != IN_GAME:
        step(p, z, g, 0.5)
    return s, p, z, g, board


def step(p, z, g, dt=0.0501):
    """what room.py does in each turn"""
    T[0] += dt
    before = p.stage
    p.turn()
    if p.stage == 10 != before:
        g.create(first=not p.round)
    z.turn()
    g.turn()


def run(p, z, g, seconds, each=lambda: None, until=lambda: False):
    """until the match under way ends, or that condition"""
    for _ in range(int(seconds / 0.05)):
        step(p, z, g)
        each()
        if p.stage in (15, 17) or z.ROUNDS == 1 and p.stage != IN_GAME or until():
            return


def alone(mode, *who, arena="attica"):
    """a match without bots, with the players that are told: name, team, position"""
    s = Sender()
    P = {u: types.SimpleNamespace(u=u, team=t, pos=list(pos), i=50 + k) for k, (u, t, pos) in enumerate(who)}
    s.players = [next(iter(P.values()))]
    p = Match(s, watch=clock)
    z = modes.create(mode, arena, s, lambda: s.n, p, lambda: None, watch=clock)
    z.living = lambda: [(x.u, x.team, x.pos) for x in P.values()]
    z.standing = lambda: [(x.u, x.team) for x in P.values()]
    z.index = lambda w, q: 2 if q and q.u == w else P[w].i if w in P else None
    picks = []
    z.picks = lambda w, what, times=1: picks.append((w, what))
    p.begins()
    z.charge()
    return s, p, z, P, picks


def turn(p, z, seconds=0.25):
    """time goes by, without bots"""
    for _ in range(max(1, round(seconds / 0.25))):
        T[0] += 0.25
        p.turn()
        z.turn()


def valid(s, ops):
    """every message of those kinds is read by the game to its last byte. Returns the kinds there were"""
    seen = {(op, b) for op, b, _ in s.L if op in ops or op == 43 and len(b) < 160}
    for op, b in seen:
        assert e.parse(op, b)[1:] == (True, 1, 0), (op, b.hex())
    return {op for op, _ in seen}
