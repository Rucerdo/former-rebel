"""The devices of the abilities, as the game wants to see them: how they move, aim and fire, what their scripts read from them, and what makes each one look as it should."""

import itertools
import math
import random
import struct

from server.bot_aim import BODY
from server.match_state import combine
from server.scoreboard import varint, zz
from server.skills import text

TIC = 0.033  # seconds between two messages about where it goes or where it aims
GUN = {  # the weapon it fires
    "turret": "966F394F60DA0F940004E814EAED1724",
    "drone": "3AB3094D62A00C860002BF485410CAFE",
}
SIDE = "6994C4B6534699A60000001372FEB686"  # a device that fires needs a faction: without it the game looks for it in nothing
HEALTH = "BAE5695B514B73410000001317336172"
SHEET_HEALTH = {"barrier": 100, "defence": 100, "remedy": 100}  # what its sheet says, when it has more than that
FLAMES = "4EF8D9875EE3B9CD0003558C631978D8"  # second body of the incendiary drone: the fire hangs from it
FLAMES_NODE, PATCH = 29299, 0.3  # node that asks for that body, and seconds between two patches of fire
# places of the values that their scripts read
ACQUIRES, MOVING, CHASES, DEPLOYED, INSIDE = 78, 60, 72, 25, 65
FLAMES_OF, HAS_FLAMES, FLIES = 1, 7, 8
COUNTED = (
    "drone",
    "landmine",
    "incendiary",
    "spider",
    "turret",
    "defence",
    "wire",
    "plating",
    "eagle",
    "punch",
    "shuriken",
)  # the server ends these: the game does not begin to count their recharge
DIES = {  # script of the game that hides a device as soon as it is broken, and leaves the broken one in its place
    "turret": "skill_player_skill013_death",
    "defence": "skill_player_skill017_death",
    "drone": "skill_player_skill018_death",
    "landmine": "skill_player_skill019_death",
    "spider": "skill_ultimate_spiderbot_deathaction",
    "barrier": "player_skill_magbarrier_deathaction",
    "remedy": "skill_player_swarm_bc_death",
    "incendiary": "skill_player_drone_death",
}
CATCHES = 47625  # node of the defence that draws the ray to what it stops


class Place(int):
    """a place in the UID table, among the values of an object"""


def value(v):
    if isinstance(v, bool):
        return [b"\0", v]
    if isinstance(v, Place):
        return [b"\6" + varint(v)]
    return [b"\2" + struct.pack("<f", v)] if isinstance(v, float) else [b"\1" + zz(v)]


def op25(i, values):
    """values of an object, a device or a character: [(place, yes/no, whole number, number or Place)]"""
    parts = [varint(i) + varint(len(values))]
    for k, v in values:
        parts += [zz(k), *value(v)]
    return combine([*parts, False])


def op28(i, n, points, speed, yaw, looks=None, animation=None, lasts=None):
    """path number n of a device: it goes through those points at that speed. looks = it faces there instead of where it goes; animation, lasts = it plays that meanwhile, for so many ms"""
    way = lambda g: struct.pack("<3f", math.sin(g), 0, math.cos(g))
    legs, total, g = [], 0.0, yaw
    for a, b in zip(points, points[1:]):
        if looks is None and math.hypot(b[0] - a[0], b[2] - a[2]) > 1e-4:
            g = math.atan2(b[0] - a[0], b[2] - a[2])
        total += math.dist(a, b)
        legs.append((b, g, total))
    first = legs[0][1] if legs else yaw
    time = lambda d: lasts if lasts is not None else max(1, round(d / speed * 1000)) if speed else 1
    b = varint(i) + b"\0" + zz(n) + way(yaw) + zz(time(total)) + struct.pack("<f", total) + zz(1) + zz(-1) + zz(0) + b"\0" + zz(1) + varint(len(points))
    for k, (p, g, d) in enumerate([(points[0], first, 0.0), *legs]):
        turn = way(legs[k][1] if k < len(legs) else g)
        plays = animation if k < len(legs) else None
        b += zz(1 if plays else 0) + zz(0) + struct.pack("<3f", *p) + turn + turn + zz(time(d) if k else 0) + struct.pack("<2f", speed, d)
        if plays:
            b += bytes(4) + zz(0) + bytes(12) + zz(-1) * 2 + text(plays) + text("")
        b += b"\1"
    return b


def op48(i, state):
    """what it does when nothing else is said: the game chooses whether standing or moving"""
    return varint(i) + text(state) + zz(3)


