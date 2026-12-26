"""The repetition of a death, through the eyes of whoever killed. The game records what it receives and plays it by itself; the server only gives it the doubles.

- The one who has just died asks for it (op552). The game then shows from FROM seconds before the death to a little after.
- What moves in it are doubles: the same characters, with every bit of their UID the other way round. The game turns the UIDs of what it recorded.
- A double comes with an op32 that carries a mark; without it a second player would appear in the match.
- The orders of op3 have to have reached the game live: those sent afterwards it throws away. That is why everybody also gets their own back while they play
  (game_server.receive), and why companion/repetition.py puts in order what the game has recorded."""

import collections
import math
import struct
import time

from server.proxy import rd_varint, varint
from server.scoreboard import zz

FROM = 4.5  # seconds before the death that the game shows
KEPT = FROM + 2  # seconds
LASTS = 10  # seconds from the death until it has ended for sure
PACE = 0.2  # seconds between two of their own orders
SELF = 2  # everybody is that number in their own game


class Reader:
    """copies a message, changing some of the numbers it goes past"""

    def __init__(self, b, dead):
        self.b, self.dead, self.p, self.out = b, dead, 0, []

    def raw(self, n):
        self.out.append(self.b[self.p : self.p + n])
        self.p += n

    def number(self, new=None):
        v, q = rd_varint(self.b, self.p)
        self.out.append(self.b[self.p : q] if new is None else new)
        self.p = q
        return v

    def uid(self, n=1):
        for _ in range(n):
            i, _ = rd_varint(self.b, self.p)
            self.number(varint(SELF) if i == self.dead else None)


def body(b, dead, pos, yaw, number):
    """op32 (bots.op32) of a double. dead = the number the others know the player by"""
    r = Reader(b, dead)
    r.p = 16
    r.out.append(struct.pack("<4f", *pos, yaw))
    for _ in range(2):  # the name, twice
        r.uid()
        r.raw(r.number())
        r.raw(1)
    r.out.append(bytes([b[r.p] | 4]))  # the mark
    r.p += 1
    r.raw(36)
    r.uid()
    r.number(varint(number))
    r.raw(3)
    r.number(zz(100))
    r.uid()
    r.raw(16 + 1 + 17)
    if b[r.p] == 2:  # the account: only one body can have it
        n, q = rd_varint(b, r.p + 1)
        r.p = q + n
    else:
        r.p += 2
    r.out.append(b"\0\0")
    r.raw(16 + 1)
    r.number()
    r.number()
    r.uid(4)
    r.raw(5 + 1)
    r.uid(14)
    r.raw(3)
    if r.p != len(b):
        raise ValueError("op32 of another shape")
    return b"".join(r.out)


def place(b):
    """(position, heading) of an op3. The heading goes from -pi to pi: with any other the game rejects the op32 and leaves the match"""
    _, p = rd_varint(b, 0)
    _, p = rd_varint(b, p + 3)
    _, p = rd_varint(b, p + 1)
    for _ in range(4):
        _, p = rd_varint(b, p)
    heading = struct.unpack_from("<h", b, p)[0] * math.pi / 32768
    p += 2
    for _ in range(2):
        _, p = rd_varint(b, p)
    return struct.unpack_from("<3f", b, p), heading


class Life:
    """a body, from when it appears until it is taken off"""

    def __init__(self, t, f):
        self.t, self.body = t, f
        self.end = math.inf
        self.dressed = []  # when it was given each thing it carries
        self.orders = collections.deque()


class Recorder:
    """where everybody has been in the last seconds"""

    def __init__(self):
        self.lives = {}

    def hears(self, op, f):
        """a message that goes out to everybody"""
        if op not in (3, 32, 79, 153):
            return
        t, b = time.time(), f(None)
        if not b:
            return
        if op == 32:
            i, _ = rd_varint(b, 16)
            self.lives.setdefault(i, collections.deque(maxlen=2)).append(Life(t, f))
            return
        L = self.lives.get(rd_varint(b, op != 3)[0])
        if not L:
            return
        v = L[-1]
        if op == 79:
            v.end = t
        elif op == 153:
            v.dressed.append(t)
        else:
            v.orders.append((t, b))
            while v.orders[0][0] < t - KEPT:
                v.orders.popleft()

    def doubles(self, q, dead, killer, t, unseen=()):
        """the op32 of the doubles for the game of q, where they are the body number `dead` for the others. killer = its number; t = when they died;
        unseen = [(from, to)] when that game was not recording. None if there is nothing to see"""
        start, R = t - FROM, {}
        for i, L in self.lives.items():
            v = next((v for v in L if v.t < start < v.end), None)
            o = v and next((b for x, b in v.orders if start - 1 < x <= t), None)
            if o and (i == dead or not any(a <= x <= z for x in v.dressed for a, z in unseen)):
                R[i] = body(v.body(q), dead, *place(o), 30000 + i % 30000)
        return list(R.values()) if dead in R and killer in R and dead != killer else None
