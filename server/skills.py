"""What the game waits for from the server when an ability is used. It only plays the gesture on its own: when the hand lets go of the thing it says so inside its
orders (op2, action 13), and it is the server who has to start, where it lands, the script that does the rest: lights, sound, countdown and recharge.
Here is what that script is for each ability, which of its nodes wait for an answer, and how those answers are written. What each ability does to people is in effects.py.
"""

import functools
import math
import struct
from dataclasses import dataclass

from server import tables
from server.equipment import SELF
from server.proxy import rd_varint
from server.scoreboard import varint, zz

THROW, WEAPON = 13, 12  # actions of the op2: something leaves the hand; the weapon in the hand is fired
MOST_POINTS = 64
NOBODY = "0" * 32


# --- which script, and what it waits for
@dataclass(frozen=True)
class Deploy:
    script: str  # name of the script that the server starts where the thing lands
    lasts: float | None  # None = until it is broken
    cool: float  # seconds until the ability is back, counted from the end
    delay: float = 0  # seconds from landing until it works
    node: int = 0  # the node that asks for the device
    child: bool = False  # that node, and those of answers, are in the script that this one runs
    height: float = 0  # the device appears this much above the ground
    feet: bool = False  # it leaves from where the player stands, not from where it lands
    straight: bool = False  # it looks where the player looked when throwing it
    waits: tuple = ()  # nodes that only want to be told to go on
    place: int = 0  # node that wants to know the place
    shown: tuple = ()  # variables that the game undoes after 5 s if the server does not repeat them
    pulse: tuple = ()  # (node that waits for each pulse, seconds between two)


DEPLOYS = {
    "camouflage": Deploy("skill_player_activecamo", 10, 30, shown=((0, 10), (1, 5), (2, 30))),
    "intel": Deploy("skill_player_skill011_deploy", 14.9, 40, shown=((0, 14.9), (2, 20), (3, 40), (4, 4)), pulse=(2662, 4)),
    "biovida": Deploy("skill_player_skill005_deploy", 6, 20),
    "molotov": Deploy("skill_player_skill015_deploy", 5, 30, feet=True),
    "cherry": Deploy("skill_player_skill022_impact", 0.5, 20, place=9491),
    "remedy": Deploy("skill_player_gas_impact", 20, 30, node=2473, height=-0.5),
    "drone": Deploy("skill_player_skill018_deploy_v2", 30, 35, node=32612, height=2, feet=True, straight=True),
    "landmine": Deploy("skill_player_skill019_impact_v3", 25, 30, delay=1, node=32068),
    "spider": Deploy("skill_player_skill020_deploy", 30, 40, delay=0.2, node=22, child=True, waits=(2231, 3909)),
    "barrier": Deploy("skill_player_deployable_shield_cylinder", 10, 40, node=3343, straight=True),
    "defence": Deploy("skill_player_skill017_deploy", 30, 20, delay=0.35, node=45091),
    "turret": Deploy("skill_player_turret_deploy", None, 40, delay=2, node=25514, height=-0.18),
    "incendiary": Deploy("skill_player_drone_flamethrower", 1.1, 30, node=27958, height=2, feet=True, straight=True),
    "wire": Deploy("skill_player_skill016_deploy", None, 3, child=True, place=47076),
    "shuriken": Deploy("skill_player_skill024_impact", 0.1, 40),
}


@dataclass(frozen=True)
class Field:
    """an ability whose script the game starts by itself, with a long op40 that has to be given back"""

    lasts: float
    cool: float | None  # None = it is an Ultra
    starts: float = 0  # seconds until it does something
    waits: tuple = ()