def op49(i, owner, alert):
    """what its lights and sounds say: it has found somebody, or it rests"""
    return varint(i) + varint(owner) + (b"\x0b" if alert else b"\2")


def aims(i, target=0, off=(0, 0, 0)):
    """op17: whom its weapon points at, and how far from their feet. 0 = nobody"""
    return varint(i) + b"\2\2" + struct.pack("<3f", *off) + varint(target)


def fires(i, on):
    """op17: the trigger"""
    return varint(i) + b"\2\1\2" + (b"\2" if on else b"\0")


def health(i, now, more, attribute):
    """op17: the health it has, with so much more than its sheet says"""
    return varint(i) + b"\3\x10\2" + zz(now) + zz(0) + b"\0\0\1" + varint(attribute) + struct.pack("<f", more)


def left(i, now, clock):
    """op17: the health it has left. The game only believes it if its clock is later than that of the last one"""
    return varint(i) + b"\2\x10" + zz(clock) + zz(now) + zz(0)


BOXES = {  # height of the middle, and half its size across, up and along; what moves is a little bigger: the game sees it somewhere near
    "drone": (0.05, 0.6, 0.3, 0.5),
    "landmine": (0.12, 0.2, 0.25, 0.2),
    "incendiary": (0, 0.5, 0.4, 0.5),
    "remedy": (0, 0.35, 0.35, 0.35),
    "spider": (0.15, 0.4, 0.3, 0.4),
    "turret": (0.4, 0.45, 0.5, 0.45),
    "defence": (0.25, 0.3, 0.3, 0.3),
}


def crossed(what, pos, yaw, a, b):
    """whether the bullet that left a and stopped at b goes through that device"""
    if what not in BOXES:
        return False
    y, *half = BOXES[what]
    s, c = math.sin(yaw), math.cos(yaw)

    def inside(p):
        x, u, z = (q - w for q, w in zip(p, pos))
        return c * x - s * z, u - y, s * x + c * z

    a, b = inside(a), inside(b)
    d = [q - p for p, q in zip(a, b)]
    near, far = 0, 1 + 1.5 / max(math.hypot(*d), 0.1)  # it stops at the skin of the device: a little further on
    for p, v, m in zip(a, d, half):
        if abs(v) < 1e-9:
            if abs(p) > m:
                return False
            continue
        x, z = sorted(((-m - p) / v, (m - p) / v))
        near, far = max(near, x), min(far, z)
    return near <= far


def weapon(i, side, copy, kind):
    """its weapon, in its hands and loaded: [(number of the message, body)]"""
    item = varint(copy) + varint(kind) + b"\0\0\0\0\1" + zz(0) + zz(-1) + b"\0\0" + zz(17) + b"\0" + zz(0) + zz(0) + zz(0) + b"\0\0"
    return [
        (17, varint(i) + b"\2" + varint(0x200) + varint(side)),
        (538, varint(i) + b"\1" + zz(4) + varint(i) + b"\0\0\0" + item),
        (541, varint(i) + b"\2" + zz(1) + zz(1) + varint(i) + item + b"\2\0\xff"),
        (17, varint(i) + b"\2\1" + varint(0x10000000) * 2),
    ]


def op389(i, run, target, at):
    """the defence stops there something of that character"""
    return b"\2" + varint(i) + varint(run) + zz(CATCHES) + b"\0" + varint(target) + struct.pack("<3f", *at) + b"\0"


def op15(i, n, script, seconds):
    """the ability with that script comes back in so many seconds: the game counts them on the screen"""
    return varint(i) + b"\0\1\x11" + varint(n) + varint(i) + varint(script) + b"\0" + struct.pack("<f", seconds) + zz(1) + b"\1"


# --- aiming, as the aim profile of each one says in the files of the game
SWINGS = {  # most degrees per second; how much of that it gains in a second, and how much it loses when it has to stop or turn back; seconds to recognise somebody new
    "turret": (720, 360, 720, 0.25),
    "drone": (1440, 1080, 1440, 0),
}
OPENS = {"turret": (1.8, 2), "drone": (0, 0)}  # degrees its bullets open, from the least to the most
WINDOW = {"turret": 8, "drone": 22.5}  # degrees to each side of somebody at which it already fires


def angle(a, b):
    """from b to a, the short way round"""
    return (a - b + math.pi) % (2 * math.pi) - math.pi


