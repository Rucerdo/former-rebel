"""Players without the game for the tests of the room: real sessions (game_server) over pretend connections. Set the FR_ variables before importing it."""

import queue
import struct
import threading
import time

from server import bridge
from server import equipment as ER
from server import game_server as G
from server import modes, profiles, room, weapons
from server.proxy import rd_varint, varint
from server.zstd_stream import Decoder, Encoder

zz = G.zz
R = []


def log(t):
    R.append(t)


SELF = room.SELF
f3 = lambda *p: struct.pack("<3f", *p)
uid_wire, HEAD = ER.uid_wire, G.HEAD


class Conn:
    """the game: sends op2 and notes down what it receives"""

    def __init__(self):
        self.q = queue.Queue()
        self.M = []
        self.d = Decoder()
        self.e = Encoder()
        self.b = b""
        self.k = 0
        self.since = 100  # clock of the last correction: the orders count from there
        self.t = 0.02

    def settimeout(self, t):
        self.t = t

    def recv(self, n):
        try:
            return self.q.get(timeout=self.t)
        except queue.Empty:
            raise TimeoutError

    def sendall(self, d):
        self.b += self.d.feed(d)
        while self.b:
            n, p = rd_varint(self.b, 0)
            m = self.b[p : p + (n >> 1)]
            self.b = self.b[p + (n >> 1) :]
            op, q = rd_varint(m, 0)
            self.M.append((op, m[q:]))
            if op == 36:
                p = rd_varint(m, rd_varint(m, q)[1])[1]
                v, p = rd_varint(m, p)
                if m[p + 2] & 4:
                    self.since = v >> 1

    def send_to(self, *L):
        self.q.put(self.e.feed(b"".join(varint(len(m) << 1) + m for m in L)))

    def order(self, pos=(0, 0, 0), acc=b"\0"):
        self.k += 1
        self.send_to(
            b"\2"
            + zz(self.since)
            + b"\1\xff"
            + varint(2 * self.k + 1)
            + b"\0"
            + zz(100 + self.k * 20 - self.since)
            + bytes(4)
            + b"\x10\x20\x05"
            + varint(1000)
            + f3(*pos)
            + bytes(12)
            + b"\0\0\x7f"
            + acc
            + b"\x03"
        )


def put_in(title, ip, e):
    c = Conn()
    p = bridge.Bridge(None, ip, dict(title=title, selection=e))
    p.pos = (-1500.0, 2.0, -460.0)
    p.alive = True

    def run():
        profiles.use(p.profiles)
        r = G.play_session(c, log, p)
        print(title, "ends:", r)

    def beat():
        while p.alive:
            p.clock = time.time()
            time.sleep(0.2)

    t = threading.Thread(target=run, daemon=True)
    t.start()
    threading.Thread(target=beat, daemon=True).start()
    c.send_to(b"\0a")
    c.send_to(b"\0b")
    time.sleep(0.3)
    until = time.time() + 20
    while not (room._S and any(h.title == title for h in room._S.J)) and t.is_alive() and time.time() < until:  # the map is loading
        time.sleep(0.05)
    c.send_to(b"\x63")
    time.sleep(0.1)
    for _ in range(45):
        c.order()
        time.sleep(0.005)
    time.sleep(0.4)
    return c, p, t


def misread(c):
    """what the game could not read of all that this player has received, with its own UID table, and how many different messages there were"""
    from gamefiles.emulator import Emulator
    from gamefiles.wire import uid_memory

    e = Emulator()
    e.uids = []
    seen, bad = set(), []
    for o, m in list(c.M):
        if o == 26:
            e.uids += [uid_memory(u) for u in ER.uid_table(m)]
        elif o not in (2, 3, 40, 37, 401, 36) and (o, m) not in seen:
            seen.add((o, m))
            r = e.parse(o, m)
            if r[1:] != (True, 1, 0):
                bad.append((o, r[1:], m[:40].hex()))
    return bad, len(seen), len(e.uids)


def wait(what, seconds=15):
    t = time.time()
    while not what():
        assert time.time() - t < seconds, "it does not come"
        time.sleep(0.03)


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


def fires(weapon, k, bullets, origin=(1, 2, 3), left=0, opens=100):
    """a shot of an op2 as the game sends it. bullets = [(end, uid of the body it hits or None, whether in the head)]; each identifier goes whole only the first time. opens = how open the weapon is: down the sights, less than from the hip"""
    TORSO, WALL = "84B8EF74504F4CAB0000000312743AFF", "B7356D9761EDCC1500090222B19C23A1"
    known, m = [], b"\1\x0c" + varint(64 + k) + SELF + varint(7) + varint(9) + uid_wire(weapon) + b"\0\1\x0a" + bytes([k % 100]) + zz(left) + varint(
        len(bullets)
    )
    for j, (end, body, head) in enumerate(bullets):
        U = [body or WALL, HEAD if head else TORSO, TORSO] if body else [WALL, TORSO]
        new = [u for u in dict.fromkeys(U) if u not in known]
        known += new
        place = [varint(2 * known.index(u)) for u in U]
        m += (varint(6 * j) if j else b"") + varint((0x1B43 if body else 0x1901) + 0x400 * (j > 0)) + (b"" if j else f3(*origin) + varint(9)) + f3(*end)
        m += (
            varint(len(new))
            + b"".join(map(uid_wire, new))
            + bytes([j])
            + bytes(4 if body else 3)
            + place[0]
            + bytes(2)
            + b"".join(place[1:] if body else place[1:2])
        )
        m += bytes([j]) + varint(2 * opens) + (b"\1" + place[0] if body else b"")
    return m + varint(6 * len(bullets)) + bytes(3)
