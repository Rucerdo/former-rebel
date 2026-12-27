"""Match server (port 11010, Keel over TCP+TLS).
Continuous zstd stream; message = varint(len<<1|flag) + opcode + data.
  op0 game->server : session token, server token (the one of server_list op6), refresh token, ...
  op2 server->game : 16 bytes id + bool "full" (0 = connection completed, 1 = server is full). Parser 0x1401a8290."""

import json
import math
import os
import re
import struct
import time

from server import tables
from server.own_modes import FATAL
from server.proxy import rd_varint, varint
from server.zstd_stream import Decoder, Encoder

CONNECTION_ID = bytes.fromhex("00112233445566778899aabbccddeeff")

from server import (
    admin,
    attachments,
    bridge,
    cosmetics,
    devices,
    effects,
    equipment,
    loadouts,
    modes,
    mvp,
    passives,
    profiles,
    replay,
    room,
    scripts,
    shots,
    skills,
    weapons,
)
from server.announcer import Announcer, Medals, Voice
from server.bots import STREAKS, Human, mounted_weapon, op24, op437
from server.doors import Doors
from server.effects import GRENADE, KILLSTAR, M79, SAW
from server.match_state import ENDED, IN_GAME, PREPARES
from server.op_names import NAMES
from server.placement import Arrival, Placement
from server.scoreboard import ALIVE, DEAD, I_AM
from server.ultra import Ultra


def msg(op, body=b""):
    o = varint(op)
    return varint((len(o) + len(body)) << 1) + o + body  # opcode varint (0x17b9d0)


AGENT = 2  # position of the UID of the character in the op26 table (gamefiles/messages.py)
PERSONAL, AGENT_LOW = 0x5844454649414E54, 1  # UID of the character inline


def zz(v):
    return varint(v << 1 if v >= 0 else (-v << 1) - 1)


def move_ack(m, tp=None):
    """op36: confirms the movement orders of an op2. Fields: UID, last order, its clock, 0, 0, 2 of flags (correct/teleport).
    The clock has to be the exact one: the game sets its own by it, and with another it goes back and forth (it jerks)"""
    o = room.newest(m)
    if not o:
        return None
    return (
        varint(AGENT)
        + zz(o[0])
        + zz(o[1])
        + (b"\0\0" + bytes([int(tp[3]) if len(tp) > 3 else 5]) + struct.pack("<4f", *tp[:3], tp[4] if len(tp) > 4 else 0) if tp else b"\0\0\0")
    )  # 5 = correct + teleport


HEALTH = 100
LAYER = os.environ.get("FR_LAYER")  # layers of the level to switch on; without it, only those of the map (all together fill the graphics card)


def layer_of(arena):
    """the computer of the player knows which layers a map needs (companion/map_layer.py)"""
    return LAYER or modes.MAPS[arena]["uid"][:16]


OUTPUT = tuple(map(float, os.environ["FR_OUTPUT"].split())) if os.environ.get("FR_OUTPUT") else None  # without it, the original points of the map


def respawn(p):
    return varint(AGENT) + struct.pack("<4f", *p[:3], p[4] if len(p) > 4 else 0) + b"\0" * 5  # op155 phase 0: places the character (only if dead)


def op452(p):
    """load this place before being there. The number tells the old ones apart: with the highest one it always counts"""
    return varint(0xFFFFFFFF) + struct.pack("<3f", *p[:3])


def op75(i, p, heading, reason=3):
    """the first appearance of a character, at that exact place (2). Reason 3 = in a match; the game answers with the op483"""
    return varint(i) + zz(2) + bytes([reason]) + b"\0\0\0" + struct.pack("<4f", *p[:3], heading)


def op480(i, now, waits, forced):
    """the countdowns of the death screen: when they can come back and when they do it on their own. now = the clock of op334, in seconds"""
    return varint(i) + varint(now) + varint(round(waits * 1000)) + varint(round(forced * 1000))


def heal(m, health=None, h=None):
    """op3: returns the first order of an op2 as state of the server with the health set, or None if it cannot be read.
    Without this the character has health 0/100 and the game takes it for dead (agent+0x270=3). It has to be a recent order: the game goes back to where it says.
    h = time to set: the game ignores the health unless it is later than the last one it kept (0x1179f2f)"""
    r = room.read_order(m)
    if not r or len(m) <= r[3] or m[r[3]] != 0x7F:  # what they are doing comes after: it does not matter here
        return None
    try:
        _, p = rd_varint(m, 1)
        _, p = rd_varint(m, p)
        _, i = rd_varint(m, p + 1)
        _, f = rd_varint(m, i + 1)
    except IndexError:
        return None
    e = f + len(r[0]) + 24  # where its health goes
    v = zz(HEALTH if health is None else health) + m[r[3] - len(r[2]) : r[3]] + b"\x7f\0" + m[-1:]
    return varint(AGENT) + b"\0\1" + m[p : i + 1] + zz(room.first_clock(m)[1] if h is None else h) + m[f:e] + v


def op22(by, i, weapon, part, origin, pos, lost, harm, burn=False):
    """somebody hits the player: their screen shows from where (a red mark round the sight), shakes and sounds. All but the places and the health are places in the table"""
    hit = 2 | 1 << 3 | burn << 6  # it hits, it is a normal hit, and what burns comes from nowhere
    b = varint(by) + struct.pack("<3f", *origin) + bytes([hit]) + varint(weapon) + struct.pack("<3f", *pos) + varint(part) + b"\0" + varint(i)
    return b + b"\0" + zz(lost) + b"\1" + zz(3 if burn else 0) + zz(0) + struct.pack("<3f", harm, 0, 8)


def read_blow(m):
    """op195: the melee attack has reached somebody. (UID of who, whether it is the slow one, of the Hidden Blade)"""
    r = skills.Reader(m)
    r.number()
    u = skills.hexa(r.uid())
    r.floats()
    return u, r.byte() == 2


def since_correction(m):
    """clock of the last op36 that moved them, as the game says in each op2: the positions count from there"""
    v = rd_varint(m, 1)[0]
    return (v >> 1) ^ -(v & 1)


UNSAID = {7, 22, 28, 315, 524}  # messages that are sent without a note of their own: if the game cuts the match, they have to be in the log too


def confirm_ability(m, n, seen_uids):
    """op40: the client tells that an ability starts (4 inline UIDs: owner, definition x2, execution). Sending it back confirms it; otherwise it is
    undone after a few seconds. The UIDs have the same bytes as in op26, so it is enough to add the new ones to the table (size n) and use their indices.
    seen_uids: {uid: index} of the connection. Returns (op26 or None, op40, definition, execution)"""
    p = 1
    u = []
    for _ in range(4):
        q = p
        for _ in range(2):
            _, p = rd_varint(m, p)
        u.append(m[q:p])
    if len(m) != p + 8 or any(m[p:]):
        return None  # another variant: leave it alone
    fresh_ones = []
    for x in u[1:]:
        if x not in seen_uids:
            seen_uids[x] = n + len(fresh_ones)
            fresh_ones.append(x)
    return (
        b"\0" + varint(len(fresh_ones)) + b"".join(fresh_ones) if fresh_ones else None,
        varint(AGENT) + b"".join(varint(seen_uids[x]) for x in u[1:]) + b"\0" * 7,
        u[1],
        u[3],
    )


COOLDOWN = os.environ.get("FR_COOLDOWN")  # seconds between using an ability and having it again (0 = no recharge); without it, those of each one


def cooldown(defraw, n, k):
    """The charge only fills when the object is created: returns (op26, op153) with a new copy of the ability used, or None if unknown.
    equipment.abilities leaves the cooldowns: {definition: op153}. Only the instances of the object (after 2 bytes) and of the module (after the list) change.
    """
    R = profiles.cooldowns()
    lo, p = rd_varint(defraw, 0)
    hi, _ = rd_varint(defraw, p)
    b = next((bytes.fromhex(h) for d, h in R.items() if d != "ultra" and int(d[16:], 16) == lo and int(d[:16], 16) == hi), None)
    if b is None:
        return None
    _, i = rd_varint(b, 2)
    _, j = rd_varint(b, i)
    j += 15  # instance, object, 14 fixed bytes and number of modules
    if b[j - 1] != 1:
        return None
    _, k2 = rd_varint(b, j)
    per = varint(int("5844454649414E54", 16))
    return (b"\0\2" + varint(0x3000 + 2 * k) + per + varint(0x3001 + 2 * k) + per, b[:2] + varint(n) + b[i:j] + varint(n + 1) + b[k2:])


def extra_health(n):
    """op17, property 15: health above 100, in blue"""
    return b"\2\2" + varint(1 << 15) + zz(n)