class Barrel:
    """the weapon of a device: a weight that turns. It gathers speed, brakes in time to stop on whoever it follows, and if they cross to the other side it has to stop first"""

    def __init__(self, what, yaw):
        self.what, self.yaw = what, yaw
        self.spin = 0  # degrees per second; negative = to the other side
        self.who, self.knows, self.seen = None, 0, -9  # whom it follows, since when it may fire at them, and when it last had somebody

    def follows(self, who, t):
        if who is None:
            self.spin = 0
        else:
            self.seen = t
        if who != self.who:
            self.who, self.knows = who, t + SWINGS[self.what][3]

    def swings(self, to, dt):
        """dt seconds turning towards that heading. Returns the degrees that are left"""
        most, gains, brakes, _ = SWINGS[self.what]
        off = math.degrees(angle(to, self.yaw))
        if self.spin * off < 0:
            self.spin -= math.copysign(min(brakes * dt, abs(self.spin)), self.spin)
        else:
            self.spin = math.copysign(min(abs(self.spin) + gains * dt, most, math.sqrt(2 * brakes * abs(off))), off)
        turned = self.spin * dt
        if turned * off > 0 and abs(turned) > abs(off):
            turned = off
        self.yaw += math.radians(turned)
        return abs(off - turned)

    def fires(self, off, t):
        return self.who is not None and t >= self.knows and off <= WINDOW[self.what]

    def reaches(self, d):
        """whether one bullet hits the body of somebody d metres away"""
        metres = d * math.tan(math.radians(random.uniform(*OPENS[self.what]))) / 2
        return abs(random.gauss(0, metres)) < BODY[0] and abs(random.gauss(0, metres)) < BODY[1]


# --- the drone that stays in the air
CORNER = 5.25  # metres from where it stopped to each corner of its triangle
ROOM, SHORTEST = 0.7, 1.5  # what it keeps from a wall, and the nearest corner that is worth it
STROLLS, DASHES, GAINS, BRAKES = 1.5, 60, 25, 40  # metres per second when calm and when it dodges, and how fast it gets there and stops
PAUSES = (0.2, 0.4, 0.2, 0.6)  # seconds at each corner when it dodges
FORGETS = 2  # seconds without seeing anybody until it calms down


class Patrol:
    """the rounds of the drone about the place where it stopped: calm, one corner after another; with somebody in sight, to any of them, in dashes. free(a, b) = nothing in between"""

    def __init__(self, middle, yaw, free):
        self.middle, self.free = list(middle), free
        self.corners = [q for q in (self.corner(yaw + math.radians(g)) for g in (0, 120, 240)) if q]
        self.goal, self.speed, self.waits, self.dodges = None, 0, 0, False
        self.pauses = itertools.cycle(PAUSES)

    def corner(self, yaw):
        """as far as the walls allow that way, or None"""
        at = lambda d: [self.middle[0] + d * math.sin(yaw), self.middle[1], self.middle[2] + d * math.cos(yaw)]
        near, far = 0, CORNER + ROOM
        if self.free(self.middle, at(far)):
            return at(CORNER)
        for _ in range(6):  # it looks for the wall
            half = (near + far) / 2
            near, far = (half, far) if self.free(self.middle, at(half)) else (near, half)
        return at(near - ROOM) if near - ROOM >= SHORTEST else None

    def chooses(self, at):
        others = [q for q in self.corners if math.dist(q, at) > 0.5 and self.free(at, q)]
        if not others:
            return self.middle
        if self.dodges:
            return random.choice(others)
        after = self.corners.index(self.goal) + 1 if self.goal in self.corners else 0
        return next(q for q in self.corners[after:] + self.corners[:after] if q in others)

    def turn(self, at, t, dt, dodges):
        """where it is dt seconds later"""
        if dodges != self.dodges or not self.goal:
            self.dodges, self.speed, self.waits = dodges, 0, 0
            self.goal = self.chooses(at)
        if t < self.waits:
            return list(at)
        far = math.dist(at, self.goal)
        self.speed = min(self.speed + GAINS * dt, DASHES, math.sqrt(2 * BRAKES * far)) if dodges else STROLLS
        if far <= max(self.speed * dt, 0.02):
            at, self.goal, self.speed = self.goal, self.chooses(self.goal), 0
            self.waits = t + next(self.pauses) if dodges else 0
            return list(at)
        return [a + (b - a) * self.speed * dt / far for a, b in zip(at, self.goal)]
