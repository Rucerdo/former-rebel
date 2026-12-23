"""Switches on, in the open game, the streaming layer of one map and switches off the other map layers.
py -m companion.map_layer [UID]: without a UID it lists the layers of the level."""

import struct
import sys

from companion.process import b1, client, d, q, rd, write

FAMILY = "D0252714"  # how the names of all the map layers begin


def _text(p):
    try:
        s = rd(p, 64).split(b"\0")[0]
    except OSError:
        return None
    return s.decode() if len(s) > 3 and all(32 <= c < 127 for c in s) else None


def _level():
    level = q(client() + 0x990)
    first, count = q(level + 0x1A0), d(level + 0x1A8) & 0x7FFFFFFF
    return level, [_text(q(a)) if b1(a + 15) else _text(a) for a in (first + 16 * i for i in range(count))]


def show(uid):
    level, names = _level()
    mask = [q(level + 0x1B8), q(level + 0x1C0)]
    chosen = [i for i, n in enumerate(names) if n and n.upper().startswith(uid.upper())]
    if chosen:
        for i, n in enumerate(names):
            if n and n.upper().startswith(FAMILY):
                mask[i >> 6] &= ~(1 << (i & 63))
    for i in chosen:
        mask[i >> 6] |= 1 << (i & 63)
    write(level + 0x1B8, struct.pack("<2Q", *mask))
    print("layers on:", [names[i] for i in chosen], "mask %x %x" % tuple(mask), flush=True)


if __name__ == "__main__":
    if len(sys.argv) > 1:
        show(sys.argv[1])
    else:
        print([(i, n) for i, n in enumerate(_level()[1])])