REINFORCED = 8
REINFORCE = 15  # the passive of that faction in the last version


def toughness(points=200):
    """op17, property 5: stamina for sprinting (200 at most). Without it the value is 0 and the character does not go over 5 m/s (with it, 7.6)"""
    return b"\2\2" + varint(1 << 5) + zz(points)


SIDE = "6994C4B6534699A600000015C6598B9A"  # team 1 of the base game


def side(i):
    """op17, property 9: team of the character (i = its UID in the table). Without it shooting closes the game"""
    return b"\2\2" + varint(1 << 9) + varint(i)


def ultra_script():
    """definition of the Ultra this player carries, as it goes in the messages, or None"""
    u = profiles.cooldowns().get("ultra")
    return varint(int(u[16:], 16)) + varint(int(u[:16], 16)) if u else None


BLOW, HIDDEN_BLADE, REACH = 70, 140, 2.25  # damage of the melee attack, of the slow one of the Assassins, and metres it reaches
TORSO = "0000000312743AFF84B8EF74504F4CAB"
EMOJIS = "77CAF215622A9CE80002F95881685FAF"  # the emojis that everybody has, for the buttons of the death screen
NEXT = object()  # what F offers when the match is over
DEEP = 6  # metres under the lowest floor around at which somebody has fallen off the map
HEAD = "84B8EF74504F4CAB00000002FC88BF3E"  # area of the body that comes with the impact (torso = ...0312743AFF)
RESPAWNS = os.environ.get("FR_RESPAWN")  # least seconds dead; afterwards F brings you back (0 = only with F). Without it, those of the mode
TERM = float(os.environ.get("FR_TERM", "8"))  # if F is not pressed, back on their own this many seconds after dying, as in the original game
# cheats, only for a match on one's own: the launcher does not give them to a server where others can join
ENDLESS = os.environ.get("FR_ENDLESS") == "1"  # the magazine is so big that nobody gets to the end of it, and it is filled up again
LARGER = "43A2C97052209A23000004DD71A770C1"  # attribute of the game that adds bullets to the magazine
BULLETS = 900 if ENDLESS else 0  # how many. The game asks for a reload when few of those that fit are left
HARM = float(os.environ.get("FR_HARM", "1"))  # part of the damage that the player takes
HEALS = float(os.environ.get("FR_HEALS", "0"))  # part of the health that they get back with each kill
SPEED = float(os.environ.get("FR_SPEED", "1"))  # how many times faster they go
FASTER = "4F5DDEA252D943B90000077FA24C5A93"  # attribute of the game that adds to the speed: 0.25 = a quarter more
HIDES = "bc_proto_hideweapon"  # script of the game that takes the weapon out of sight, and stops the aiming
AIMING = 1  # seconds after a good shot down the sights that they are taken to be still aiming
SETTLES = 0.22  # seconds that a weapon given to somebody who is aiming takes to find its place
AMMO = float(os.environ.get("FR_AMMO", "0.7"))  # seconds between giving a weapon and setting its ammo
REGENERATES = float(os.environ.get("FR_REGENERATE", "4"))  # seconds without damage before healing starts (0 = never)


def impacts(m, counted, A, crossed=None):
    """What the bullets of an op2 hit: [(uid of the agent, shot, bullets in the body, bullets in the head)], once for each agent and shot.
    The game sends each shot several times, each time with more behind it: counted = the shots already seen. A = UIDs of the agents that can be hit.
    crossed(uid, origin, end) = whether the bullet goes through that device: when the game only says that it passes near one, the server has to find out"""
    o = []
    for s in shots.read(m):
        if s.key in counted:
            continue
        counted.add(s.key)
        hits = {}
        for L in s.bullets():
            touched = {t.hit: t for t in L if t.hit in A}
            for u in {u for t in L for u in t.volumes if u in A} - {*touched} if crossed else ():
                if crossed(u, s.origin, L[-1].end):
                    touched[u] = None
            for u, t in touched.items():
                hits.setdefault(u, [0, 0])[bool(t) and HEAD in (t.material, t.area)] += 1
        o += [(u, s, *n) for u, n in hits.items()]
    return o


def weapon_of_shot(m):
    """model of the weapon in the order of a shot: after the shooter come instance and model, as inline UIDs"""
    b = varint(AGENT_LOW) + varint(PERSONAL)
    k = m.find(b)
    if k < 0:
        return None
    try:
        k += len(b)
        for _ in range(3):
            v, k = rd_varint(m, k)
        w, k = rd_varint(m, k)
    except (IndexError, TypeError, ValueError):
        return None
    return f"{w:016X}{v:016X}"


def held_key(m):
    """op257: the object where the player holds the key, and whether they start (state 0) or stop"""
    p, U = 2, []
    for _ in range(2):
        low, p = rd_varint(m, p)
        high, p = rd_varint(m, p)
        U.append(f"{high:016X}{low:016X}")
    _, p = rd_varint(m, p)
    return U[1], rd_varint(m, p)[0] == 0


def op26(uids):
    """Adds UIDs (32 hex digits) to the table of the game"""
    return b"\0" + varint(len(uids)) + b"".join(varint(int(u[16:], 16)) + varint(int(u[:16], 16)) for u in uids)


EYES = 1.45  # the launch matrix is this high above the feet


def placing(m):
    """long op40: when a deployable ability is released the game sends a text 'SkillScriptDeployInfoDataType{...}' with the matrix and the object.
    Returns (object, position, heading) 2.2 m ahead, at the height of the feet"""
    k = m.find(b"SkillScriptDeployInfo")
    if k < 0:
        return None
    t = m[k:].decode("latin1")
    g = re.search(r", Transform = \{ ([^}]*)\}", t)
    o = re.search(r"WeaponItemTypeUID = #([0-9A-F]{32})", t)
    if not g or not o:
        return None
    f = [[float(x) for x in l.split()] for l in g[1].split(",")[:3]]
    dx, dz = f[0][2], f[2][2]
    n = (dx * dx + dz * dz) ** 0.5 or 1
    dx /= n
    dz /= n
    return o[1], (f[0][3] + 2.2 * dx, f[1][3] - EYES, f[2][3] + 2.2 * dz), math.atan2(dx, dz)


def launching(m):
    """long op40 of a grenade or of a saw: (object, spot of the hand, direction) or None"""
    k = m.find(b"SkillScriptDeployInfo")
    if k < 0:
        return None
    t = m[k:].decode("latin1")
    g = re.search(r", Transform = \{ ([^}]*)\}", t)
    o = re.search(r"WeaponItemTypeUID = #([0-9A-F]{32})", t)
    d = re.search(r"TrajectoryDirectionOnEnd = (\S+) (\S+) ([^\s,]+)", t)
    if not g or not o or not d or o[1] not in (*GRENADE, SAW):
        return None
    return o[1], [float(l.split()[3]) for l in g[1].split(",")[:3]], [float(x) for x in d.groups()]


def impact(m):
    """op385: where the projectile of an ability hits. Kind, owner, execution (inline UID), node, switch and matrix of the impact; after the matrices, the object. Returns (object, spot)"""
    p = 3
    for _ in range(5):
        _, p = rd_varint(m, p)
    p += 1
    if len(m) < p + 168:
        return None
    lo, q = rd_varint(m, p + 164)
    hi, _ = rd_varint(m, q)
    return f"{hi:016X}{lo:016X}", struct.unpack_from("<3f", m, p + 48)


def attribute_of(i, more):
    """op17: so much more of the attribute i of the table"""
    return b"\2\1\0\0\1" + varint(i) + struct.pack("<f", more)


def ammo_of(i, n):
    """op17, property 22: n in the magazine of instance i of the table (grenade ready or spent)"""
    return b"\2\2" + varint(1 << 22) + b"\1" + varint(i) + zz(0) + b"\1" + varint(i) + zz(n) + b"\0"


AEGIS = "D68B02A45F6B22DD0002F702AE7FDD86"  # player_weapon_Ultimate_TankShield
WEAPON_DROPS = "1D1DB086611309B6000323CACACCBA1B"  # player_weapon_dropped_trajectory
GRENADE_COOLDOWN = float(
    os.environ.get("FR_GRENADE_COOLDOWN", "0")
)  # seconds until the next one for everybody; 0 = as in the game: on respawning, and DedSec makes another one

STATE = int(os.environ.get("FR_STATE", "11"))  # state the match starts with: 8 = choose faction and loadout, 11 = in game


def stage(n, *t):
    """op272: state of the match (u32) and three u64 times"""
    return zz(n) + b"".join(map(zz, t or (0, 0, 0))) + b"\0"


