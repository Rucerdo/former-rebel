"""repetition.py 1 0 0 0 | 2 X Y Z: the repetition of a death (server/replay.py). 1 = the game may record it. 2 = the player has just died and there is one: it gets
the recording ready and watches until it ends. X Y Z = where the positions of their own orders count from, in thousandths of a metre.
The game keeps everything it receives, with its time, and on playing it goes through all of it from the beginning. So from what is old only the equipment stays.
While there is a repetition the death screen shows neither the countdown nor the respawn button (respawn_button.py): they come back as soon as it ends, and also if
it does not get to start."""

import collections
import struct
import sys
import time

from companion.process import B, alive, d, q, rd, write
from companion.respawn_button import manager, set_killcam

STARTS, ENDS = 6, 14  # seconds from the death: what it may take to start, and to end
OFF, PLAYS = 0, 2  # state of the replay manager (+0x30); 1 = it waits for the doubles
CLOCK = 0x75D1160  # thousandths of a second
RECORDED = 0x88  # queue of (time, message) of the manager: where it is, how many fit, first and one past the last
FROM, SPARE = 4500, 300  # thousandths of a second before the death that are shown
KEPT = 8000
EACH = 10  # things of each character
EQUIPMENT, ORDERS = 0x4CB6F08, 0x4CB7938  # virtual tables of op153 and op3
ORDER, PLACE = 0x90, 0x20  # size of an order, and where its position goes


def queue(m, read):
    """(where it is, how many fit, first, [(time, message)])"""
    at, room, first, last = struct.unpack("<QIII", read(m + RECORDED, 20))
    L = list(struct.iter_unpack("<qQ", read(at, room * 16))) if room else []
    return at, room, first, [L[(first + k) % room] for k in range((last - first) % room)] if room else []


def tidy(m, base, before, read, put):
    """from what was recorded before that time only the last things of each character stay. How many messages are left out"""
    at, room, first, L = queue(m, read)
    old = next((k for k, (t, _) in enumerate(L) if t >= before), len(L))
    things, count = [], collections.Counter()
    for k in range(old - 1, -1, -1):
        b = read(L[k][1], 0x28)
        if struct.unpack_from("<Q", b)[0] == base + EQUIPMENT and count[b[0x18:]] < EACH:
            count[b[0x18:]] += 1
            things.append(k)
    out = old - len(things)
    if not out:
        return 0
    stay = set(things)  # the messages only change places: each one is still there once, and the game lets go of it when that place is used again
    new = [L[k] for k in range(old) if k not in stay] + [L[k] for k in reversed(things)]
    b = b"".join(struct.pack("<qQ", *x) for x in new)
    if struct.unpack("<QII", read(m + RECORDED, 16)) != (at, room, first) or d_state(m, read) == PLAYS:
        return 0  # the game has moved it meanwhile
    half = min(old, room - first) * 16
    put(at + first * 16, b[:half])
    if b[half:]:
        put(at, b[half:])
    put(m + RECORDED + 12, struct.pack("<I", (first + out) % room))
    return out


def d_state(m, read):
    return struct.unpack("<I", read(m + 0x30, 4))[0]


def moves(m, base, by, read, put):
    """the player's own orders, to where they really were. How many"""
    own = bytes(x ^ 255 for x in read(m + 0xC8, 16))
    n = 0
    for _, a in queue(m, read)[3]:
        b = read(a, 0x30)
        if struct.unpack_from("<Q", b)[0] != base + ORDERS or b[0x10:0x20] != own:
            continue
        where, many = struct.unpack_from("<QI", b, 0x20)
        for k in range(many & 0x7FFFFFFF):
            p = where + k * ORDER + PLACE
            put(p, struct.pack("<3f", *(x + y for x, y in zip(struct.unpack("<3f", read(p, 12)), by))))
            n += 1
    return n


def watch(state, clock=time.time, sleep=time.sleep):
    """until it ends or it is clear that it will not start. Returns why"""
    since, asked, plays = clock(), False, False
    while clock() < since + ENDS:
        s = state()
        plays = plays or s == PLAYS
        if asked and s == OFF:
            return "ended" if plays else "respawned"
        asked = asked or s != OFF
        if not plays and clock() > since + STARTS:
            return "does not start" if asked else "not asked for"
        sleep(0.05)
    return "too long"


if __name__ == "__main__":
    M = manager()
    if sys.argv[1] == "1":
        try:
            tidy(M, B, q(q(B + CLOCK)) - KEPT, rd, write)
        finally:
            set_killcam(1)
    else:
        try:
            died = q(M + 0x110)
            if died and d(M + 0x30) == 1:
                out = tidy(M, B, died - FROM - SPARE, rd, write)
                n = moves(M, B, [int(x) / 1000 for x in sys.argv[2:5]], rd, write)
                print(f"repetition: {out} messages left out, {n} orders of their own, {len(queue(M, rd)[3])} to play", flush=True)
            print("repetition:", watch(lambda: d(M + 0x30)), flush=True)
        finally:
            if alive():
                set_killcam(0)
