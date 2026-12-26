"""The shots inside an op2: where each bullet goes and what it hits. A shotgun sends all its pellets in one shot, and each identifier only the first time that it appears:
afterwards it is said by its place in the list of that shot. That is why it has to be read whole.
Shot (action 12) = shooter, instance and model of the weapon, two bytes, 10, shot of the magazine, bullets left, number of traces, and the traces one after another.
Trace = its number (not in the first one), what it is (bits), origin (only in the first), end, new identifiers, bullet, and what depends on those bits:
1 = hits something: three numbers (four with 64), what is hit, two more, the material and, with 512, the area of the body; 2 = the volume of an agent: which one.
"""

import collections
import math
import struct

from server.proxy import rd_varint, varint

ACTION = 12
HITS, VOLUME, NUMBER, AREA, FOLLOWS = 1, 2, 64, 512, 1024
SELF = varint(1) + varint(0x5844454649414E54)  # the character of the player in their own game


# hit = what is hit, or None; volume = agent whose volume it crosses, or None
Trace = collections.namedtuple("Trace", "end bullet hit material area volume")


class Shot:
    """weapon = its model; key = its bytes, always the same however many times it is repeated"""

    def __init__(self, weapon, origin, traces, key):
        self.weapon, self.origin, self.traces, self.key = weapon, origin, traces, key
        self.end = traces[0].end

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
        raise ValueError
    n, p = rd_varint(m, p + 5)
    U, traces, origin = [], [], None
    if not 0 < n < 200:
        raise ValueError

    def known(p):
        v, p = rd_varint(m, p)
        return (U[v >> 1] if v >> 1 < len(U) else None), p

    def skip(p, n):
        for _ in range(n):
            _, p = rd_varint(m, p)
        return p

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
        hit = material = area = volume = None
        if what & HITS:
            p = skip(p, 4 if what & NUMBER else 3)
            hit, p = known(p)
            material, p = known(skip(p, 2))
            if what & AREA:
                area, p = known(p)
        p = skip(p + 1, 1)
        if what & VOLUME:
            volume, p = known(skip(p, 1))
        traces.append(Trace(end, bullet, hit, material, area, volume))
    return Shot(weapon, origin, traces, bytes(m[k:p])), p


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
                L.append(s)
            except (IndexError, ValueError, TypeError, struct.error):
                pass
        k = m.find(SELF, p)
    return L