def start_msgs(mode="domination", arena="times", team=0):
    """Messages built by gamefiles/messages.py: 26 (UID table), 147 (load map)
    and, after op99: 438 (world ready), 152 (environment), 151 (time of day)"""
    L = tables.entry_messages()
    e = {"faction": 2, "loadout": 0} | attachments.selection()
    q = dict(L)
    q[26], q[147] = equipment.entry(q[26], q[147], e, team)
    L = [(o, q[o]) for o, _ in L]
    return [
        (
            o,
            stage(STATE) if o == 272 else modes.change_table(b, mode, arena) if o == 26 else modes.icon(mode, b) if o == 267 else b,
            f"match state {STATE}" if o == 272 else f"entry op{o}",
        )
        for o, b in L
    ]


class Repeater:
    """the connection of the game, giving back what was already read"""

    def __init__(self, conn, before):
        self.c, self.before = conn, before
        self.settimeout, self.sendall = conn.settimeout, conn.sendall

    def recv(self, n):
        if self.before:
            b, self.before = self.before, b""
            return b
        return self.c.recv(n)


def greeting(conn, t=20):
    """reads the first message of the game -> (connection, ticket). It brings the tokens given by the login of its own computer (service_server_list.py)"""
    d, raw_block, b, ended = Decoder(), b"", b"", time.time() + t
    conn.settimeout(1)
    while time.time() < ended and len(raw_block) < 65536:
        try:
            x = conn.recv(65536)
        except TimeoutError:
            continue
        except OSError:
            break
        if not x:
            break
        raw_block += x
        try:
            b += d.feed(x)
            n, q = rd_varint(b, 0)
        except IndexError:
            continue
        except Exception:
            break
        if len(b) >= q + (n >> 1):
            m = re.search(rb"local-server-token-([0-9a-f]{14})", b)
            return Repeater(conn, raw_block), bridge.sheet(m[1].decode()) if m else None
    return Repeater(conn, raw_block), None


def serve(conn, log, ip="127.0.0.1"):
    """one match: conn = TLS connection of the game"""
    conn, f = greeting(conn)
    pu = bridge.wait_for(f or ip) or bridge.Bridge(ip=ip)
    if bridge.PASSWORD and not pu.conn:
        return "without helper: it did not give the password"
    if len(bridge.IN_MATCH) >= room.PLACES and pu.who not in bridge.IN_MATCH:
        pu.send_to(refused="full")
        return "server full"
    if not pu.conn:
        log("[GAME] without helper: the position of the player is unknown")
    profiles.use(pu.profiles)
    bridge.IN_MATCH[pu.who] = pu
    try:
        pu.ended = play_session(conn, log, pu)
        return pu.ended
    finally:
        profiles.use(None)
        pu.send_to(ended=str(getattr(pu, "ended", "error"))[:200])
        if bridge.IN_MATCH.get(pu.who) is pu:
            del bridge.IN_MATCH[pu.who]


def play_session(conn, log, pu):
    """one player: receives what comes from their game and sends it theirs. What is common (scores, zones, bots...) belongs to the room; touch it with its lock"""
    h = Human(title=pu.profiles.title)
    h.leaves = []
    h.pu, h.ip, h.arrives, h.outside = pu, pu.ip, time.time(), None
    S = room.enter(h, log, attachments.selection().get("faction", -1))
    try:
        return _session(conn, log, pu, h, S)
    finally:
        with S.k:
            S.leaves(h)