FIELDS = {  # script that comes in the op40 -> effect
    "93D3086562A7592F0005FBD83458E4EB": "lockup",
    "2705146762AFFDA80002FDDA0528629B": "swarm",
    "D6785269623A258D0002FA8CC5329751": "medic",
    "93D30865621F90A20002FB224A35A513": "flash",
    "08F4C1EE61D7BAF2000316295B73D6D5": "plating",
    "D678526962E98FC20002FC088C480FCF": "eagle",
    "E514ACF964F5522D000682F36CF91E72": "punch",
}
FIELD = {
    "lockup": Field(4, None, 1, (44748,)),
    "swarm": Field(20, None, 1.133, (15818,)),
    "medic": Field(10, None, 1),
    "flash": Field(40, None),
    "plating": Field(10, 20),
    "eagle": Field(25, 30),
    "punch": Field(0.2, 40, 0.404),
}
PUNCH_MOVES = 44411  # node of the Shock Punch that asks which of its movements to do
FLASH_ASKED, FLASH_NODE = 45010, 45690  # nodes of the Flash Shield: the player wants the flash; it goes off
STATUS = {  # what a person notices while it lasts -> (rule of the game, script that draws it)
    "camouflage": ("2736EF8C5E0E413600059700A724C251", "statuseffect_activecamo"),
    "biovida": ("271647AA623AA5FC000612D1E3A844CA", "statuseffect_skill005"),
    "remedy": ("2736EF8C5ED4783E000331B06769E844", "statuseffect_swarmheal"),
    "medic": ("D67852696202C4880002BA9096D116CB", "statuseffect_ultra002_v2"),
    "cherry": ("64F4C549644A1B9800063E1B937D932A", "statuseffect_skill022"),
    "lockup": ("5C421F5C60ED5CC7000C6396C564AC84", "statuseffect_huddisrupt"),
    "jammed": ("886631C55AB4FCCA0005AF64FC8C3ACB", "statuseffect_disrupt"),
    "blind": ("886631C55AB4D8DC00028184F79EB475", "statuseffect_blinddeaf"),
    "wire": ("93D308656228885A000C50DD90E96626", "statuseffect_skill016"),
    "punch": ("3AC9E53865FA6A390004E90FDE451392", "statuseffect_skill023"),
    "swarm": ("3AB3094D64E410F90004E5CFC20DCEFE", "statuseffect_ultra006"),
    "embers": ("271647AA620E07E3001178F136ACCFA2", "statuseffect_incendiary"),
    "near": ("271647AA608242910035A7D371611749", "statuseffect_proximityheal"),
    "smoke": ("56F094C865F339770004A46792FF965E", None),
}
SHIELD = {  # shields in the hand: (module, object, script that readies it, health)
    "plating": ("08F4C1EE61D89FCF0002D0B7D3338E6C", "08F4C1EE61D65F310002D0A725C42BFD", "08F4C1EE61D76A380003148BA67F3919", 800),
    "flash": ("93D30865621F8F810002FA619F53F6A0", "93D30865621F8C6A0002FA3C7E0033A4", "93D30865621F903D0002FA647A62F400", 350000),
}
SIDEARM = "5C421F5C6229DCDF0002D1944C456948"  # the pistol of the Flash Shield, with one magazine


@functools.lru_cache(None)
def object_of(script):
    """the object that carries the ability with that script"""
    return next((o["object"] for f in tables.abilities().values() for o in (*f["abilities"], f["ultra"]) if o["definition"] == script), NOBODY)


HIJACK, APPLE = 43563, 9414  # nodes that send whom the player aims at and wait to know who is good


# --- reading
class Reader:
    """one message of the game. The yes/no fields go eight to a byte, written where the first of the eight is"""

    def __init__(self, m, p=0):
        self.m, self.p, self.bit, self.box = m, p, 8, 0
        self.uids = []  # where each one is, to change them for their place in the table

    def number(self):
        v, self.p = rd_varint(self.m, self.p)
        return v

    def signed(self):
        v = self.number()
        return (v >> 1) ^ -(v & 1)

    def uid(self):
        """as it is written: low half and high half"""
        p = self.p
        self.number(), self.number()
        self.uids.append((p, self.p))
        return self.m[p : self.p]

    def byte(self):
        self.p += 1
        return self.m[self.p - 1]

    def floats(self, n=3):
        self.p += 4 * n
        v = struct.unpack_from(f"<{n}f", self.m, self.p - 4 * n)
        if not all(math.isfinite(x) and abs(x) < 1e6 for x in v):
            raise ValueError("not a number")
        return v

    def flag(self):
        if self.bit == 8:
            self.box, self.bit = self.byte(), 0
        self.bit += 1
        return bool(self.box >> self.bit - 1 & 1)

    def indexed(self, start, place):
        """from start to here, with every UID changed for its place in the table"""
        o, p = b"", start
        for a, b in self.uids:
            if a >= start:
                o, p = o + self.m[p:a] + varint(place(self.m[a:b])), b
        return o + self.m[p : self.p]


def hexa(uid):
    """32 hex digits of a UID as it is written"""
    low, p = rd_varint(uid, 0)
    return f"{rd_varint(uid, p)[0]:016X}{low:016X}"


