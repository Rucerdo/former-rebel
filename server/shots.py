"""The shots inside an op2: where each bullet goes and what it hits. A shotgun sends all its pellets in one shot, and each identifier only the first time that it appears:
afterwards it is said by its place in the list of that shot. That is why it has to be read whole.
Shot (action 12) = shooter, instance and model of the weapon, two bytes, 10, shot of the magazine, bullets left, number of traces, and the traces one after another.
Trace = its number (not in the first one), what it is (bits), origin (only in the first), end, new identifiers, bullet, and what depends on those bits:
without 4096, an identifier and two numbers; 64 = a number; 1 = hits something: three numbers, what is hit, two more, the material and, with 512, the area of the body;
2 = volumes of agents that it crosses: how many, and which. Without 2048 each identifier goes whole there, instead of its place in the list."""

import collections
import math
import struct

from server.proxy import rd_varint, varint

ACTION = 12
OPEN = 60  # the least that a weapon opens from the hip; down the sights, a shotgun gets to 57 and the others to 1
UNREAD = collections.deque(maxlen=3)  # shots that could not be read, for the log
HITS, VOLUME, NUMBER, AREA, FOLLOWS, PLACES, SAME = 1, 2, 64, 512, 1024, 2048, 4096
SELF = varint(1) + varint(0x5844454649414E54)  # the character of the player in their own game


# hit = what is hit, or None; volumes = agents whose volume it crosses; spread = how open the weapon was
Trace = collections.namedtuple("Trace", "end bullet hit material area volumes spread", defaults=(0,))


class Shot:
    """weapon = its model; key = its bytes, always the same however many times it is repeated; left = bullets still in the magazine"""

    def __init__(self, weapon, origin, traces, key, left):
        self.weapon, self.origin, self.traces, self.key, self.left = weapon, origin, traces, key, left
        self.end = traces[0].end

    def aimed(self):
        """whether they were looking down the sights. Only the traces that hit something say how open the weapon was"""
        return any(t.hit for t in self.traces) and max(t.spread for t in self.traces) < OPEN

    def bullets(self):
        """the traces of each bullet, in order: a shotgun has many"""
        D = {}
        for t in self.traces:
            D.setdefault(t.bullet, []).append(t)
        return [*D.values()]


def _uid(m, p):
    low, p = rd_varint(m, p)
    high, p = rd_varint(m, p)
    return f"{high & 0xFFFFFFFFFFFFFFFF:016X}{low & 0xFFFFFFFFFFFFFFFF:016X}", p


def _place(m, p):
    r = struct.unpack_from("<3f", m, p)
    if not all(math.isfinite(x) and abs(x) < 1e5 for x in r):
        raise ValueError
    return r, p + 12


def _read(m, k):
    """the shot whose shooter is at k: (Shot, where it ends)"""
    p = k + len(SELF)
    _, p = _uid(m, p)
    weapon, p = _uid(m, p)
    if m[p + 2] != 10:
        return None, p  # something else about the weapon, such as reloading
    U, traces, origin = [], [], None

    def known(p):
        if not what & PLACES:
            return _uid(m, p)
        v, p = rd_varint(m, p)
        return (U[v >> 1] if v >> 1 < len(U) else None), p

    def skip(p, n):
        for _ in range(n):
            _, p = rd_varint(m, p)
        return p

    left, p = rd_varint(m, skip(p + 3, 1))  # a light machine gun has more bullets than what fits in a byte
    n, p = rd_varint(m, p)
    if not 0 < n < 200:
        raise ValueError
    for j in range(n):
        p = skip(p, j > 0)
        what, p = rd_varint(m, p)
        if not what & FOLLOWS:
            start, p = _place(m, p)
            origin = origin or start
            p = skip(p, 1)
        end, p = _place(m, p)
        new, p = rd_varint(m, p)
        if new > 8:
            raise ValueError
        for _ in range(new):
            u, p = _uid(m, p)
            U.append(u)
        bullet, p = m[p], p + 1
        hit = material = area = None
        volumes = []
        if not what & SAME:
            p = skip(p, 4)
        if what & NUMBER:
            p = skip(p, 1)
        if what & HITS:
            hit, p = known(skip(p, 3))
            material, p = known(skip(p, 2))
            if what & AREA:
                area, p = known(p)
        spread, p = rd_varint(m, p + 1)
        if what & VOLUME:
            many, p = rd_varint(m, p)
            if many > 32:
                raise ValueError
            for _ in range(many):
                u, p = known(p)
                volumes.append(u)
        traces.append(Trace(end, bullet, hit, material, area, volumes, spread >> 1))
    return Shot(weapon, origin, traces, bytes(m[k:p]), left >> 1), p


def read(m):
    """every shot of an op2. The game repeats each one until the acknowledgement: count each key once"""
    L, k = [], m.find(SELF)
    while k >= 0:
        j = k - 2  # before the shooter, its kind and a counter
        while j > 0 and k - j < 6 and m[j] & 128:
            j -= 1
        p = k + 1
        if any(m[i] == ACTION for i in range(max(0, k - 4), k - 1)):
            try:
                s, p = _read(m, k)
                s and L.append(s)
            except (IndexError, ValueError, TypeError, struct.error):
                UNREAD.append(bytes(m[k:]))
        k = m.find(SELF, p)
    return L