def _session(conn, log, pu, h, S):
    memory = pu.script
    names = [0]
    started = False
    alive = ready = False
    delay = 0
    tp = None
    dec, enc, buf, t0, joined = Decoder(), Encoder(), b"", time.time(), False
    seen_uids = {}
    pending = []
    uses = counted = 0
    uid_table = S.uid_table
    rv, pvp, scoreboard = S.rv, S.pvp, S.scoreboard
    h.send_out = lambda op, b: h.leaves.append((op, b))

    def dispatch():
        """sends whatever is in the queue, in order. Only from this thread"""
        with S.k:
            L, h.leaves = h.leaves, []
        if len(L) > room.MAX_QUEUE:
            raise OSError("too slow")
        if any(op in (32, 35) for op, _ in L) and len(NAMES) != names[0]:
            names[0] = len(NAMES)
            pu.send_to(names=dict(NAMES))  # before the game asks for them
        if L:
            quiet = [f"{op}:{b[:60].hex()}" if op in UNSAID else str(op) for op, b in L if op not in (2, 3, 26, 36, 40)]
            quiet and log("[GAME] sent " + " ".join(quiet))
            conn.settimeout(10)
            conn.sendall(b"".join(enc.feed(msg(op, b)) for op, b in L))
            conn.settimeout(0.02)  # what comes from the others has to go out even if this game sends nothing

    def send(op, body, tag=None):
        """only for this player, except the UID table, which belongs to everybody"""
        if op == 26 and h.inside:
            return S.send(op, body, tag)
        h.send_out(op, body)
        tag and log(f"[GAME] -> {tag} {msg(op, body).hex()}")

    def place(uid):
        """puts a UID (as in op26) in the table and says where"""
        i = uid_table()
        send(26, b"\0\1" + uid, "op26 what the ability runs")
        return i

    fired_ones = set()  # impacts already counted
    noise = [0]  # when a shot of the player will be heard again
    charge = h.ultra = Ultra(send, lambda: pending.insert(0, (0, ultra_script())), lambda: S.mode, lambda t: log(f"[GAME] {t}"))
    hand = [None]  # weapon in the hand
    reader = h.pos = pu
    phase = None
    gates = Doors(send, uid_table, S.arena, reader)
    store = Placement()  # hold them at the spawn while the floors load
    arrival = Arrival()

    def spawn_point():
        """Where the player appears: at the original points of the map, or at FR_OUTPUT"""
        if OUTPUT:
            return OUTPUT
        x, y, z, g = S.zones.spawn_point(h.team)
        return x, y + 0.3, z, 13, math.radians(g)  # 13 = correct + teleport + force the heading

    def sustain():
        """if they have sunk, back to their spot, looking where they looked (the game always takes the heading of the op36)"""
        nonlocal tp
        p = h.pos()
        if not tp and store.look(p):
            log(f"[GAME] sinks at the spawn ({p[1]:.1f}, ground {spot[1]:.1f}): up, time {store.tries}, {time.time() - store.t0:.1f} s")
            tp = (*spot[:3], 5, h.yaw())
        elif not tp and not store.active and store.seen:
            log(f"[GAME] walks {time.time() - store.t0:.1f} s after appearing")

    def arrives():
        """the game is told that the first appearance is over, so that it does not hold them so long every time they come back"""
        nonlocal spot
        p = h.pos()
        now = arrival.turn(pvp.stage == IN_GAME, p)
        if now == arrival.LOADS:
            send(452, op452(p), "op452 loads where they are")
        elif now == arrival.LANDS:
            spot = (p[0], p[1] + 0.3, p[2], 13, h.yaw())
            store.places(spot)
            send(75, op75(AGENT, spot, spot[4]), "op75 first appearance")

    def tick():
        """on entry the game loses the heading while it loads and stays looking at 0: it is given again unless the player has moved it"""
        nonlocal tp
        if not tp and store.active and store.near(h.pos()) and abs(h.yaw()) < 0.01 and len(spot) > 4 and abs(spot[4]) > 0.01:
            tp = spot

    def translate(arena=False):
        """new match, new round or new map: to the spawn, alive and with all their health"""
        nonlocal tp, spot, gates
        death[0] = min(death[0], time.time())
        healing(HEALTH)
        if arena:
            pu.send_to(layer=layer_of(S.arena))
            gates = Doors(send, uid_table, S.arena, reader)
        gates.close()
        tp = spot = spawn_point()
        store.places(spot)
        S.zones.arms(h.u, h.team) and enqueue(time.time() + 0.2, renew)  # each match begins with the first weapon of the mode

    h.translate = translate
    spot = spawn_point()
    h.health = HEALTH
    player_order = [None]  # last movement message (op2): their health goes in it
    player_clock = [0]  # highest time seen or sent
    moved = [None, 0]  # clock of the op36 that has just moved them, until the game counts from there, and when it was sent
    owed = [False]  # their health has changed and there was no order to say it with
    told = [None]  # number of the order their health was last said with

    def order_health(v):
        """the game only listens to the first health of each order: a second one, a moment later, waits for the next order. Otherwise whoever falls to
        two shots at once goes on playing, without anybody seeing them, until they are taken to the spawn"""
        n = room.first_clock(player_order[0])[0] if player_order[0] else None
        if n is None or n == told[0]:
            owed[0] = True
            return None
        owed[0], told[0] = False, n
        player_clock[0] += 1
        return heal(player_order[0], v, player_clock[0])

    least = lambda: float(RESPAWNS) if RESPAWNS and not S.zones.ONE_LIFE else S.zones.RESPAWN
    kit = [0]  # time at which the equipment restocked while dead is complete
    death = [0]  # time at which the player returns (0 = not dead)
    fallen = [0]
    replayed = [None]  # the death they are seeing again
    unseen = []  # [(from, to)] when their game was not recording
    dark = [0]  # since when it is not (None = it is)
    due = [0, 0]  # when their own order goes back to them, and when their recording is tidied
    menus = equipment.Choice()
    waiting = []  # time of death, what was picked in the menus of the game and pending deliveries [(time, what to do)]
    extra_j = [0]
    player_faction = [-1]

    def put_extra(n):
        extra_j[0] = n
        send(17, extra_health(n), f"op17 extra health {n}")

    def faction():
        return attachments.selection().get("faction", -1)

    hurt = [0, 0]  # time of the last damage and next healing

    def damage(n):  # a rival hits you (or your own grenade)
        if not alive or death[0] or not HARM:
            return
        n = math.ceil(S.zones.hurts(h.u, h.team, ef.brake(n)) * HARM)
        hurt[0] = time.time()
        if extra_j[0]:
            q = min(extra_j[0], n)
            n -= q
            put_extra(extra_j[0] - q)
        if not n:
            return
        h.health = max(0, h.health - n)
        by, h.hit_by = h.hit_by, None
        p = h.pos()
        if by and p and h.health:  # before the health: the game takes this off by itself, and then it is told how much is left
            j = S.scoreboard.J.get(by[0]) and S.scoreboard.sees(by[0], h)
            if j:
                up = lambda q: (q[0], q[1] + 1.2, q[2])
                send(22, op22(j["i"], AGENT, *ef.paint.put(by[1], TORSO), up(by[2]), up(p), n, n, by[3]), None)
        b = order_health(h.health)  # the health of the local player goes in its own confirmed order; op17 does not change it
        if b:
            send(3, b, f"op3 you are hit: health {h.health}")
        if not h.health:
            falls()
            return True

    repeats = lambda: pu.replays and not S.zones.ONE_LIFE

    def screen():
        """the death screen they will get: first the repetition, or straight away the countdown and the respawn button"""
        t = time.time()
        if repeats() and not death[0]:
            memory("repetition", 1, 0, 0, 0)
            due[1] = t + 60
            if dark[0] is not None:
                unseen.append((dark[0], t + 1))
                dark[0] = None
        elif replayed[0] != fallen[0] or not death[0]:
            memory("respawn_button", 0)
            if dark[0] is None:
                dark[0] = t

    def repetition():
        """their game asks for that of their death"""
        if not death[0] or replayed[0] == fallen[0] or not repeats():
            return
        killer, away = scoreboard.J.get(scoreboard.killers.get(h.u)), h.double.anchor
        try:
            L = killer and away and S.replay.doubles(h, h.i, killer["i"], fallen[0], unseen)
        except (IndexError, ValueError, struct.error) as e:
            L = log(f"[GAME] no repetition: {e!r}")
        if not L:
            return screen()
        replayed[0] = fallen[0]
        dark[0] = fallen[0] + 3  # they may leave it halfway
        for b in L:
            send(32, b, None)
        memory("repetition", 2, *(round(x * 1000) for x in away))
        log(f"[GAME] repetition of the death by {killer['title']}: {len(L)} doubles")

    def falls():  # the player has just died
        fallen[0] = time.time()
        term = max(least(), TERM, replay.LASTS if repeats() else 0)
        death[0] = fallen[0] + (term if least() else 1e9)
        h.health = 0
        pvp.falls(h.team)
        scoreboard.stage(h.u, DEAD)
        if least() and not S.zones.ONE_LIFE:
            now = round(time.time() - t0)
            send(334, varint(now), "op334 clock of the death screen")
            send(480, op480(AGENT, now, least(), term), "op480 countdown of the death screen")
        h.double.dies()
        if ready:
            repeats() or memory("respawn_button", 0)  # with a repetition, when they ask for it
            enqueue(fallen[0] + 1.2, renew)  # the game first drops the weapon you had

    edge = [0, 0, None]  # when to look again whether they have fallen off the map, how many times in a row they had, and the last place where they had not

    def off_the_map():
        """whoever jumps off the map dies: under it there is another world, and there is no way back"""
        t, p, nav = time.time(), h.pos(), S.rv.nav
        if t < edge[0] or not p or not nav:
            return
        edge[0] = t + 0.2
        if nav.under(p) < DEEP:
            edge[1:] = 0, p
            return
        edge[1] += 1
        if edge[1] < 3:  # just after a teleport the place read may still be another
            return
        log(f"[GAME] falls off the map at {[round(x) for x in p]}")
        edge[1] = 0
        if extra_j[0]:
            put_extra(0)
        b = order_health(0)
        b and send(3, b, "op3 off the map: health 0")
        h.streak = 0
        falls()
        S.zones.falls(h.u, h.team, edge[2] or spot[:3])  # what they carried stays where it can be picked up
        scoreboard.kill(h.u, h.u, hand[0] or weapons.M4)
        scoreboard.add_up(h.u, deaths=1)

    def healing(n):
        if not alive or death[0] or h.health >= HEALTH:
            return
        h.health = min(HEALTH, h.health + n)
        b = order_health(h.health)
        if b:
            send(3, b, f"op3 you heal: health {h.health}")

    if HEALS:
        h.kills = lambda: healing(round(HEALTH * HEALS))

    def posture():
        """what the body is doing, as in bot_moves.py"""
        o = player_order[0] and room.read_order(player_order[0])
        return o and skills.Reader(o[2]).number()

    def spends(n):
        """the player pays with health; it never kills them"""
        if not alive or death[0] or h.health <= 1:
            return
        h.health = max(1, h.health - n)
        b = order_health(h.health)
        if b:
            send(3, b, None)

    def tops(n, most=0):
        """n more of the health that goes on top of the usual one, up to most; None = it goes away"""
        if n is None:
            n = min(extra_j[0], REINFORCE if player_faction[0] == REINFORCED else 0)
        else:
            n = max(extra_j[0], min(most, extra_j[0] + n))
        if n != extra_j[0] and alive and not death[0]:
            put_extra(int(n))

    def clock(others=False):
        """a time for what is told about this player: in their own game or in those of the others"""
        player_clock[0] += not others
        return h.double.ms + 1 if others else player_clock[0]

    h.clock = clock
    h.counts = lambda n: send(24, op24(ef.paint.put(STREAKS)[0], n), f"op24 {n} without dying")
    h.lives = lambda: alive and not death[0]
    h.yaw = lambda: pu.look
    h.wound = damage
    h.healing = healing
    h.tops = tops
    h.spends = spends
    h.posture = posture
    h.announcer, h.medals = Announcer(send), Medals(send, uid_table)
    h.voice = Voice(lambda what: pu.send_to(voice=what))
    with S.k:
        ef = h.ef = S.effects(h, h)
        h.hidden = ef.hidden

    def recharge(script, seconds):
        """a new copy of that ability after those seconds"""
        nonlocal counted
        low, high = int(script[16:], 16), int(script[:16], 16)
        seconds = float(COOLDOWN) if COOLDOWN else seconds
        pending.append((time.time() + seconds, varint(low) + varint(high)))
        pending.sort()
        if seconds and effects.DEF.get(script) in devices.COUNTED:
            counted += 1
            send(15, devices.op15(AGENT, counted, ef.paint.put(script)[0], seconds), f"op15 the ability is back in {seconds:g} s")

    def jump(p, yaw):
        """the Apple of Eden takes them there"""
        nonlocal tp
        store.drop()
        tp = (p[0], p[1] + 0.1, p[2], 13, yaw)

    def sidearm(on):
        """the pistol of the Flash Shield, and afterwards the weapons of before"""
        e = attachments.selection()
        t = time.time()
        if on:
            i = carry_to(lambda k: k.weapon(skills.SIDEARM, 2, []))()
            enqueue(t + AMMO, lambda: send(437, op437(AGENT, i, 30, 0), "op437 ammo of the shield"))
        elif h.lives():
            u, sec = attachments.weapons_of(e["loadout"])
            enqueue(t + 0.1, lambda: give_weapon(e, sec, 2))
            enqueue(t + AMMO + 0.2, lambda: give_weapon(e, player_weapon[0] or u, 0))

    ef.recharge, ef.jump, ef.sidearm = recharge, jump, sidearm
    passive = passives.Own(ef.paint, send, scripts.new_name)
    index = lambda u: 0 if u == b"\0\0" else AGENT if u == skills.SELF else ef.paint.put(u)[0]

    def throws(m):
        """what the player has just thrown: it is confirmed and its effect begins where it lands"""
        for t in skills.throws(m):
            what = ef.thrown(t)
            lobbed = None if what else ef.lobbed(t)
            if what or lobbed:
                log(f"[GAME] thrown: {what or lobbed}, lands at {[round(x, 1) for x in t['at']]} in {t['flight']:.1f} s")
                send(547, skills.op547(t, index), "op547 confirms the throw")
            if what:
                send(17, ammo_of(index(t["item"]), 0), "op17 ability spent")

    star_shot = [None]

    def follows(m):
        """what the script of an ability says while it runs"""
        if m[:2] == b"\xc6\3":  # op454: the trigger of the Purifier or of the one of the AEGIS
            weapon, on = skills.read_fire(m)
            if skills.hexa(weapon) == AEGIS:
                on and ef.shotgun()
            else:
                ef.fire(on)
        elif m[:2] == b"\xe6\2":  # op358: a part of it ends
            ef.flashes(*skills.finished(m))
        elif m[:2] == b"\xef\2":  # op367: what it leaves on the map
            u = skills.read_object(m)
            if not any(e.paint.asked(h, *u) for e in S.E):
                log(f"[GAME] nobody asked for the object of the node {u[1]}")
        else:  # op390: whom they aim at with the Hijack or the Apple of Eden
            t = skills.read_targets(m)
            good = ef.aims(t, S.ap)
            log(f"[GAME] aims at {len(t['who'])}: {len(good)} good")
            send(390, skills.op390(AGENT, index(t["run"]), t, good, index), "op390 good targets")
            if t["node"] == skills.HIJACK:
                recharge(effects.EQUIP["hijack"], effects.COOLDOWN["hijack"] if good else effects.MISSED)

    def blow(u, d, what, weapon=None, at=None):
        device = ef.touches(u, d, S.ap, at and weapon and (ef.paint.put(weapon)[0], at), what == "melee", weapon == KILLSTAR)
        device == 2 and charge.add("SkillDestroyed")
        if not device:
            rv.yours(u, d, weapon, what == "head", who=h, melee=what == "melee")

    player_weapon = [None, 0, None, []]  # the one picked up from the ground; time and message of its ammo; its attachments

    def carries(weapon):
        """attachments of the player's weapon: those of the picked up one or those of the loadout"""
        if weapon and weapon == player_weapon[0]:
            return player_weapon[3]
        try:
            return attachments.fitted(weapon, attachments.selection().get("loadout"))
        except IndexError:
            return []

    magazines = {}  # model of each weapon given -> its index in the table, what fits in it and its reserve

    def refill(m):
        """the cheat of the endless magazine: full again when half of it is gone, so that the game never gets to ask for a reload"""
        for s in shots.read(m):
            i, clip, reserve = magazines.get(s.weapon, (0, 0, 0))
            if clip and s.left <= clip // 2 and s.key not in fired_ones:
                send(437, op437(AGENT, i, clip, reserve), f"op437 {weapons.title(s.weapon)}, full again")

    def pick_up():
        """swaps the primary weapon for the one at the feet; the one you had stays on the ground"""
        u = ef.pick_up()
        p = h.pos()
        if not u:
            return
        u, P = u
        old_one = player_weapon[0]
        if not S.zones.DROPS or S.zones.claws(h.u, h.team):
            return
        if not old_one:
            try:
                old_one = attachments.weapons_of(attachments.selection()["loadout"])[0]
            except (KeyError, IndexError):
                old_one = weapons.M4
        pv = carries(old_one)
        i = uid_table()
        n = [0]

        def instance():
            n[0] += 1
            return f"{PERSONAL:016X}{(int(time.time() * 1000) % 0x7fffffff << 16) + 0x300000000 + i + n[0]:016X}"

        a, b = mounted_weapon(AGENT, i, u, P, instance)
        send(26, a, "op26 weapon picked up")
        send(153, b, f"op153 you pick up {weapons.title(u)} with {len(P)} attachments")
        magazines[u] = i + 1, attachments.clip(u, P) + BULLETS, 3 * attachments.clip(u, P)
        player_weapon[:] = [u, time.time() + 1.6, op437(AGENT, *magazines[u]), P]
        if p:
            ef.drop(old_one, p, pv)

    def enqueue(t, f):
        waiting[:] = sorted([x for x in waiting if x[1] is not f] + [(t, f)], key=lambda x: x[0])

    given = [None, 0]  # last delivery (to know what the launcher changed) and when it was checked
    spawned = [0]

    def instance():
        spawned[0] += 1
        return f"{PERSONAL:016X}{(int(time.time() * 1000) % 0x7fffffff << 16) + 0x500000000 + (spawned[0] & 0xffff):016X}"

    def carry_to(what, *a):
        def f():
            k = equipment.Kit(AGENT, uid_table(), instance)
            i = what(k, *a)
            send(26, k.op26(), "op26 team")
            for b in k.L:
                send(153, b, "op153 team")
            return i

        return f

    sights = [0]  # when their last good shot was, if it was down the sights
    hidden = [0, None]  # until when the new weapon is out of sight, and the script that hides it

    def shows():
        """the weapon is seen again. Two of those scripts at once would leave them without aiming until they die"""
        r, hidden[1] = hidden[1], None
        r and ef.paint.stops(r)

    def settles():
        """a weapon that arrives while they aim stays stuck to their face: it finds its place out of sight, and then they aim again"""
        shows()
        p = h.lives() and h.pos()
        if p:
            hidden[:] = time.time() + SETTLES, ef.paint(HIDES, p)  # started without a place, that script does nothing

    kept = [None, 0, []]  # the next weapon of the mode, already in their game but out of sight: which, its index and its attachments

    def keep():
        """the game takes a moment to put a weapon together, with the hands empty meanwhile: the next one goes ahead.
        Not the pistols: taken out from there, the game puts them away again and they have no bullets"""
        u = h.lives() and S.zones.arms_next(h.u)
        if u and u != kept[0] and weapons.sheet(u)["group"] != "Pistol":
            P = attachments.fitted(u, attachments.selection()["loadout"], attachments.selection())
            kept[:] = u, carry_to(lambda k: k.weapon(u, equipment.SPARE, P, 8))(), P

    def give_weapon(e, u, slot_index):
        P = attachments.fitted(u, e["loadout"], e)
        ready_made = kept[0] == u and kept[2] == P
        if ready_made:
            i = kept[1]
            send(153, equipment.taken_out(AGENT, i, slot_index, P), "op153 team, the one kept")
        else:
            i = carry_to(lambda k: k.weapon(u, slot_index, P))()
        kept[0] = None
        if time.time() < sights[0] + AIMING:
            enqueue(time.time() + 0.03, settles)  # not together: the game would take it for the change that ends the script
        bullets = (0, 0) if S.zones.claws(h.u, h.team) else (attachments.clip(u, P) + BULLETS, attachments.reserve(u, P))
        magazines[u] = i, *bullets
        waiting.append((time.time() + (0 if ready_made else AMMO), lambda: send(437, op437(AGENT, i, *bullets), "op437 ammo")))
        waiting.sort(key=lambda x: x[0])

    def armed():
        """the weapon of the mode, in the place where the game carries that kind"""
        u = S.zones.arms(h.u, h.team)
        if u:
            give_weapon(attachments.selection(), u, 2 if weapons.sheet(u)["group"] == "Pistol" else 0)
            enqueue(time.time() + 2 * AMMO, keep)

    h.rearms = lambda: h.lives() and ready and enqueue(time.time() + 0.1, armed)

    def refit():
        """everything they carry again, in the turn of their own session: the choice that is read is that of whoever runs it"""
        e = menus.apply()[1]
        deliver(e | {"loadout": None}, e)

    def becomes(appears=False):
        """they have changed sides: what they carry, and where they are if they are alive"""
        if ready and not (death[0] and S.zones.claws(h.u, h.team)):  # if they have just fallen, their equipment is already on its way
            enqueue(time.time(), refit)
        appears and h.lives() and translate()

    h.becomes = becomes

    def dress():
        """skins and outfit changed in the launcher during the match: applied at once. The rest waits until you die"""
        given[1] = time.time() + 1
        a, e = given[0], attachments.selection()
        if not a or a == e or death[0] or waiting or S.zones.arms(h.u, h.team):
            return
        n = a | {k: e.get(k) or {} for k in ("skins", "outfits")}
        if equipment.clothes(n) != equipment.clothes(a):
            waiting.append((time.time(), carry_to(lambda k: k.place(equipment.clothes(n), 0, 0, 2))))
            log("[GAME] new outfit")
        try:
            L = list(zip(attachments.weapons_of(n["loadout"]), (0, 2)))
        except IndexError:
            L = []
        for u, slot_index in L:
            if cosmetics.skin(n, u) != cosmetics.skin(a, u) and not (player_weapon[0] and not slot_index):
                waiting.append((time.time() + slot_index / 2, lambda u=u, slot_index=slot_index: give_weapon(n, u, slot_index)))
                log(f"[GAME] new skin on {weapons.title(u)}")
        waiting.sort(key=lambda x: x[0])
        given[0] = json.loads(json.dumps(n))

    def deliver(before, e, everything=False):
        """The chosen equipment, over the network: secondary and primary with their ammo and, if they change, abilities, grenade, faction and outfit"""
        fac = everything or any(before.get(k) != e.get(k) for k in ("faction", "character"))
        ability_id = fac or before.get("ability") != e.get("ability")
        if fac:
            memory("faction", e["faction"], min(e.get("ability", 0), 1))
            player_faction[0] = h.faction = e["faction"]
        given[0] = json.loads(json.dumps(e))
        weapon = lambda u, slot_index: give_weapon(e, u, slot_index)

        def rest():
            nonlocal grenade
            passive.wear(h.faction, AGENT)
            if not S.zones.ABILITIES:
                return
            g = carry_to(equipment.abilities, e)()
            pending.clear()
            charge.delivered(bool(fac))
            if g and S.zones.claws(h.u, h.team):
                grenade = [0, 0]
                send(17, ammo_of(g, 0), "op17 no grenades")
            elif g:
                grenade = [g, 0]
                send(17, ammo_of(g, 1), "op17 grenade ready")

        t = time.time()
        u, sec = attachments.weapons_of(e["loadout"])
        player_weapon[:] = [None, 0, None, []]
        kept[0] = None
        empty = S.zones.claws(h.u, h.team)
        both = [(t, lambda: weapon(sec, 2)), (t + AMMO + 0.1, lambda: weapon(u, 0))]
        if empty:  # the pistol in the hand
            both = [(t, lambda: weapon(u, 0)), (t + AMMO + 0.1, lambda: weapon(sec, 2))]
        waiting[:] = [x for x in waiting if x[1] is tick] + [(t + 0.5, screen)]
        waiting.extend([(t, armed)] if S.zones.arms(h.u, h.team) and not empty else both)
        if ability_id or before.get("loadout") != e["loadout"]:
            waiting.append((t + 2 * AMMO + 0.3, rest))
        elif grenade[0] and S.zones.claws(h.u, h.team):
            send(17, ammo_of(grenade[0], 0), "op17 no grenades")
            grenade[:] = [0, 0]
        elif grenade[0]:
            grenade[1] = 0
            send(17, ammo_of(grenade[0], 1), "op17 grenade restocked")
        if fac and equipment.clothes(e):
            waiting.append((t + 0.05, carry_to(lambda k: k.place(equipment.clothes(e), 0, 0, 2))))
        waiting.sort(key=lambda x: x[0])
        kit[0] = waiting[-1][0] + 0.1
        log(f"[GAME] equipment: {e}" + (" with faction" if fac else " with abilities" if ability_id else ""))

    def back():
        """respawns with what was picked in the menus while dead"""
        nonlocal spot, alive, delay, tp
        death[0] = 0
        spot = spawn_point()
        store.drop()  # the spot before no longer counts, and this one not until they are placed on it
        tp = None
        send(155, respawn(spot), "op155 respawn")
        alive = False
        hand[0] = None
        h.double.take_off()
        repeats() and enqueue(time.time() + 0.3, screen)
        S.zones.arms_next(h.u) and enqueue(time.time() + 2 * AMMO, keep)
        delay = 1
        if menus.fresh or menus.edited or given[0] and given[0] != attachments.selection():
            renew()

    def swap(e):
        """to the other team: appears again at its spawn"""
        if S.zones.RULES:
            return
        h.team = scoreboard.J[h.u]["team"] = e
        scoreboard.send_to(h.u)
        S.share_out()
        back()
        memory("team", e)
        log(f"[ROOM] {h.title} moves to team {e}")

    h.swap = swap

    def renew():
        """the equipment is restocked while you are dead (on falling and with every pick of the menu): you respawn with it in hand"""
        if ready:
            ed = menus.edited
            menus.edited = False
            before, e = menus.apply()
            before = given[0] or before
            deliver(before | {"loadout": None} if ed else before, e)

    def strikes(m):
        """the player's melee attack"""
        u, slow = read_blow(m)
        L = rv.targets(h.team) | ef.targets(S.ap, h.team)
        p, t = h.pos(), time.time()
        if u not in L or not h.lives() or not p or t < struck[0]:
            return
        struck[0] = t + 0.4
        q = next((b.pos for b in rv.L if b.u == u), None) or next((b.pos() for b in S.H if b.u == u), None)
        if q and math.dist(p, q) > REACH + 2:  # both have moved since: the game of each one sees the other a little late
            return
        log(f"[GAME] blow to {u}")
        blow(u, HIDDEN_BLADE if slow else FATAL if S.zones.claws(h.u, h.team) else BLOW, "melee", hand[0])

    struck = [0]

    def show_own():
        """the sheets of the own loadouts and which one is equipped, for the C menu"""
        for n, e in enumerate(loadouts.fetch()):
            U, f = loadouts.sheet(e, uid_table())
            send(26, op26(U), "op26 own loadout")
            send(190, loadouts.message(loadouts.SHEET, n=n, own=True, sheet=f), f"op190 own loadout {n}")
        n = attachments.selection().get("loadout", 0)
        if n >= loadouts.BASE:
            send(26, op26([loadouts.uid(n - loadouts.BASE)]), "op26 team")
            send(190, loadouts.message(loadouts.MARK, uid_table() - 1, own=True), "op190 equipped")

    banner = [None]
    grenade = [0, 0]  # index of the instance in the table and time to restock it
    conn.settimeout(0.02)

    def turn():
        """what is due even if the game sends nothing"""
        nonlocal phase, uses
        if hidden[1] and time.time() >= hidden[0]:
            shows()
        if waiting and time.time() >= waiting[0][0] and not room.reserved():
            waiting.pop(0)[1]()
        n = NEXT if pvp.can_skip() else weapons.title(ef.near[2]) if alive and ef.near and not S.zones.claws(h.u, h.team) else None
        if n != banner[0]:  # time left until F works
            banner[0] = n
            pu.send_to(next_match=1) if n == NEXT else pu.send_to(near=n or "")
        if alive:
            if not room.reserved():
                ef.turn()
            if player_weapon[1] and time.time() > player_weapon[1]:
                player_weapon[1] = 0
                send(437, player_weapon[2], "op437 ammo of the weapon picked up")
            if REGENERATES and h.health < HEALTH and time.time() - hurt[0] > REGENERATES and time.time() >= hurt[1] and not (ef.star or ef.festers()):
                hurt[1] = time.time() + 0.2
                healing(6)
            if REGENERATES and h.health >= HEALTH and extra_j[0] < REINFORCE and player_faction[0] == REINFORCED and time.time() - hurt[0] > REGENERATES + 2:
                put_extra(REINFORCE)
            if pvp.stage != phase:
                phase = pvp.stage
                for x in (0.5, 3):
                    waiting.append((time.time() + x, screen))  # the game puts it back when the phase changes
                waiting.sort(key=lambda x: x[0])
            if phase == IN_GAME:
                gates.open_it()
            elif phase == PREPARES:
                gates.shut_it()
            if time.time() > given[1]:
                dress()
            if time.time() > due[1] and repeats() and dark[0] is None and not death[0]:
                screen()
        if started and pu.orders:
            for l in [pu.orders.popleft() for _ in range(len(pu.orders))]:
                handle(l)
        if grenade[1] and time.time() > grenade[1]:
            grenade[1] = 0
            send(17, ammo_of(grenade[0], 1), "op17 grenade restocked")
        if alive and store.active:
            sustain()
        if alive and not tp and not death[0] and pvp.stage < ENDED and (store.seen or not store.active):
            arrives()
        if alive and not tp and not death[0] and not store.active and pvp.stage < ENDED:
            off_the_map()
        if pending and time.time() >= pending[0][0] and not pu.orders:
            r = cooldown(pending.pop(0)[1], uid_table(), uses)
            uses += 1
            if r:
                send(26, r[0], "op26 cooldown")
                send(153, r[1], "op153 recharge ability")
        if death[0] and time.time() >= max(death[0], kit[0]):
            back()  # to its spawn; the op3 of receive() gives the health once its orders carry the new position
        own = tables.abilities().get(str(player_faction[0]))
        holds = bool(own) and hand[0] == own["ultra"]["object"]
        if S.zones.claws(h.u, h.team):
            charge.zero()  # the infected have no Ultra
        charge.turn(h.lives() and pvp.stage == IN_GAME and S.zones.ABILITIES, S.zones.Z, h.pos(), h.team, holds, S.zones.doing(h.u))

    def handle(l):
        """one order (admin window, companion, tests)"""
        nonlocal tp, spot, grenade
        a = l.split()
        if not a:
            return
        if a[0] == "tp":
            store.drop()
            tp = tuple(map(float, a[1:6]))  # tp x y z [flags, 5 by default; 13 forces the heading] [heading in radians]
        elif a[0] == "health":
            if player_order[0] and alive:
                h.health = v = int(a[1])
                b = order_health(v)
                b and send(3, b, f"op3 health of the player {v}")
                death[0] or v or falls()
        elif a[0] == "match_state":
            pvp.begins()  # start from zero
        elif a[0] == "script":  # script NAME [OBJECT] [rivals]: tests with the scripts of the game (data/scripts.json)
            p = h.pos()
            o = next((x for x in a if len(x) == 32 and x.isalnum() and x.isupper()), None)
            if a[-1] == "rivals":
                [ef.paint(a[1], b.pos, b.i, o) for b in ef.enemies(p or (0, 0, 0), 1e6)]
            elif p:
                g = h.yaw()
                ef.paint(a[1], (p[0] + 7 * math.sin(g), p[1], p[2] + 7 * math.cos(g)), None, o)
        elif a[0] == "limit":
            pvp.limit = int(a[1])
            S.send(277, zz(pvp.limit), f"op277 limit {pvp.limit}")  # points to win
        elif a[0] == "begin":
            tp = spot = spawn_point()
            store.places(spot)
        elif a[0] == "pick_up":  # they have pressed F
            pvp.skip() or pick_up()
        elif a[0] == "equip":  # all the equipment of choice.json, now
            if alive:
                menus.fresh.clear()
                deliver({}, menus.apply()[1], True)
        elif a[0] == "dead":  # test: stay dead N seconds
            if death[0]:
                death[0] = time.time() + float(a[1])
        elif a[0] == "killer":  # test: you kill the nearest rival
            b = next(iter(ef.enemies(h.pos(), 999)), None) if h.pos() else None
            b and rv.yours(b.u, 500, S.zones.arms(h.u, h.team), who=h)
        elif a[0] == "drop":
            h.pos() and ef.drop(a[1], h.pos(), attachments.official(a[1]))  # drop UID: a weapon at your feet
        elif a[0] == "grenade":
            grenade = [int(a[1]), 0]
            send(17, ammo_of(grenade[0], 1), "op17 grenade ready")  # just delivered
        elif a[0] == "random":  # random 1: another map in each match; 0: the same one
            admin.SURPRISES = a[1:] == ["1"]
        elif a[0] == "mode":  # mode MODE MAP
            if len(a) != 3 or not modes.fits(a[1], a[2]):
                log(f"[GAME] unknown mode: {l}")
                return
            S.change(a[1], a[2])
        elif a[0] == "zone":
            S.zones.new_one(tuple(map(float, a[1:4])))  # zone X Y Z: new capture point
        elif a[0] == "zones":
            S.zones.outside()  # remove the zones
        elif a[0] == "kill":
            pvp.point(int(a[1]))  # kill TEAM: one point for that team
        elif a[0] == "ultra":
            charge.points = float(a[1])  # ultra POINTS: goes on from there
        elif a[0].isdigit():  # loose message: only to this game
            b = bytes.fromhex(a[1] if len(a) > 1 else "")
            send(int(a[0]), b, f"op{a[0]} INJECTED")
            if a[0] == "26":
                try:
                    os.remove(room.RESERVE)
                except OSError:
                    pass
            pvp.manual(int(a[0]), b)
        else:
            log(f"[GAME] unknown order: {l}")

    def receive(m):
        """one message of the game"""
        nonlocal joined, started, alive, ready, delay, tp
        if m and m[0] == 0 and not joined:  # only the request to enter; later op0 is match traffic
            joined = True
            send(2, CONNECTION_ID + b"\0", "op2 connection accepted")
        elif m and m[0] == 0 and not started:  # second op0: the game already listens to match messages
            started = True
            pu.orders.clear()
            pu.send_to(begins=1)  # leftover orders: they would cut the connection (DELTA-04)
            for o, b, t in start_msgs(S.mode, S.arena, S.scoreboard.side(h.team, h)):
                if o == 147:
                    b = b[:144] + I_AM + b[144 + 38 :]  # your account identity (entry_messages.json carries a 36-letter one)
                if o == 26 and not S.n:
                    S.n = rd_varint(b, 1)[0]
                    S.note_count()  # the table of the entry: equally long for everybody
                if o in (26, 147):
                    send(o, b, f"op{o} {t}")
        elif started and m and m[0] == 2:  # movement orders: without confirmation the game stops at 300
            drawn = room.read_weapon(m)
            if drawn and drawn != hand[0]:
                ef.draws(drawn)
            hand[0] = drawn or hand[0]
            throws(m)
            if ef.star:
                fired = room.read_shot(m)
                if fired and fired[0] == KILLSTAR and fired[3] != star_shot[0]:
                    star_shot[0] = fired[3]
                    ef.fires_star()
            if time.time() > noise[0] and room.read_shot(m) and h.pos():
                noise[0] = time.time() + 0.5
                rv.heard(h.team, h.pos())
                con = weapon_of_shot(m)
                passives.silenced(con, carries(con)) or S.minimap.shot(h.u)
            ENDLESS and refill(m)
            for u, s, body, head in impacts(m, fired_ones, rv.targets(h.team) | ef.targets(S.ap, h.team), lambda u, a, b: ef.crossed(u, S.ap, a, b)):
                if head and rv.passives.helmet(u):
                    body, head = body + head, 0
                con = s.weapon
                sights[0] = time.time() if s.aimed() else 0
                q = reader() if reader else None
                p = next((b.pos for b in rv.L if b.u == u), None) or next((b.pos() for b in S.H if b.u == u), None)
                d = math.dist(p, q) if p and q else 0
                if h.faction == passives.CLEANERS:
                    d /= passives.SHORTER
                n = effects.STAR[0] if con == KILLSTAR else sum(k * attachments.damage(con, carries(con), d, x) for k, x in ((body, False), (head, True)))
                blow(u, n, "head" if head > body else "body", con, s.end)  # the pellets of a shotgun, all in one blow
                rv.passives.lights(h, u, con)
            while shots.UNREAD:
                log(f"[GAME] a shot could not be read: {shots.UNREAD.pop().hex()}")
            t = menus.faction(m)
            if t:
                log(f"[GAME] menu: {t}")
            if t and death[0]:
                if least():
                    death[0] = max(death[0], time.time() + TERM)
                enqueue(max(time.time(), fallen[0] + 1.2), renew)
            if moved[0] is not None and (since_correction(m) == moved[0] or time.time() - moved[1] > 1):
                moved[0] = None
            readable = moved[0] is None and heal(m)
            if readable:
                player_order[0] = m
                player_clock[0] = max(player_clock[0], room.first_clock(m)[1])
                b = order_health(h.health) if owed[0] and alive else None
                if b:
                    send(3, b, f"op3 health {h.health}")
                elif repeats() and alive and not death[0] and not tp and time.time() > due[0]:  # what their game has not received, it cannot repeat
                    due[0] = time.time() + replay.PACE
                    b = order_health(h.health)
                    b and send(3, b, None)
            h.inside and h.double.move_it(m, carries)
            a = move_ack(m, tp)
            if a:
                send(36, a, f"op36 TP {tp}" if tp else "op36 ack")
                if tp:
                    player_order[0] = None  # its position counts from the spot before
                    moved[:] = room.newest(m)[1], time.time()
                tp = None
            if not alive:
                delay += 1
            h3 = order_health(HEALTH) if readable and not alive and delay > (3 if ready else 30) else None  # on entering, once it has settled
            if h3:
                alive = True
                tp = spot
                store.places(spot)
                send(3, h3, f"op3 health {HEALTH}")
                pu.send_to(inside=1)
                send(17, toughness(), "op17 sprint stamina 200")
                h.health = HEALTH
                player_weapon[:] = [None, 0, None, []]
                player_faction[0] = h.faction = faction()
                put_extra(REINFORCE if player_faction[0] == REINFORCED else 0)
                S.appears(h, spot, spot[4] if len(spot) > 4 else 0, attachments.selection())
                scoreboard.stage(h.u, ALIVE)
                if not ready:
                    show_own()
                    passive.wear(h.faction, AGENT)
                    ENDLESS and send(17, attribute_of(ef.paint.put(LARGER)[0], BULLETS), f"op17 {BULLETS} bullets more")
                    SPEED > 1 and send(17, attribute_of(ef.paint.put(FASTER)[0], SPEED - 1), f"op17 speed x{SPEED:g}")
                    send(513, varint(AGENT) + varint(ef.paint.put(EMOJIS)[0]), "op513 emojis for the death screen")
                    i = uid_table()
                    send(26, op26([SIDE]), "op26 side")
                    send(17, side(i), "op17 side")
                    waiting.extend((time.time() + x, tick) for x in (1, 2.5, 5, 8, 11))
                    waiting.sort(key=lambda x: x[0])
                    ready = True
                    os.environ.get("FR_PREPARE", "1") == "1" and pu.send_to(prepare=spot[:3], layer=layer_of(S.arena))
        elif started and m[0] == 40 and os.environ.get("FR_CONFIRM", "1") == "1":  # ability: confirm it
            k = confirm_ability(m, uid_table(), seen_uids)
            if k and k[0]:
                send(26, k[0], "op26 ability")  # now: what comes next may add names of its own, and these would no longer be where they were said to be
            col = placing(m)
            begun = None if k else skills.read_start(m)
            if k and ef:  # index of the execution, to be able to end it (op37)
                q = 0
                for _ in range(4):
                    x, q = rd_varint(k[1], q)
                ef.latest = (AGENT, x)
            p = 1
            U = []
            for _ in range(3):
                lo, p = rd_varint(m, p)
                hi, p = rd_varint(m, p)
                U.append(f"{hi:016X}{lo:016X}")
            falling = U[1] == WEAPON_DROPS and re.search(rb"WeaponItemTypeUID = #([0-9A-F]{32})", m)  # on death the game asks to drop the weapon
            if falling and h.pos():
                S.zones.DROPS and not S.zones.claws(h.u, h.team) and ef.drop(falling[1].decode(), h.pos(), carries(falling[1].decode()))
                col = None
            shot = launching(m)
            saw = shot and shot[0] == SAW
            if saw:
                ef.saw(*shot[1:])
                shot = col = None
                begun and ef.paint.goes_on("a saw", begun)  # everybody sees it
            if shot:
                ef.grenade_path(begun and begun[2])
                ef.launch(*shot, begun and begun[2])
                again = GRENADE_COOLDOWN or h.faction == passives.DEDSEC and passives.PRINTS
                grenade[1] = again and time.time() + again
                send(17, ammo_of(grenade[0], 0), "op17 grenade spent")
                col = None
            if col and col[0] == M79:
                ef.shoot([col[1][0], col[1][1] + EYES, col[1][2]])
                col = None
                begun and ef.paint.goes_on("a grenade of the M79", begun)
            refused = k and U[1] in effects.DEF and (time.time() < ef.locked or not S.zones.ABILITIES)
            what = "saw" if saw else "grenade" if shot else ef.field(begun) if begun else None
            if k and not (saw or shot or refused):
                what = next((q for q in map(ef.use, dict.fromkeys(U[1:])) if q), None)  # second and third: definition and its parent
            log(f"[GAME] ability {U[1]} {U[2] if U[2] != U[1] else ''}: {what or 'no known effect'}")
            if col and not what:
                log(f"[GAME] deployable object without a known sheet: {col}")
            if not k and ultra_script() in [varint(int(d[16:], 16)) + varint(int(d[:16], 16)) for d in U[1:]]:
                charge.used()  # the Ultras that place something only send the long op40
            if k:
                if refused:
                    send(37, b"\2" + varint(AGENT) + varint(ef.latest[1]) + b"\0", "op37 no abilities for now")
                    return
                send(40, k[1], "op40 confirms ability")
                if k[2] == ultra_script():
                    charge.used()
                    charge.runs(U[1], k[3], place)
                elif what == "m79" or not what:
                    recharge(U[1], effects.COOLDOWN.get(what, 20))  # the others, when they end (effects.py)
        elif started and m[:2] == b"\x81\3" and ef:
            r = impact(m)
            if r:
                log(f"[GAME] impact of {r[0]} at {[round(x, 1) for x in r[1]]}")
                ef.impact(r[0], list(r[1]))
        elif started and m[:2] == b"\xe3\3":  # op483: how their first appearance goes
            if arrival.says(m[-1] >> 1):
                log("[GAME] has arrived")
                send(300, varint(AGENT), "op300 nothing else to load")
        elif started and m[:2] in (b"\x86\3", b"\xc6\3", b"\xe6\2", b"\xef\2"):
            try:
                follows(m)
            except (ValueError, IndexError, TypeError, struct.error) as e:
                log(f"[GAME] cannot read what the ability says: {e!r}")
        elif started and m[:2] == b"\xc3\1":  # op195: a melee attack
            strikes(m)
        elif started and m[:2] == b"\xec\3":  # op492: at the end, an emoji for somebody of the team
            S.show.gives(h.u, *mvp.read_vote(m))
        elif started and m[:2] == b"\xdc\3":  # op476: the emoji with which they answer to their death
            scoreboard.reacts(h.u, *skills.read_reaction(m))
        elif started and m[:2] == b"\xa8\4":  # op552: the repetition of their death
            enqueue(time.time() + 0.1, repetition)  # the kill may not have been noted down yet
        elif started and m[:2] == b"\x81\2":  # op257: they start or stop holding the key at an object
            u, on = held_key(m)
            S.zones.holds(h.u, u, on)
        elif started and m[:2] == b"\x9b\1":  # op155: the dead player asks to respawn (F)
            if alive and not death[0]:
                if S.zones.ONE_LIFE and pvp.stage == IN_GAME:
                    falls()
                else:
                    pvp.falls(h.team)
            if death[0] and time.time() < max(fallen[0] + least(), kit[0]):
                death[0] = fallen[0] + least()  # not yet: as soon as possible
            else:
                back()
        elif started and m[:2] == b"\xbe\1":  # op190: loadout picked in the menu of the game
            q = loadouts.read_request(m)
            if death[0] and least():
                death[0] = max(death[0], time.time() + TERM)  # in the menu: do not respawn halfway
            if q and q["kind"] in (loadouts.PUTS, loadouts.REMOVES):  # editing an own loadout: the menu waits for the confirmation
                R = loadouts.edit(q)
                log(f"[GAME] menu: edits {q['n']} cell {q['cell']}: {R}")
                for t, c, u in R or ():
                    send(26, op26([u]), "op26 object of the menu")
                    send(190, loadouts.message(t, n=q["n"], cell=c, i_object=uid_table() - 1, own=True), "op190 confirms")
                if R and q["n"] + loadouts.BASE == attachments.selection().get("loadout") and "loadout" not in menus.fresh:
                    menus.fresh["loadout"] = q["n"] + loadouts.BASE
                menus.edited = menus.edited or bool(R)
                if R and death[0]:
                    enqueue(max(time.time() + 1, fallen[0] + 1.2), renew)
                return
            t = menus.loadout(m)
            log(f"[GAME] menu: {t or 'default loadout'} {equipment.loadout(m)}")
            if t and death[0]:
                enqueue(max(time.time(), fallen[0] + 1.2), renew)
        elif m and m[0] == 99:  # the game has finished loading the map
            for o, b, t in start_msgs(S.mode, S.arena, S.scoreboard.side(h.team, h)):
                if o not in (26, 147):
                    send(o, b, f"op{o} {t}")
            send(335, modes.op335(S.arena), f"op335 ledges to climb on {S.arena}")

    while True:
        try:
            with S.k:
                turn()
            dispatch()
        except OSError as e:
            return f"{e!r} after {time.time()-t0:.1f}s"
        if h.outside:
            return h.outside  # kicked by the host
        try:
            d = conn.recv(65536)
        except TimeoutError:
            continue
        except Exception as e:
            return f"{e!r} after {time.time()-t0:.1f}s"
        if not d:
            return f"EOF after {time.time()-t0:.1f}s"
        try:
            buf += dec.feed(d)
        except Exception as e:
            log(f"[GAME] <- UNREADABLE {len(d)}B {d.hex()} ({e!r})")
            continue
        while buf:
            try:
                n, q = rd_varint(buf, 0)
            except IndexError:
                break
            if len(buf) < q + (n >> 1):
                break
            m, buf = buf[q : q + (n >> 1)], buf[q + (n >> 1) :]
            log(f"[GAME] <- op={rd_varint(m, 0)[0] if m else None} flag={n & 1} {len(m)}B {m.hex()} | " + "".join(chr(c) if 32 <= c < 127 else "." for c in m))
            with S.k:
                receive(m)