def read_throw(m, p):
    """the action 13 that begins at p, or an exception. at, normal, turn = where it ends up; flight = seconds until then"""
    r = Reader(m, p)
    if r.byte() != THROW:
        raise ValueError("another action")
    r.number()
    if r.uid() != SELF:
        raise ValueError("another player")
    t = dict(item=r.uid(), path=r.uid(), id=r.uid(), origin=r.floats(), direction=r.floats())
    r.signed()  # when it began
    t["fuse"] = r.signed()  # -1 = it has none
    r.signed()
    t["variant"], t["count"] = r.byte(), r.byte()
    r.flag()
    n = r.number()
    if not 0 < n <= MOST_POINTS or not 0.98 < sum(x * x for x in t["direction"]) < 1.02:
        raise ValueError("not a throw")
    for _ in range(n):
        at, way, ms, _ = r.floats(), r.floats(), r.signed(), r.floats(1)
        r.flag(), r.number(), r.uid(), r.uid(), r.flag(), r.flag()
        normal = r.floats()
    if not 0 <= ms < 60000:
        raise ValueError("not a throw")
    turn = r.floats()
    r.floats(6)
    return t | dict(at=at, way=way, flight=ms / 1000, normal=normal, turn=turn, reader=r, start=p + 1)


def throws(m):
    """what leaves the hand in an op2. The game repeats each one in several messages, always with the same id"""
    found, k = [], m.find(SELF)
    while k > 0:
        for n in (2, 3, 4):
            try:
                found.append(read_throw(m, k - n))
                break
            except (ValueError, IndexError, TypeError, struct.error):
                pass
        k = m.find(SELF, k + 1)
    return found


def fired(m, weapon):
    """number of the action 12 in which that weapon is fired, or None"""
    k = m.find(SELF + SELF)
    while k > 1:
        for n in (2, 3, 4):
            try:
                r = Reader(m, k - n)
                if r.byte() == WEAPON:
                    count = r.number()
                    if r.p == k:
                        r.p += 2 * len(SELF)
                        r.uid()
                        if hexa(r.uid()) == weapon:
                            return count
            except (IndexError, TypeError, ValueError):
                pass
        k = m.find(SELF + SELF, k + 1)
    return None


def read_start(m):
    """op40 with arguments: the game starts a script by itself. (UIDs of the script, its parent, this execution and the parent again; the rest as it came) or None"""
    try:
        r = Reader(m, 1)
        U = [r.uid() for _ in range(5)]
        return U[1:] + [m[r.p :]] if U[0] == SELF and m[r.p] else None
    except (IndexError, TypeError, ValueError):
        return None


def read_reaction(m):
    """op476: the emoji that a player answers with to their death, and the UID of that kill, as they are written"""
    r = Reader(m)
    r.number()
    return r.uid(), r.uid()


def read_targets(m):
    """op390: whom the player aims at with the Hijack or the Apple of Eden"""
    r = Reader(m)
    r.number(), r.signed(), r.uid()
    t = dict(run=r.uid(), node=r.signed())
    r.flag(), r.flag()
    t["who"] = [r.uid() for _ in range(min(r.number(), MOST_POINTS))]
    t["at"] = [r.floats() for _ in range(min(r.number(), MOST_POINTS))]
    t["eye"] = r.floats()
    if len(t["who"]) != len(t["at"]):
        raise ValueError("targets and places differ")
    return t


def read_fire(m):
    """op454: a flamethrower starts or stops. (model of the weapon instance as written, on)"""
    r = Reader(m)
    r.number(), r.uid()
    return r.uid(), r.flag()


def read_object(m):
    """op367: the game has created the object that a script asks for. (execution, node, its UID), as they are written"""
    r = Reader(m)
    r.number(), r.signed(), r.uid()
    source, node = r.uid(), r.signed()
    r.flag(), r.uid(), r.uid(), r.signed()
    for _ in range(min(r.number(), MOST_POINTS)):
        r.signed()
    for _ in range(2 * min(r.number(), MOST_POINTS)):
        r.p += r.number()
    if r.flag():  # it goes with its owner
        r.floats(), r.signed(), r.uid()
    else:
        r.floats(6)
    u = r.uid()
    r.number()
    if r.p != len(m) or r.p > len(m):
        raise ValueError("not an object")
    return source, node, u


def finished(m):
    """op358: a node of a script ends by itself. (execution, node)"""
    r = Reader(m)
    r.number(), r.signed(), r.uid()
    return r.uid(), r.signed()


# --- writing. i, run, item... = places in the UID table
def turned(yaw, pitch=0.0, roll=0.0):
    """rows of the matrix of that turn"""
    (sy, cy), (sp, cp), (sr, cr) = ((math.sin(x), math.cos(x)) for x in (yaw, pitch, roll))
    return (
        (cy * cr + sy * sp * sr, -cy * sr + sy * sp * cr, sy * cp),
        (cp * sr, cp * cr, -sp),
        (-sy * cr + cy * sp * sr, sy * sr + cy * sp * cr, cy * cp),
    )


def landing(at, turn, obj, yaw=0.0, way=(0, 0, 1), normal=(0, 1, 0), count=1):
    """the text that says where the thing landed"""
    row = lambda v: " ".join(map(number, v))
    m = ", ".join(row((*a, x)) for a, x in zip(turned(*turn), at))
    return (
        f"{{ BodyPartUID = #{NOBODY}, HitEntity = #{NOBODY}, HitEntityTransform = {{ 1 0 0 0, 0 1 0 0, 0 0 1 0, 0 0 0 1, }}, HitSurfaceNormal = {row(normal)}, "
        f"ThrowId = {count}, TimeLeftMS = -1, TrajectoryDirectionOnEnd = {row(way)}, Transform = {{ {m}, 0 0 0 1, }}, "
        f'Type = "Ballistic", WeaponItemTypeUID = #{obj}, myDeploymentTimestamp = l0, myFireEventIndex = 0, '
        f"myInitialOrientation = {yaw:.7g} 0 0, myOvercooked = false, myTimedOut = false, }}"
    )


def number(x):
    """a number inside a text, as the game writes it"""
    return "%.7g" % x


def text(s):
    b = s.encode()
    return varint(len(b)) + b


def child(execution, n=1):
    """name of the nth script that another one runs, from its own (two varints, as in op26): the game works it out in the same way"""
    low, p = rd_varint(execution, 0)
    return varint(low >> 32 << 32 | low * 100 + n & 0xFFFFFFFF) + execution[p:]


def op547(t, place):
    """the throw is good. place(uid) = its place in the table"""
    r = t["reader"]
    b = r.indexed(t["start"], place)
    p = rd_varint(b, 0)[1]
    who, q = rd_varint(b, p)
    return varint(who) + b[:p] + b[p:] + b"\0" + (b"\0" if r.bit == 8 else b"")


def op39(i, run, node, device):
    """the device that a node asked for"""
    return b"\2" + varint(i) + varint(run) + zz(node) + b"\0" + varint(device)


def op42(i, run, node, *values):
    """go on. values = [(kind, text)]"""
    return b"\2" + varint(i) + varint(run) + zz(node) + b"\0" + varint(len(values)) + b"".join(text(k) + text(v) for k, v in values)


def op38(i, run, values):
    """variables of a script: [(number, kind, text)]"""
    return b"\2" + varint(i) + varint(run) + b"\0\0" + varint(len(values)) + b"".join(zz(n) + text(k) + text(v) for n, k, v in values)


def op361(i, run, node, n):
    """pulse number n goes out"""
    return b"\2" + varint(i) + varint(run) + zz(node) + b"\0" + zz(n)


def op45(i, rule, action, seconds=None, again=False):
    """somebody starts to notice something (or goes on, or stops: None)"""
    b = b"\1" + varint(i) + varint(rule) + varint(action) + b"\0\0" + varint(i) + b"\0\0"
    return b + (zz(6) + b"\0" if seconds is None else zz(2 if again else 1) + b"\1" + varint(i) + zz(int(seconds * 1000)))


def op390(i, run, t, good, place):
    """which ones of those they aimed at are good"""
    b = b"\2" + varint(i) + varint(run) + zz(t["node"]) + (b"\2" if good else b"\0") + varint(len(good))
    b += b"".join(varint(place(t["who"][k])) for k in good) + varint(len(good)) + b"".join(struct.pack("<3f", *t["at"][k]) for k in good)
    return b + struct.pack("<3f", *t["eye"])


def op342(i, up=None):
    """shield in the hand: up = (module, execution, object, script that readies it, health), or None to put it away"""
    if not up:
        return varint(i) + b"\0\0\0" + struct.pack("<f", 0)
    module, run, obj, script, health = up
    f = struct.pack("<f", health)
    return varint(i) + b"\1\0\0" + varint(module) + varint(run) + varint(obj) + f + b"\0" + varint(script) + b"\0" + f
