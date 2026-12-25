"""What the abilities do. The game plays the gesture and says where the thing lands (skills.py); the server starts its script there, creates the device (op27, agent sheet),
moves it (op315), removes it (op79) and applies damage, healing, stun or stealth to the bots and the players.
Times, reaches and damage are those of the game, as far as they are known; what is drawn or worked out in another way is told where it is done."""

import math
import random
import struct
import time

from server import devices, passives, scripts, skills
from server.announcer import BLOCKED, DEVICE, DRONE, HEALED, SHIELD, TURRET
from server.bots import SELF
from server.scoreboard import stop, varint
from server.scripts import DUST, EXPLOSION, MARK, WEAPON

EYES = 1.45
DEF = {  # script that readies it, as the op40 brings it -> effect
    "3AB3094D62F04F8800048D4D0F124C01": "drone",
    "2705146762F432330004978A6F9D5FFB": "landmine",
    "2705146762AFF7250002FCB755F0B8D3": "swarm",
    "271647AA623A95C7000487E68D68C042": "biovida",
    "4EF8D9875E34C06C0003380C9F2CE281": "remedy",
    "D67852696238F1C20002FAD8B67C85B3": "medic",
    "2736EF8C5DA4E63D00052F51B2BECA4A": "camouflage",
    "2736EF8C61C250C90002FF838CE72ABF": "intel",
    "2736EF8C5E73074C00032143CB197BCC": "barrier",
    "D68B02A45F6B22D70002F6FDAD75DEC1": "aegis",
    "08F4C1EE61D76A380003148BA67F3919": "plating",
    "271647AA62F459A10003200F9EFE97AB": "cherry",
    "D678526962E982150002FBF4E29A058C": "eagle",
    "2736EF8C64350EC5000301CBA904F0F6": "apple",
    "2736EF8C5DA768DE00035688CB5639BF": "incendiary",
    "2736EF8C61FC6BC8000303437ABA0941": "molotov",
    "EBE060C25ED60D1500032D9E79FEBBE2": "purifier",
    "5C421F5C60B5E8A40004E1B95B6CA763": "hijack",
    "93D3086562A758730005FB0FA9502530": "lockup",
    "93D3086562AAE0EB0002FC37E7FB1F74": "spider",
    "93D30865621F75E00002FBD38FAF6CDA": "wire",
    "93D30865621F87450002BACEBEB9F714": "defence",
    "93D30865621F903D0002FA647A62F400": "flash",
    "F34855CA591AED8000012FFFE0DAEE06": "turret",
    "64F4C54964153C8A000635507C3B154C": "m79",
    "E514ACF964F54177000680E82D43DC64": "punch",
    "E514ACF964F542E30006821CF48C4408": "shuriken",
}
EQUIP = {v: k for k, v in DEF.items()}
SHEET = {  # the agent of each device: the one its script asks for
    "drone": "3AB3094D62EC80A60002FDBCF69458C9",
    "landmine": "2705146762F343EB0002FEB84DB25DDA",
    "barrier": "08F17DF161551EBC00030C7F0201292F",
    "incendiary": "4EF8D9875DDF05F2000E1ACC6446B4D3",
    "defence": "93D30865622A242E000795BB18DCCC99",
    "spider": "FFDE08BF66FAF86300030C880DA4DB27",
    "turret": "08F17DF164E7FCBF00031C952C43D227",
    "remedy": "2736EF8C5EDE9C510005FB47A45CE2A6",
}
BALL = "270514676297D98E0002F96CCF2396D5"  # what a grenade of a bot looks like while it flies
BURSTS = ("drone", "landmine", "incendiary", "spider", "turret")  # the ones destroyed when they finish
LINKS = 0.05  # seconds from creating a device until its script is told which one it is: the game has to know it first
CUT = ("drone", "landmine", "incendiary", "turret", "intel", "wire", *skills.FIELD)  # their script waits for an end that it never sees: it is ended from here
OWN = ("camouflage", "intel", "eagle", "aegis", "flash", "plating")  # they end if their owner dies

# grenades: object -> effect
GRENADE = {
    "5C421F5C5FCDF4600002D876115C6466": "frag",
    "5C421F5C5FCDF9F80002D8BA5BA75C52": "sticky_grenade",
    "5C421F5C5FCDF5060002D8869C565466": "pem",
    "5C421F5C5FCDF5BA0002D89095A8DA37": "flash_grenade",
    "5C421F5C5FCDF9AD0002D8B470659181": "landmine_p",
    "5C421F5C5FCDF94F0002D8AE59999EB6": "smoke",
}
MODEL = {v: k for k, v in GRENADE.items()}  # for the icon of the kill
FUSE = {"frag": 3.5, "sticky_grenade": 2, "pem": 6, "flash_grenade": 1.5, "landmine_p": 60, "m79": 4, "smoke": 6}  # seconds until it explodes, from the throw
ON_IMPACT = ("pem", "m79", "smoke")  # these do not wait
CLOUD, TALL, LINGERS = 4.5, 3, 10  # of the smoke: radius, height and seconds
BLAST = {  # least and most damage, and between which distances it goes from one to the other
    "frag": (35, 140, 0.75, 6),
    "sticky_grenade": (35, 140, 0.75, 6),
    "landmine_p": (140, 140, 0, 4),
    "landmine": (90, 140, 2.5, 3),
    "incendiary": (60, 90, 1, 6),
    "molotov": (33, 100, 1, 7),
    "m79": (120, 120, 0, 4),
}
COOLDOWN = {k: d.cool for k, d in skills.DEPLOYS.items()} | {k: f.cool for k, f in skills.FIELD.items() if f.cool} | {"m79": 40, "hijack": 20}
MISSED = 5  # seconds until the Hijack is back when it takes nothing
WIRES, MINES = 3, 2  # of the same player at a time
STICKS = ("sticky_grenade", "landmine_p", "m79")
IMPACT = {
    k: f"player_weapon_gadget_{v}_impact"
    for k, v in dict(frag="frag", sticky_grenade="sticky", pem="emp", flash_grenade="flashbang", landmine_p="proximity_mine", smoke="smoke").items()
}  # original script that leaves it on the ground and makes it explode
M79 = "D67852696024474E0002D00AF381C1B0"  # object carried by the op385 (the game reuses "missilerain")
SPEED = 19
GRAVITY = 14
FALLS = 15  # metres under the last ground where something thrown is given up for lost


FLIES = ("drone", "incendiary", "landmine")  # those that the points call drones


def in_smoke(p, q, tall=0.0):
    """whoever is at q, and is that tall, is inside the smoke that came out at p"""
    return math.hypot(q[0] - p[0], q[2] - p[2]) <= CLOUD and p[1] - tall <= q[1] <= p[1] + TALL


def through_smoke(a, b, p):
    """line a-b goes through that smoke: looked at every quarter of a metre"""
    n = max(1, math.ceil(math.dist(a, b) * 4))
    return any(in_smoke(p, [a[k] + (b[k] - a[k]) * i / n for k in range(3)]) for i in range(n + 1))


def crosses(a, b, p, width, yaw):
    """line a-b goes through the wall of that width placed at p facing heading"""
    fx, fz = math.sin(yaw), math.cos(yaw)
    grant = (a[0] - p[0]) * fx + (a[2] - p[2]) * fz
    db = (b[0] - p[0]) * fx + (b[2] - p[2]) * fz
    if grant * db >= 0:
        return False
    k = grant / (grant - db)
    x, z = a[0] + (b[0] - a[0]) * k - p[0], a[2] + (b[2] - a[2]) * k - p[2]
    return abs(x * fz - z * fx) < width / 2


HOLD = {
    "drone": 50,
    "landmine": 5,
    "incendiary": 100,
    "spider": 30,
    "turret": 250,
    "defence": 200,
    "barrier": 400,
    "remedy": 200,
    "wire": 1,
    "swarm": 500,
}  # health of the devices of the rivals: they can be shot down
SHOT_AT = ("turret", "drone", "incendiary", "spider", "defence", "remedy")  # the bots shoot at these
DOME = 1500  # what the bubble of the Aegis takes before it breaks
FLAME = (12, 10, 30)  # the Purifier: reach, half angle and damage every tenth of a second
FUEL = 12  # seconds of fire
SHOTGUN = (4, 30, 400)  # the shotgun of the Aegis: reach, half angle and damage
FLASH = (15, 40, 6, 5)  # the Flash Shield: reach, half angle, longest blindness and seconds until the next one
PUNCH = (6.5, 6, 0.75, 10000)  # the Shock Punch: reach, seconds without abilities, seconds stunned, and damage to devices
SHURIKEN = (105, 100, 0.6)  # metres per second, damage, and how near somebody it has to pass
NEAR, BESIDE, RUNS = 3, 1.75, 7.5  # the Spiderbot: metres at which it goes after its owner and at which it stops, and most metres per second
JUMP, STRIKE = 100, 300  # the Apple of Eden: reach and damage
RINGS = [(0, 0)] + [
    (r * math.cos(2 * math.pi * k / n), r * math.sin(2 * math.pi * k / n)) for n, r in ((7, 5), (5, 3)) for k in range(n)
]  # fires of the Firebomb


class Prey:
    """whom a bot's device can hit: the player (bot = None) or another bot"""

    def __init__(self, password, pos, give, bot, i=None, person=None):
        self.u, self.pos, self.give, self.bot = password, pos, give, bot
        self.person = person
        self.i = bot.i if bot else person.i if person else i


class Thing:
    """a device on the map, or an effect without a body (i = None)"""

    def __init__(self, what, i, pos, yaw, lasts, t, **k):
        self.what, self.i, self.pos, self.yaw, self.ended, self.t, self.t0, self.tic = what, i, list(pos), yaw, t + lasts, t, t, t
        self.obj = self.run = self.k = None  # object with its own script; script of the ability and the object it asked for
        self.back = None  # what recharges when it ends
        self.by = None
        self.route = []
        self.plan = 0
        self.at, self.told, self.paths = list(pos), t, 0  # where the game was last told that it is, when, and how many times
        self.body = None  # second body of the incendiary drone: [its place, name of the script of the fire, patches so far]
        self.aim = devices.Barrel(what, yaw) if what in devices.GUN else None
        self.alert = self.firing = False
        self.speed = self.flown = 0
        self.air = None  # it goes round there
        self.health = HOLD.get(what, 0)
        self.__dict__.update(k)  # of = bot that placed it (None = you)


class Effects:
    """spawn(sheet, pos, heading) -> index of the agent; take_off(i); player = object with pos(), heading(), alive, heal, extra; rv = Bots or None"""

    def __init__(self, send, spawn, take_off, player, rv, watch=time.time, paint=lambda title, p, owner=None, obj=None, root_dir=None: None):
        self.send, self.spawn, self.take_off, self.me, self.rv, self.watch = send, spawn, take_off, player, rv, watch
        self.paint = paint
        self.object_uid = getattr(paint, "object_uid", lambda *a, **k: None)
        self.ended = getattr(paint, "ended", lambda h: None)
        self.ground = []
        self.near = None
        self.latest = None
        self.C = []
        self.leftovers = []
        self.invisible = 0
        self.run = getattr(paint, "run", None)  # without the messages (tests), only what it does
        self.later = []  # [time, what to do]
        self.ready = None  # the ability in the hand, not thrown yet
        self.expected = set()  # abilities under way that the game has yet to say more about
        self.seen = set()  # what has already left the hand
        self.uid_of = lambda i: None  # UID of a device
        self.recharge = lambda script, seconds: None  # the session gives a new copy after those seconds
        self.jump = lambda p, yaw: None  # and moves the player
        self.sidearm = lambda on: None  # and gives them the pistol of the shield
        self.dome = 0
        self.dressed = None  # shield in the hand
        self.flames = None  # [until when there is fuel, next tick, burning now]
        self.notices = {}  # what they notice now: name -> [until, name of the rule, its script, time to start it]
        self.scorched = {}  # when each one can be burnt again: two fires do not burn twice
        self.shaken = {}  # and when the Spiderbot can stop them again
        self.locked = 0  # without abilities until then
        self.pulses = 0
        self.ability_id = {}
        self.before = {}  # effect -> definition, for the icon of the kill
        self.active = [self]
        self.own_team = getattr(player, "team", 0)
        self.u = getattr(player, "u", SELF)  # group = those of all the players (room.py joins them: one per player and another for the bots)
        if rv:
            rv.cover, rv.hidden = self.cover, lambda bot, u: self.hidden(bot)
            rv.grenade, rv.drop, rv.able = self.roll, self.drop, self.bot_uses
            rv.devices = self.to_break

    # --- what the bots ask
    def side(self, c):
        """the team of one of these devices"""
        return c.by.team if c.by else self.own_team

    def cover(self, a, b):
        """something blocks sight (and shots) from a to b"""
        eyes = lambda p: (p[0], p[1] + 1.5, p[2])
        return any(c.what == "barrier" and crosses(a, b, c.pos, 5, c.yaw) or c.what == "cloud" and through_smoke(eyes(a), eyes(b), c.pos) for c in self.C)

    def hidden(self, bot):
        """camouflage: beyond 6 m they do not see you"""
        p = self.me.pos()
        return self.watch() < self.invisible and p and math.dist(p, bot.pos) > 6

    def attacker(self):
        return self.me.attacker if hasattr(self.me, "attacker") else self.rv.attacker

    def brake(self, n):
        """damage that really reaches you"""
        for c in self.C:
            if c.what == "biovida" and not c.by:
                c.ended = 0  # a wound cuts it
        if self.dressed and self.rv and self.attacker() and self.me.pos():  # shield in the hand: nothing comes in from the front
            p, a = self.me.pos(), self.attacker()
            g = (math.atan2(a[0] - p[0], a[2] - p[2]) - self.me.yaw() + math.pi) % (2 * math.pi) - math.pi
            if abs(g) < math.radians(65):
                self.dressed[1] -= n
                self.helps(BLOCKED, n)
                return 0
        if self.dome > 0:  # inside the bubble
            self.dome -= n
            self.helps(BLOCKED, n)
            return 0
        return n

    def helps(self, what, amount):
        """this player has given health or stopped damage"""
        if self.rv and self.rv.room and amount > 0 and self.me in self.rv.H:
            self.rv.helps(self.me, what, amount)

    # --- use
    def after(self, seconds, f):
        self.later.append([self.watch() + seconds, f])

    def use(self, script_uid, obj=None, spot=None):
        """the script of an ability begins (op40). The ones that are thrown do nothing until the hand lets go (thrown), nor do those that send their own script (field)"""
        what = DEF.get(script_uid) or DEF.get(obj)
        if not what:
            return None
        self.ability_id[what] = script_uid
        t = self.watch()
        if what in skills.DEPLOYS:
            self.ready = what
        elif t - self.before.get(what, -9) >= 2:  # some say so twice
            self.before[what] = t
            if what == "aegis":
                self.begins(what)
            elif what == "purifier":
                self.flames = [None, 0, False]
            elif what in COOLDOWN and what != "m79":  # a field or the Hijack
                self.expected.add(what)
                self.after(10, lambda: self.forgotten(what))
        return what

    def put_away(self, what, seconds=0):
        """in the end they did not throw it: the game may have spent it, so they get it back"""
        if self.ready == what:
            self.ready = None
            self.recharge(self.ability_id[what], seconds)

    def forgotten(self, what):
        """the game was going to say more about this ability and it never did: they get it back too"""
        if what in self.expected:
            self.expected.remove(what)
            self.recharge(self.ability_id[what], 0)

    def grenade_path(self, path):
        """what flies with that script is a grenade, not an ability"""
        self.seen.add(path)

    def thrown(self, t):
        """the thing leaves the hand (skills.throws). Returns the effect, or None if it is not a new ability"""
        if t["id"] in self.seen or not self.ready or t["fuse"] != -1 or t["path"] in self.seen:
            return None
        self.seen.add(t["id"])
        what, self.ready = self.ready, None
        D = skills.DEPLOYS[what]
        way = t["direction"]
        yaw = math.atan2(way[0], way[2])
        at = self.me.pos() or t["at"] if D.feet else t["at"]
        turn = (yaw, 0, 0) if D.straight else t["turn"]
        if what == "shuriken":
            self.crosses_them(t["origin"], t["at"])
        self.after(t["flight"] + D.delay, lambda: self.lands(what, at, turn, yaw, None, t["way"], t["normal"], t["count"]))
        return what

    def crosses_them(self, a, b):
        """the shuriken: it hits the first one in its way"""
        speed, damage, near = SHURIKEN
        d = math.dist(a, b)
        way = [(y - x) / max(d, 1e-3) for x, y in zip(a, b)]
        for x in self.enemies(a, d + near):
            body = (x.pos[0], max(x.pos[1], min(x.pos[1] + 1.8, a[1])), x.pos[2])
            k = max(0, min(d, sum((p - q) * w for p, q, w in zip(body, a, way))))
            at = [q + w * k for q, w in zip(a, way)]
            if math.dist((at[0], max(x.pos[1], min(x.pos[1] + 1.8, at[1])), at[2]), at) + math.dist(at[::2], x.pos[::2]) < near:
                self.after(k / speed, lambda x=x: self.blow(x, damage, "shuriken"))
                return

    def lands(self, what, at, turn, yaw, by=None, way=(0, 0, 1), normal=(0, 1, 0), count=1):
        """it is where it has to be: its script starts and it begins to work"""
        D = skills.DEPLOYS[what]
        r = None
        if self.run:
            script = by and EQUIP[what] or self.ability_id.get(what) or EQUIP[what]
            info = skills.landing(at, turn, skills.object_of(script), yaw, way, normal, count)
            r = self.run(D.script, script, "SkillScriptDeployInfoDataType", info, by and by.i, D.child)
        c = self.begins(what, list(at), turn[0] if D.node else yaw, by, True, r)
        if c and not by and what != "wire":
            c.back = self.ability_id.get(what)
        if r:
            self.after(LINKS, lambda: self.answers(D, r, c, at))

    def answers(self, D, r, c, at):
        """what its script waits for, once the game knows it"""
        if c and c.i is not None:
            self.fills(c)
        if D.shown:
            self.paint.variables(r, [(n, "float", skills.number(v)) for n, v in D.shown])
        if D.node and c and c.i is not None:
            self.paint.linked(r, D.node, c.i)
        self.paint.go(r, D.waits)
        if D.place:
            self.paint.go(r, (D.place,), ("float3", " ".join(map(skills.number, at))))
        if c and c.i is not None:
            self.readies(c, r)

    # --- devices, as the game wants to see them
    def whose(self, c):
        return c.by.i if c.by else self.paint.owner

    def fills(self, c):
        """the health it begins with"""
        more = HOLD[c.what] - devices.SHEET_HEALTH.get(c.what, HOLD[c.what])
        self.send(17, devices.health(c.i, round(c.health), more, self.paint.put(devices.HEALTH)[0]), f"op17 device {c.i} with health {c.health}")

    def values(self, c, *values, own=None):
        self.paint.about(25, devices.op25(c.i, values), self.whose(c), own, f"op25 {c.what} {values}")

    def readies(self, c, r=None):
        """what its scripts and its weapon wait for"""
        P = self.paint
        if c.what == "turret":
            self.values(c, (devices.ACQUIRES, float(devices.SWINGS["turret"][3])))
        elif c.what == "drone":
            self.values(c, (devices.MOVING, not c.air))
        elif c.what == "remedy":  # the game of its owner does this by itself
            self.values(c, (devices.DEPLOYED, True), (devices.INSIDE, 1), own=False)
            c.mist = P.on_device("skill_player_swarm_drone_vfx", c.i, [], self.whose(c), own=False)
        elif c.what == "spider":
            self.after(1, lambda: c in self.C and self.stands(c))
        elif c.what == "incendiary" and c.body and r:
            self.kindles(c, r)
        if c.what in devices.GUN:
            side, kind, copy = P.put(devices.SIDE, devices.GUN[c.what], scripts.new_name())
            for op, b in devices.weapon(c.i, side, copy, kind):
                self.send(op, b, f"op{op} weapon of the device {c.i}")

    def stands(self, c):
        """the Spiderbot gets up"""
        c.up = self.watch() + 0.18
        if self.run:
            self.send(28, devices.op28(c.i, 0, [c.pos] * 2, 0, c.yaw, animation="Spawn", lasts=180), "op28 the Spiderbot gets up")
            self.send(48, devices.op48(c.i, "Ready"), "op48 the Spiderbot is ready")

    def kindles(self, c, r):
        """the fire of the incendiary drone hangs from its second body. The game of its owner has that script half started; the others start it from here"""
        P, w, (body, *_) = self.paint, self.whose(c), c.body
        first = skills.child(r.name)
        c.body[1] = skills.child(first)
        P.linked(r, devices.FLAMES_NODE, body)
        k = P.on_device("skill_player_drone_flamethrower_proxy", body, [], w, first, own=False)
        P.about(25, devices.op25(body, [(devices.FLAMES_OF, devices.Place(c.i))]), w, None, "op25 the fire is of that drone")
        n = P.on_device("skill_drone_flamethrower_shoot", body, [("RShared:Agent", f"#{self.uid_of(c.i)}")], w, c.body[1], own=True)
        self.values(c, (devices.HAS_FLAMES, devices.Place(body)), (devices.FLIES, True))
        c.scripts = [(k, False), (n, True)]

    def undone(self, c):
        """what hangs from a device goes with it"""
        if c.body:
            for k, own in c.__dict__.get("scripts", ()):
                self.paint.off_device(c.body[0], k, self.whose(c), own)
            self.take_off(c.body[0])
            c.body = None
        if c.__dict__.get("mist"):
            self.paint.off_device(c.i, c.mist, self.whose(c), False)

    def shows(self, c, t):
        """where it is now, at a steady pace"""
        dt = t - c.told
        if c.i is None or c.at == c.pos or dt < devices.TIC - 0.004:
            return
        c.paths += 1
        looks = c.yaw if c.what in ("drone", "incendiary") else None
        b = devices.op28(c.i, c.paths, [c.at, c.pos], math.dist(c.at, c.pos) / min(dt, 0.05), c.yaw, looks)
        c.at, c.told = list(c.pos), t
        self.send(28, b, None)

    def shoots(self, c, t, dt):
        """a device with a weapon looks for somebody, turns to them and fires"""
        damage, every = (
            ((lambda x: 9 - 2 * max(0, min(1, (x - 25) / 25))), 0.2) if c.what == "turret" else ((lambda x: 4 if x < 7 else 3 if x < 20 else 2), 0.109)
        )
        eye = [c.pos[0], c.pos[1] + (0.8 if c.what == "turret" else 0), c.pos[2]]
        b = None if t < getattr(c, "jammed", 0) else next(iter(self.shown_to(c.what, self.enemies(c.pos, 30, True, c.by))), None)
        c.aim.follows(b and b.u, t)
        at, ready = None, False
        if b:
            x, z = b.pos[0] - eye[0], b.pos[2] - eye[2]
            ready = c.aim.fires(c.aim.swings(math.atan2(x, z), dt), t)
            d = math.hypot(x, z)  # what it points at: as far as they are, wherever it has got to
            at = (eye[0] + d * math.sin(c.aim.yaw), b.pos[1] + 1.2, eye[2] + d * math.cos(c.aim.yaw))
        self.points(c, b, at, ready, t)
        if ready and t >= c.tic:
            c.tic = max(c.tic, t - 0.05) + every
            x = math.dist(b.pos, eye)
            if c.aim.reaches(x) and not any(
                e.side(k) != self.side(c) and k.what == "barrier" and crosses(eye, b.pos, k.pos, 5, k.yaw) for e in self.active for k in e.C
            ):
                self.blow(b, round(damage(x)), c.what, c.by, c.pos)

    def points(self, c, b, at, ready, t):
        """the same, for the game to draw it"""
        if not self.run:
            return
        i = c.i
        if bool(b) != c.alert:
            c.alert, c.pointed = bool(b), 0
            stop(self.send, 49, lambda q: devices.op49(i, self.paint.owner_of(self.whose(c), q), c.alert), f"op49 device {i} alert: {c.alert}")
            b or self.send(17, devices.aims(i), None)
        if b and t >= c.pointed + devices.TIC - 0.004:
            c.pointed, off = t, [x - y for x, y in zip(at, b.pos)]
            stop(self.send, 17, lambda q: devices.aims(i, self.paint.as_seen(b.i, q), off), None)
        if ready != c.firing:
            c.firing = ready
            self.send(17, devices.fires(i, ready), None)

    def flies_on(self, c, dt, most, gains, range_, ahead=0):
        """straight on, as high over the ground as when it left. Returns False when it has arrived or something is in its way"""
        n, h = self.rv and self.rv.nav, skills.DEPLOYS[c.what].height
        c.speed = min(most, c.speed + gains * dt)
        d = min(c.speed * dt, range_ - c.flown)
        q = [c.pos[0] + c.dir[0] * d, c.pos[1], c.pos[2] + c.dir[1] * d]
        if n and n.walls:  # it flies over whatever is not a wall
            y = n.ground([q[0], q[1] - h, q[2]], 0.5)[1]
            if y and abs(y[1] + h - q[1]) < 1.5:
                q[1] += max(-4 * dt, min(4 * dt, y[1] + h - q[1]))
            if n.walls.hits(c.pos, [q[0] + c.dir[0] * ahead, q[1], q[2] + c.dir[1] * ahead]):
                return False
        elif n:  # where it cannot be walked it stops
            i, y = n.ground([q[0], q[1] - h, q[2]], 1.5)
            if i is None or not n.straight([c.pos[0], y[1], c.pos[2]], y):
                return False
            q[1] = y[1] + h
        c.pos, c.flown = q, c.flown + d
        return c.flown < range_ - 0.01

    def goes_with(self, c, t, dt):
        """the Spiderbot stays near its owner: if they get away it runs to them, the faster the further they are"""
        p = c.by.pos if c.by else self.me.pos()
        if not p or t < c.__dict__.get("up", math.inf):
            return
        c.pos = self.walks(c, c.speed * dt)
        far = math.dist(c.pos[::2], p[::2])
        if c.route and far < BESIDE:
            c.route = []
            self.path_of(c, [c.pos] * 2, 0)
        elif far > NEAR and t >= c.plan and not (c.route and math.dist(p, c.goal) < BESIDE):
            n = self.rv and self.rv.nav
            c.plan, c.goal = t + 0.5, tuple(p)
            c.route = [list(x) for x in ((n.route_to(tuple(c.pos), n.ground(p, 3)[1] or p) or [])[1:] if n else [p])]
            c.speed = min(RUNS, 2 + 1.5 * (far - NEAR))
            if c.route:
                self.path_of(c, [c.pos, *c.route], c.speed)

    def path_of(self, c, points, speed):
        """the whole way of a device that walks: the game follows it by itself"""
        c.paths += 1
        self.send(28, devices.op28(c.i, c.paths, points, speed, c.yaw), None)

    def walks(self, c, d, height=0):
        """d metres further along its route"""
        q = list(c.pos)
        while c.route and d > 1e-4:
            x = c.route[0]
            v = (x[0] - q[0], x[1] + height - q[1], x[2] - q[2])
            far = math.hypot(*v)
            if far < 0.05:
                c.route.pop(0)
                continue
            if math.hypot(v[0], v[2]) > 1e-3:
                c.yaw = math.atan2(v[0], v[2])
            k = min(1, d / far)
            q = [a + b * k for a, b in zip(q, v)]
            d -= far * k
        return q

    def field(self, start):
        """the game has started the script of an ability by itself (skills.read_start). Returns the effect"""
        what = skills.FIELDS.get(skills.hexa(start[0]))
        if not what:
            return None
        F = skills.FIELD[what]
        self.ability_id[what] = EQUIP[what]
        r = getattr(self.paint, "goes_on", lambda *a: None)(what, start)
        if start[2] in self.seen:
            return what
        self.seen.add(start[2])
        self.expected.discard(what)
        p, g = self.me.pos(), self.me.yaw()
        if not p:
            return what
        if what in skills.SHIELD:
            self.shield_up(what, r)
        if what == "swarm":
            p = [p[0] + 0.85 * math.sin(g), p[1], p[2] + 0.85 * math.cos(g)]
        if r and what == "swarm":
            text = " ".join(map(skills.number, p))
            self.paint.variables(r, [(1, "float3", text), (0, "float3", text)])

        def works():
            if r:
                self.paint.go(r, F.waits)
            c = self.begins(what, list(p), g, None, True, r)
            if c:
                c.ended = self.watch() + F.lasts
                c.back = F.cool and EQUIP[what]
                c.k = self.paint.object_of(r, "skill_ultimate_ultra006_deploy", p, g) if r and what == "swarm" else None

        self.after(F.starts, works)
        return what

    def bot_uses(self, bot, what, meta=None):
        """a bot uses the ability of its faction; goal = where its target is"""
        D, g, p = skills.DEPLOYS[what], bot.heading, list(bot.pos)
        d = 0 if D.feet else {"turret": 1, "barrier": 2.2, "defence": 1.2, "wire": 3, "remedy": 3, "cherry": 2, "landmine": 1.5, "spider": 1.5}.get(what, 0)
        q = [p[0] + d * math.sin(g), p[1], p[2] + d * math.cos(g)]
        if what == "molotov":
            q = list(meta) if meta else [p[0] + 9 * math.sin(g), p[1], p[2] + 9 * math.cos(g)]
            n = self.rv and self.rv.nav
            q = n and n.ground(q, 6)[1] or q
        if what == "cherry" and meta:
            q = list(meta)
        self.lands(what, q, (g, 0, 0), g, bot)

    def begins(self, what, p=None, g=None, by=None, landed=False, r=None):
        """from now on it does what it does. Returns the device or the effect on the map, if it leaves one"""
        p = p or self.me.pos()
        g = self.me.yaw() if g is None else g
        t = self.watch()
        if not p:
            return None
        f = (math.sin(g), math.cos(g))
        D = skills.DEPLOYS.get(what)

        def place(q, lasts, **k):
            q = [q[0], q[1] + (D.height if D else 0), q[2]]
            i = None
            if what in SHEET:
                more = {"run": r.asks} if r else {}
                i = self.spawn(SHEET[what], tuple(q), g, by, **more) if by else self.spawn(SHEET[what], tuple(q), g, **more)
            c = Thing(what, i, q, g, lasts, t, **{"by": by} | k)
            c.run = r
            if r and what == "incendiary":
                c.body = [self.spawn(devices.FLAMES, tuple(q), g, by, **more), None, 0]
            self.C.append(c)
            return c

        if D and D.node and not by:
            for c in [c for c in self.C if c.what == what and not c.by]:
                c.ended, c.back = 0, None  # only one of each at a time
        if what == "turret":
            return place(p, 1e9 if not by else 40)
        if what == "drone":
            return place(p, 30, dir=f)
        if what == "incendiary":
            return place(p, 6, dir=f, fire=t)
        if what == "spider":
            return place(p, 30, up=t + 1.2)
        if what in ("landmine", "barrier", "defence", "remedy", "swarm", "medic", "flash", "plating", "eagle"):
            c = place(p, {"landmine": 25, "barrier": 10, "swarm": 20, "remedy": 20, "medic": 10}.get(what, 30))
            if what == "medic":
                by or self.me.extra(100)
            return c
        if what == "intel":
            c = place(p, 14.9)
            c.tic = t + 0.4
            return c
        if what == "punch":  # where they are now: they dash as they give it
            reach, dark, stunned, damage = PUNCH
            p, g = by.pos if by else self.me.pos() or p, by.heading if by else self.me.yaw()
            q = [p[0] + math.sin(g), p[1], p[2] + math.cos(g)]
            E = list(self.enemies(q, reach, by=by))
            if r:
                self.paint.go(r, (skills.PUNCH_MOVES,), ("integer", "1" if len(E) > 3 else random.choice("02")))
            for b in E:
                self.stun(b, stunned)
                self.feels(b, what, stunned)
            self.jam(q, reach, dark, by, damage)
            return place(p, 0.2)
        if what == "shuriken":
            return place(p, 0.1)
        if what == "molotov":
            r or self.paint(EXPLOSION, p)
            self.burst(p, what, by)
            c = Thing("fire", None, p, g, 5, t, by=by)
            c.of, c.reach, c.points = what, 2, [(p[0] + x, p[1], p[2] + z) for x, z in RINGS]
            c.run = r
            self.C.append(c)
            return c
        if what == "wire":
            old = [c for c in self.C if c.what == "wire" and c.by is by]
            if len(old) >= WIRES:
                old[0].ended = 0
            c = place(p, 600 if not by else 60)
            c.k = self.paint.object_of(r, "skill_player_skill016_deploy", p, g) if r else None
            by or self.recharge(self.ability_id.get(what), COOLDOWN[what])
            return c
        if what == "biovida":
            by or self.me.extra(20)
            return place(p, 6)
        if what == "camouflage":
            self.invisible = t + 10
            self.notice(what, 10)
            return place(p, 10)
        if what == "cherry":
            return place(p, 0.5)
        if what == "aegis":
            self.dome = DOME
            c = place(p, 15)
            c.execute, c.health = self.latest, DOME
            c.obj = self.object_uid("skill_ultimate_tankshield_deploy", p, 0, stuck=True)
            return c
        if what == "lockup":
            self.jam(p, 450, 20, by, 10000, "lockup")
            return place(p, 4)
        return None

    # --- what a person notices, drawn by the game with its own rule and script
    def notice(self, name, seconds):
        """this player notices it for that long from now. While it lasts, asking for it again makes it last"""
        t = self.watch()
        x = self.notices.get(name)
        if x:
            if t + seconds > x[0] + min(0.3, seconds / 3):
                x[0] = t + seconds
                self.rule(name, x, seconds, True)
            return
        x = self.notices[name] = [t + seconds, scripts.new_name(), None, t + 0.1]
        self.rule(name, x, seconds)

    def rule(self, name, x, seconds, again=False):
        if self.run:
            action, i = self.paint.put(skills.STATUS[name][0], x[1])
            who = scripts.Run(name, self.paint.owner, i, i)
            self.paint.tell(45, who, lambda w: skills.op45(w, i, action, seconds, again), f"op45 {name}: {seconds} s")

    def notices_go(self, t):
        for name, x in list(self.notices.items()):
            if t >= x[0]:
                del self.notices[name]
                self.rule(name, x, None)
                x[2] and self.paint.stops(x[2])
            elif x[3] and t >= x[3]:
                x[3] = None
                if self.run and skills.STATUS[name][1]:
                    x[2] = self.run(skills.STATUS[name][1], None, "uid", "#" + x[1])

    def lock(self, seconds, name):
        """no abilities for that long"""
        self.locked = max(self.locked, self.watch() + seconds)
        self.notice(name, seconds)
        self.ready and self.put_away(self.ready, seconds)

    # --- shields in the hand
    def shield_up(self, what, r):
        module, obj, script, health = skills.SHIELD[what]
        self.dressed = [what, health]
        if r:
            m, o, s = self.paint.put(module, obj, script)
            self.paint.tell(342, r, lambda w: skills.op342(w, (m, r.i, o, s, health)), f"op342 shield up: {what}")
        if what == "flash":
            self.sidearm(True)
            self.before["flashes"] = 0

    def shield_down(self, c):
        what, self.dressed = self.dressed and self.dressed[0], None
        if c.run:
            self.paint.stops(c.run)
            self.paint.tell(342, c.run, skills.op342, "op342 shield down")
        if what == "flash":
            self.sidearm(False)

    def flashes(self, execution, node):
        """the player asks for the light of the shield (op358)"""
        c = next((c for c in self.C if c.what == "flash"), None)
        t = self.watch()
        reach, half, most, wait = FLASH
        if not c or node != skills.FLASH_ASKED or t < self.before.get("flashes", 0):
            return
        self.before["flashes"] = t + wait
        if c.run:
            self.paint.go(c.run, (skills.FLASH_NODE,))
        for b in self.ahead(reach, half):
            self.dazzle(b, self.me.pos(), reach, most)

    # --- weapons that are abilities
    def ahead(self, reach, half):
        """the enemies in sight in that angle in front of the player, the nearest first"""
        p, g = self.me.pos(), self.me.yaw()
        if not p:
            return []
        turned = lambda b: abs((math.atan2(b.pos[0] - p[0], b.pos[2] - p[2]) - g + math.pi) % (2 * math.pi) - math.pi)
        return [b for b in self.enemies(p, reach, True) if turned(b) <= math.radians(half) or math.dist(b.pos, p) < 1]

    def fire(self, on):
        """the Purifier starts or stops (op454)"""
        if self.flames:
            self.flames[2] = on
            if on and not self.flames[0]:
                self.flames[0] = self.watch() + FUEL + 0.5

    def burns(self, t):
        until, following, on = self.flames
        if until and t > until or not self.me.lives():
            self.flames = None
        elif on and t >= following:
            self.flames[1] = t + 0.1
            reach, half, damage = FLAME
            for b in self.ahead(reach, half):
                self.blow(b, damage, "purifier")
                self.sets_fire(b, 4)

    def sets_fire(self, b, seconds):
        """goes on burning after leaving the fire"""
        t = self.watch()
        c = next((c for c in self.C if c.what == "burn" and c.who == b.u), None)
        if c:
            c.ended = t + seconds
        else:
            c = Thing("burn", None, b.pos, 0, seconds, t)
            c.who, c.tic = b.u, t + 0.5
            self.C.append(c)

    def shotgun(self):
        """the one of the Aegis is fired"""
        t = self.watch()
        if t < self.before.get("shotgun", 0) or self.dome <= 0 and not any(c.what == "aegis" for c in self.C):
            return
        self.before["shotgun"] = t + 0.4
        for b in self.ahead(*SHOTGUN[:2]):
            self.blow(b, SHOTGUN[2], "aegis")

    # --- whom they aim at (op390)
    def aims(self, t, uid):
        """Hijack and Apple of Eden: who of those aimed at is good. uid = {index: UID} of the devices. Returns their places in the list"""
        if self.watch() < self.locked or not self.me.lives():
            return []
        self.expected.discard("hijack")
        U = [skills.hexa(u) for u in t["who"]]
        if t["node"] == skills.HIJACK:
            for e in self.active:
                for c in e.C:
                    if c.i is not None and c.health > 0 and uid.get(c.i) in U and e.side(c) != self.own_team:
                        place = U.index(uid[c.i])
                        self.steal(e, c)
                        return [place]
        elif t["node"] == skills.APPLE:
            p = self.me.pos()
            for b in self.enemies(p, JUMP, True):
                if b.u in U:
                    self.strike(p, b)
                    return [U.index(b.u)]
        return []

    def steal(self, e, c):
        """a device of a rival works for you from now on"""
        e.C.remove(c)
        if c.back:
            e.recharge(c.back, COOLDOWN.get(c.what, 20))
        c.run and e.paint.stops(c.run)
        e.undone(c)
        self.take_off(c.i)
        c.i = self.spawn(SHEET[c.what], tuple(c.pos), c.yaw)
        c.by = c.run = c.back = None
        c.jammed = c.pointed = 0
        c.alert = c.firing = False
        c.route, c.at = [], list(c.pos)
        if c.what == "incendiary" and c.dir:  # it goes back
            c.dir, c.yaw, c.flown = (-c.dir[0], -c.dir[1]), c.yaw + math.pi, 0
        self.ability_id.setdefault(c.what, EQUIP[c.what])
        self.C.append(c)
        if self.run:
            self.after(LINKS, lambda: c in self.C and (self.fills(c), self.readies(c)))

    def strike(self, p, b):
        """next to the rival, looking at them, and the blow when you get there"""
        dx, dz = b.pos[0] - p[0], b.pos[2] - p[2]
        d = math.hypot(dx, dz)
        if d > 1:
            self.jump((b.pos[0] - dx / d, b.pos[1], b.pos[2] - dz / d), math.atan2(dx, dz))
        self.after(d / 50 + 0.2, lambda: self.me.lives() and self.blow(b, STRIKE, "apple"))

    def burn(self, c, p):
        """a patch of fire under the incendiary drone: 7 s. The scripts that wait for it may have counted a couple more, or less"""
        if c.body and c.body[1]:
            c.body[2] += 1
            values = [("float3", " ".join(map(skills.number, p))), ("RShared:Agent", f"#{self.uid_of(c.i)}"), ("float3", "0 1 0")]
            for n in range(max(1, c.body[2] - 2), c.body[2] + 3):
                self.paint.on_device("flamethrower_drone_fire_patch", c.body[0], values, self.whose(c), skills.child(c.body[1], n))
        else:
            self.paint("skill_player_skill015_deploy", [p[0], p[1] + 0.1, p[2]], None, "2736EF8C61FC79A20002BA8DDD6A19EA", "skill_player_skill015_equip")
        x = Thing("fire", None, p, 0, 7, self.watch(), by=c.by)
        x.of, x.reach, x.points = c.what, 3, [p]
        self.C.append(x)

    def burst(self, p, what, by):
        """the blast of an ability"""
        for b in self.enemies(p, BLAST[what][3], by=by):
            self.blow(b, self.shrapnel(what, math.dist(b.pos, p)), what, by)

    def jam(self, p, r, seconds, by=None, damage=0, name="jammed"):
        """the rivals cannot use abilities for a while, and their devices do nothing. damage = what those devices lose; the ones that fly to somebody only stop"""
        e, t = by.team if by else self.own_team, self.watch()
        for b in self.rv.L if self.rv else []:
            if b.team != e and b.alive() and math.dist(b.pos, p) < r:
                b.human_time = max(getattr(b, "human_time", 0), t + seconds)
        for h in self.rv.H if self.rv else []:
            q = h.pos() if h.team != e and h.lives() and hasattr(h, "ef") else None
            if q and math.dist(q, p) < r:
                h.ef.lock(seconds, name)
        for x in self.active:
            for c in x.C:
                if x.side(c) != e and c.what in HOLD and math.dist(c.pos, p) < r:
                    c.jammed = t + seconds
                    c.health -= 0 if c.what in ("drone", "landmine") else damage
                    if damage and c.health <= 0:
                        c.ended, c.broken = 0, True

    def launch(self, obj, p, d):
        """grenade that leaves the hand (p) in the direction d"""
        what = GRENADE.get(obj)
        t = self.watch()
        if not what or t - self.before.get("grenade", -9) < 0.5:
            return what
        self.before["grenade"] = t
        old = [c for c in self.C if c.what == what == "landmine_p" and not c.by]
        if len(old) >= MINES:  # the oldest one goes
            self.ended(old[0].obj)
            self.C.remove(old[0])
        v = [x * SPEED for x in d]
        self.C.append(Thing(what, None, p, 0, FUSE[what], t, v=v, stop=False, far=0, by=None))
        return what  # the game draws the flight of yours

    def roll(self, bot, a):
        """a bot throws a frag so that it lands on a"""
        o = [bot.pos[0], bot.pos[1] + 1.5, bot.pos[2]]
        h = max(0.7, math.dist(o, a) / 14)
        v = [(a[0] - o[0]) * 0.9 / h, (a[1] - o[1]) / h + GRAVITY * h / 2, (a[2] - o[2]) * 0.9 / h]
        self.C.append(Thing("frag", self.spawn(BALL, tuple(o), 0), o, 0, FUSE["frag"] + 0.4, self.watch(), v=v, stop=False, far=0, by=bot))

    def flies(self, c, dt):
        before = list(c.pos)
        still = c.stop
        self.step(c, dt)
        if c.stop and not still and c.what in IMPACT:  # on the ground: the original script puts the model, the warning and the explosion
            if c.i is not None:
                self.take_off(c.i)
                c.i = None
            c.obj = self.object_uid(
                IMPACT[c.what], c.pos, max(0.1, c.ended - self.watch()), next(u for u, q in GRENADE.items() if q == c.what), owner=c.by and c.by.i
            )
        if c.pos != before and c.i is not None:
            self.move_it(c, c.pos)

    def step(self, c, dt):
        """parabolic throw: it bounces on the ground and walls of the mesh; sticky ones stay where they touch"""
        n = self.rv and self.rv.nav
        feet = (self.me.pos() or c.pos)[1]
        while dt > 0 and not c.stop:
            h = min(dt, 0.03)
            dt -= h
            c.v[1] -= GRAVITY * h
            q = [c.pos[k] + c.v[k] * h for k in range(3)]
            if n and n.walls:
                self.bounce(c, q, n)
                continue
            i = None
            y = None
            if n:
                i, y = n.ground(q, 1.2)
            ground = y[1] if i is not None else feet if not n else None
            if ground is None:
                ground = c.__dict__.get("newest", feet)
            else:
                c.newest = ground
            outside = n and (i is None or math.hypot(y[0] - q[0], y[2] - q[2]) > 0.15)
            if not outside:
                c.inside = (q[0], q[2])
                c.far = 0
            else:  # outside the mesh: at ground level it hits already; higher up it may pass over something less than 1.5 m deep
                c.far += math.hypot(c.v[0], c.v[2]) * h
                if q[1] < ground + 0.45 or c.far > 2:
                    c.v[0] *= -0.3
                    c.v[2] *= -0.3
                    q[0], q[2] = c.__dict__.get("inside", (c.pos[0], c.pos[2]))
                    c.far = 0
                    c.stop = c.what in STICKS
            if q[1] <= ground + 0.05:
                q[1] = ground + 0.05
                c.stop = True
            c.pos = q

    def bounce(self, c, q, n):
        """the same with the real walls: it goes to q, or bounces on what there is in between"""
        for k in n.walls.hits(c.pos, q):
            q[k] = c.pos[k]
            c.stop |= c.what in STICKS or k == 1 and c.v[1] < 0
            c.v[k] *= -0.3
        i, y = n.ground(q, 0.1)
        if i is not None:
            c.newest = y[1]
        if i is not None and q[1] <= y[1] + 0.05 or q[1] < c.__dict__.get("newest", c.pos[1]) - FALLS:
            q[1] = c.newest + 0.05 if i is not None else q[1]
            c.stop = True
        c.pos = q

    def explode(self, c):
        p = c.pos
        if c.what in MODEL:
            self.ability_id[c.what] = None
        if c.by:
            return self.explode_from(c)
        if c.what in ("frag", "sticky_grenade", "landmine_p", "m79"):
            if c.what == "landmine_p":
                self.ended(c.obj)
                c.obj = None  # it still had fuse left
            self.blow_up(p, c.what, c.obj)
        elif c.what == "smoke":  # the script of the game draws the cloud, and clears it
            self.C.append(Thing("cloud", None, p, 0, LINGERS, self.watch(), by=None))
        elif c.what == "pem":
            c.obj or self.paint(DUST, p)
            self.jam(p, 10, 7.5, damage=600)
        else:  # it blinds more the nearer it is, and hardly from behind
            self.paint(DUST, p)
            for b in self.enemies(p, 20, True):
                self.dazzle(b, p, 20, 4.5)

    def dazzle(self, b, p, reach, most):
        """a flash at p blinds b: more the nearer it is, and hardly from behind"""
        h = getattr(b, "person", None)
        heading = h.yaw() if h else getattr(b, "heading", 0)
        g = abs((math.atan2(p[0] - b.pos[0], p[2] - b.pos[2]) - heading + math.pi) % (2 * math.pi) - math.pi)
        seconds = max(0.5, most * (1 - math.dist(b.pos, p) / reach) * (1 if g < math.radians(80) else 0.3))
        self.stun(b, seconds)
        self.feels(b, "blind", seconds)

    def pulse(self, c):
        """one more pulse goes out of the Intel Suit"""
        waits = skills.DEPLOYS["intel"].pulse
        if c.run and c.what == "intel":
            self.pulses += 1
            self.paint.pulse(c.run, waits[0], self.pulses)

    def feels(self, b, name, seconds):
        """the game of that person shows it"""
        ef = getattr(getattr(b, "person", None), "ef", None)
        ef and ef.notice(name, seconds)

    def shoot(self, p):
        """M79: the op40 does not carry the direction; it flies where you look in case the game does not report the impact (op385)"""
        self.ability_id["m79"] = "64F4C54964153C8A000635507C3B154C"
        g = self.me.yaw()
        self.C.append(Thing("m79", None, p, g, FUSE["m79"], self.watch(), v=[34 * math.sin(g), 1.5, 34 * math.cos(g)], stop=False, far=0, by=None))

    def impact(self, obj, p):
        """op385: the projectile of an ability hit there (the game works it out). M79 or saws of the saw launcher"""
        if obj == M79:
            for c in [c for c in self.C if c.what == "m79"][:1]:
                self.C.remove(c)
                self.blow_up(p, "m79")
        else:
            [self.blow(b, 70, "saw") for b in self.enemies(p, 2.5)]

    def blow_up(self, p, what, drawn=None):
        """drawn = the script of the grenade draws the explosion"""
        drawn or self.paint(EXPLOSION, p)
        reach = BLAST[what][3]
        for b in self.enemies(p, reach):
            x = math.dist(b.pos, p)
            if x < 2 or not self.rv.nav or self.rv.nav.reaches(p, b.pos):
                self.blow(b, self.shrapnel(what, x), what)
        q = self.me.pos()
        wound = getattr(self.me, "wound", None)
        if q and wound and math.dist(q, p) < reach and wound(self.shrapnel(what, math.dist(q, p))) and getattr(self.rv, "scoreboard", None):
            self.rv.scoreboard.kill(self.u, self.u, MODEL.get(what), ability_id=self.ability_id.get(what))
            self.rv.scoreboard.add_up(self.u, deaths=1)  # you killed yourself

    def explode_from(self, c):
        """the one of a bot: to its enemies, and to the player if the bot is a rival"""
        b = c.by
        p = c.pos
        n = self.rv.nav
        b.con = MODEL[c.what]
        c.obj or self.paint(EXPLOSION, p)
        for _, q, blow in self.rv.enemies(b):
            x = math.dist(q, p)
            if x < BLAST[c.what][3] and (x < 2 or not n or n.reaches(p, q)):
                blow(self.shrapnel(c.what, x), b)
        b.con = None

    def shrapnel(self, what, x):
        """damage of that blast at x metres"""
        least, most, near, far = BLAST[what]
        return round(most - (most - least) * max(0, min(1, (x - near) / (far - near))))

    def outside(self):
        for c in self.C:
            self.cut(c)
            c.i is not None and self.take_off(c.i)
            self.ended(c.obj)
        for x in self.ground:
            self.ended(x[1])
        self.ground.clear()
        for _, i in self.leftovers:
            self.take_off(i)
        self.C = []
        self.later = []
        self.leftovers = []
        self.invisible = self.dome = self.locked = 0
        self.flames = self.ready = None
        self.notices_go(math.inf)

    def cut(self, c):
        """the end of the script of an ability"""
        self.undone(c)
        if c.what in skills.SHIELD:
            self.shield_down(c)
        elif c.run and c.what in CUT:
            self.paint.stops(c.run)
        if c.k is not None:
            self.paint.takes_away(c.k)

    def draws(self, weapon):
        """they take out another weapon: the Flash Shield goes away, and so does what was ready and has not been thrown"""
        if self.ready and weapon != skills.object_of(EQUIP[self.ready]):
            self.after(1.5, lambda what=self.ready: self.put_away(what))
        for c in self.C:
            if c.what == "flash" and self.watch() > c.t + 2 and weapon not in (skills.SIDEARM, skills.SHIELD["flash"][1]):
                c.ended = 0

    # --- effects
    def enemies(self, p, r, sees=False, by=None):
        """those against you (or against the bot of) closer than r, the nearest first"""
        if not self.rv:
            return []
        n = self.rv.nav
        T = (
            [
                Prey(u, q, give, next((b for b in self.rv.L if b.u == u), None), None, next((h for h in self.rv.H if h.u == u), None))
                for u, q, give in self.rv.enemies(by)
            ]
            if by
            else [b for b in self.rv.L if b.team != self.own_team and b.alive()]
            + [Prey(h.u, h.pos(), None, None, h.i, h) for h in self.rv.H if h.team != self.own_team and h.lives() and h.pos()]
        )
        L = [b for b in T if math.dist(b.pos, p) < r and (not sees or not n or n.reaches(p, b.pos))]
        return sorted(L, key=lambda b: math.dist(b.pos, p))

    def shown_to(self, what, L):
        """those of them that a device of that kind sees"""
        who = lambda b: (b.bot or b.person) if isinstance(b, Prey) else b
        return [b for b in L if what not in passives.ELECTRONIC or passives.faction(who(b)) != passives.WOLVES]

    def blow(self, b, d, what, by=None, fires_from=None):
        """fires_from = the device, when it fires"""
        if by:
            by.con, by.fires_from = MODEL.get(what), fires_from
            b.give(d if b.bot else max(1, round(d * 0.6)), by)
            by.con = by.fires_from = None
            return  # you lose a bit less: no animation warns you
        self.rv.yours(b.u, d, MODEL.get(what), ability_id=self.ability_id.get(what), **({"who": self.me} if self.rv.room else {}))

    def stun(self, b, seconds):
        if isinstance(b, Prey):
            if not b.bot:
                return
            b = b.bot
        b.stunned = max(getattr(b, "stunned", 0), time.time() + seconds)

    def slow(self, b, seconds):
        b = b.bot or b if isinstance(b, Prey) else b
        b.slowed = max(getattr(b, "slowed", 0), time.time() + seconds)

    def healing(self, p, r, n, by=None, name=None):
        e = by.team if by else self.own_team
        for h in (self.rv.H if self.rv and self.rv.room else [self.me]):
            q = h.pos()
            if q and getattr(h, "team", 0) == e and h.lives() and math.dist(p, q) < r:
                h is self.me or self.helps(HEALED, min(n, 100 - getattr(h, "health", 100)) if not by else 0)
                h.healing(n)
                name and hasattr(h, "ef") and h.ef.notice(name, 0.8)
        for b in (self.rv.L if self.rv else []):
            if b.team == e and b.alive() and b.health < 100 and math.dist(b.pos, p) < r:
                self.helps(HEALED, min(n, 100 - b.health) if not by else 0)
                b.healing(n)

    def move_it(self, c, q):
        c.pos = list(q)
        self.send(315, varint(c.i) + b"\0" + struct.pack("<3f", *q), None)

    def chase(self, c, b, v, dt, height):
        """towards rival b along the mesh (or in a straight line)"""
        n = self.rv and self.rv.nav
        t = self.watch()
        if t - c.plan > 0.6:
            c.plan = t
            c.route = (n.route_to((c.pos[0], c.pos[1] - height, c.pos[2]), b.pos) or [])[1:] if n else [b.pos]
        c.pos = self.walks(c, v * dt, height)

    def drop(self, weapon, p, P=()):
        """the weapon of whoever dies stays on the ground 25 s with its attachments P; ten at most"""
        t = self.watch()
        h = self.object_uid(WEAPON, [p[0], p[1] + 0.15, p[2]], 600, weapon, random.uniform(0, 6.28))
        if h:
            self.ground.append((t + 25, h, weapon, tuple(p), t, list(P)))
        while len(self.ground) > 10:
            self.ended(self.ground.pop(0)[1])

    def pick_up(self):
        """you take the weapon at your feet: returns (UID, attachments) and removes it from the ground"""
        x = self.near
        if x not in self.ground:
            return None
        self.ground.remove(x)
        self.ended(x[1])
        self.near = None
        return x[2], x[5]

    # --- devices of the rivals, which can be broken
    def targets(self, uid, team=0):
        """what a player of that team can break"""
        L = [c for e in self.active for c in e.C if e.side(c) != team and c.health > 0]
        return {uid.get(c.i) or self.called(c): dict(i=c.i, health=c.health) for c in L if c.i in uid or self.called(c)}

    def called(self, c):
        """UID of a wire, a beacon or a bubble for the game of this player, or None"""
        o = c.k or c.what == "aegis" and c.obj and c.obj[2]
        x = o and o.place(getattr(self.paint, "h", None))
        return skills.hexa(x[1]) if x else None

    def crossed(self, u, uid, a, b):
        """whether a bullet from a to b goes through that device"""
        c = next((c for e in self.active for c in e.C if c.i is not None and u == uid.get(c.i)), None)
        return bool(c) and devices.crossed(c.what, c.pos, c.yaw, a, b)

    def to_break(self, bot):
        """devices that a bot shoots at when nobody else is near: [(key, where, blow)], as if somebody stood there with the device at the height of the chest"""
        blow = lambda c: lambda d, q: self.wears(c, d)
        L = [c for e in self.active for c in e.C if c.i is not None and c.health > 0 and c.what in SHOT_AT and e.side(c) != bot.team]
        return [(("device", c.i), [c.pos[0], c.pos[1] - 0.8, c.pos[2]], blow(c)) for c in L]

    def wears(self, c, d):
        """a bot hits a device"""
        c.health -= d
        if c.health > 0:
            self.left(c, max(1, round(c.health)))
        else:
            c.ended, c.broken = 0, True

    def left(self, c, health):
        """the game is told the health that the device has left"""
        c.clock = max(c.__dict__.get("clock", 1) + 1, round((self.watch() - c.t) * 1000) + 2)
        self.send(17, devices.left(c.i, health, c.clock), f"op17 device {c.i} has {health} left")

    def touches(self, u, d, uid, by=None):
        """you hit a device of a rival. 2 = and you break it. by = (weapon, where it hits)"""
        e, c = next(((e, c) for e in self.active for c in e.C if u == (uid.get(c.i) if c.i is not None else self.called(c))), (None, None))
        if not c:
            return False
        if c.what == "aegis":  # what hits its owner counts too
            c.health = e.dome
        c.health -= d
        if c.what == "aegis":
            e.dome = c.health
        if c.i is None:
            o = c.k or c.obj[2]
            by and self.paint.hit(o, d, by)
            self.paint.hurt(o, max(0, c.health))
        elif c.health > 0:
            self.left(c, max(1, round(c.health)))
        if c.health > 0:
            return 1
        c.ended, broken, c.broken = 0, getattr(c, "broken", False), True
        if not broken and self.rv and self.rv.room and self.me in self.rv.H:
            self.rv.did(self.u, TURRET if c.what == "turret" else DRONE if c.what in FLIES else SHIELD if c.what in ("aegis", "barrier") else DEVICE)
        return 1 if broken else 2

    def turn(self):
        t = self.watch()
        getattr(self.paint, "turn", int)()
        p = self.me.pos() if self.ground and self.me.lives() else None
        self.near = min((x for x in self.ground if p and math.dist(x[3], p) < 1.8 and t - x[4] > 0.5), key=lambda x: math.dist(x[3], p), default=None)
        while self.ground and self.ground[0][0] <= t:
            self.ended(self.ground.pop(0)[1])
        for x in [x for x in self.later if x[0] <= t]:
            self.later.remove(x)
            x[1]()
        self.notices_go(t)
        self.flames and self.burns(t)
        for c in list(self.C):
            if c not in self.C:
                continue  # a defence has just intercepted it
            dt = t - c.t0
            c.t0 = t
            outside = t >= c.ended
            every = lambda x: t >= c.tic and (setattr(c, "tic", t + x) or True)
            dt = min(dt, 0.3)
            n = self.rv and self.rv.nav
            if c.what in OWN and not c.by and not self.me.lives():
                outside = True
            linked = t >= c.t + LINKS
            if t < getattr(c, "jammed", 0) and not outside:
                if c.what in devices.GUN:
                    self.shoots(c, t, dt)  # it lowers its weapon
                if c.what == "drone" and c.dir:
                    c.dir = None  # and it stays where it was
                continue
            if c.what == "incendiary" and linked and not outside:
                outside = not self.flies_on(c, dt, 20, 25, 20)
            elif c.what == "drone" and linked:
                if c.dir and not self.flies_on(c, dt, 13, 8, 25, 2):
                    c.dir = None
                if not c.dir and not c.air:
                    walls = n and n.walls
                    c.air = devices.Patrol(c.pos, c.yaw, lambda a, b: not (walls and walls.hits(list(a), list(b))))
                    self.run and self.values(c, (devices.MOVING, False))
                elif c.air:
                    dodges = t < c.aim.seen + devices.FORGETS
                    c.pos = c.air.turn(c.pos, t, dt, dodges)
                    c.yaw = c.aim.yaw if dodges else c.yaw
            if c.what in FUSE:
                self.flies(c, dt)
                if c.what == "landmine_p" and c.stop and t > c.t + 1.75 and self.enemies(c.pos, 3, by=c.by):
                    outside = True
                    self.explode(c)
                elif outside and c.what != "landmine_p" or c.what in ON_IMPACT and c.stop:
                    outside = True
                    self.explode(c)
            if c.what in devices.GUN:
                linked and not outside and self.shoots(c, t, dt)
            elif c.what == "cloud":
                for h in self.rv.H if self.rv and not outside else []:
                    q = h.lives() and h.pos()
                    q and in_smoke(c.pos, q, 1.8) and getattr(h, "ef", None) and h.ef.notice("smoke", 0.5)
            elif c.what == "incendiary":  # it leaves fire behind and blows up at the end
                under = [c.pos[0], c.pos[1] - 2, c.pos[2]]
                if t >= c.fire and linked and not outside:
                    c.fire = t + devices.PATCH
                    self.burn(c, under)
                if outside and not getattr(c, "broken", 0):
                    self.burst(under, c.what, c.by)
                    self.paint(EXPLOSION, c.pos)
            elif c.what == "landmine":
                E = self.shown_to(c.what, self.enemies(c.pos, 15, by=c.by)) if t > c.t + 1.25 else []
                if E and not c.__dict__.get("chasing"):  # it warns, and goes up before going after them
                    c.chasing, c.top = t, c.pos[1] + 1.5
                    self.run and self.values(c, (devices.CHASES, True))
                if E and (math.dist((E[0].pos[0], E[0].pos[1] + 1.4, E[0].pos[2]), c.pos) < 1.5 or t > c.chasing + 7.5):
                    outside = True
                    if self.run:
                        self.paint.on_device("skill_player_skill019_detonate", c.i, [("float3", " ".join(map(skills.number, c.pos)))], self.whose(c))
                    else:
                        self.paint(EXPLOSION, c.pos)
                    self.burst([c.pos[0], c.pos[1] - 1.4, c.pos[2]], c.what, c.by)
                elif E:
                    v = min(7.95, 9 * (t - c.chasing))
                    if c.top:
                        c.pos = [c.pos[0], min(c.top, c.pos[1] + v * dt), c.pos[2]]
                        c.top = c.top if c.pos[1] < c.top - 0.25 else None
                    else:
                        self.chase(c, E[0], v, dt, 1.4)
            elif c.what == "spider":  # it goes with its owner and leaves whoever is near without abilities
                self.goes_with(c, t, dt)
                if every(0.5):
                    self.jam(c.pos, 10, 10, c.by, 10000)
                    for b in self.shown_to(c.what, self.enemies(c.pos, 10, by=c.by)):
                        if t >= self.shaken.get(b.u, 0):  # a bot has no screen to go dark: it hesitates instead
                            self.shaken[b.u] = t + 5
                            self.stun(b, 1.5)
            elif c.what == "swarm":
                if t > c.t + 0.666 and every(0.2):
                    for b in self.enemies(c.pos, 17, by=c.by):
                        if abs(b.pos[1] - c.pos[1]) < 3.5:
                            self.feels(b, "swarm", 0.5)
                            self.blow(b, 12, c.what, c.by)
            elif c.what == "fire" and every(0.5):
                for b in self.enemies(c.pos, c.reach + 5, by=c.by):
                    if t >= self.scorched.get(b.u, 0) and any(math.dist(b.pos, q) < c.reach for q in c.points):
                        self.blow(b, 10, c.of, c.by)
                        self.scorched[b.u] = t + 0.4
            elif c.what == "burn" and every(0.5):
                for b in self.enemies(self.me.pos() or c.pos, 1e6):
                    b.u == c.who and self.blow(b, 10, "purifier")
            elif c.what == "cherry" and every(0.1):
                for b in self.enemies([c.pos[0], c.pos[1] + 1.2, c.pos[2]], 9, by=c.by):
                    self.stun(b, 1.2)
                    self.slow(b, 3)
                    self.feels(b, "cherry", 3)
            elif c.what == "plating" and self.dressed and self.dressed[1] <= 0:
                outside = True
            elif c.what == "intel" and c.by:  # the team of the bot knows where the others are
                if every(4):
                    self.pulse(c)
                    for b in self.shown_to(c.what, self.enemies(c.by.pos, 20, by=c.by))[:3]:
                        for x in self.rv.L:
                            if x.team == c.by.team and x.alive() and not x.seen and math.dist(x.pos, b.pos) < 40:
                                x.hunt = (list(b.pos), time.time() + 6)
            elif c.what in ("intel", "eagle") and every(4 if c.what == "intel" else 3):  # diamond over the rivals, also behind walls
                self.pulse(c)
                for b in self.shown_to(c.what, self.enemies(self.me.pos() or c.pos, 20 if c.what == "intel" else 45)):
                    self.paint(MARK, b.pos, b.i)
            elif c.what in ("aegis", "wire"):
                if c.what == "wire" and every(0.5):
                    for b in self.enemies(c.pos, 2.5, by=c.by):
                        self.blow(b, 12, c.what, c.by)
                        self.slow(b, 0.6)
                        self.feels(b, "wire", 0.8)
                if c.what == "aegis":  # goes with you
                    c.pos = list(self.me.pos() or c.pos)
                    outside |= self.dome <= 0
                if outside and c.what == "aegis":
                    self.dome = 0
                    c.execute and self.ended(c.execute)  # the game keeps the shotgun
            elif c.what == "defence":  # intercepts the grenades of the rivals
                for e, x in [(e, x) for e in self.active for x in e.C if x.what in FUSE and e.side(x) != self.side(c) and math.dist(x.pos, c.pos) < 7]:
                    e.C.remove(x)
                    self.ended(x.obj)
                    x.i is not None and self.take_off(x.i)
                    if c.run:
                        whom, at = x.by.i if x.by else getattr(getattr(e.paint, "h", None), "i", e.whose(x)), tuple(x.pos)
                        stop(
                            self.send,
                            389,
                            lambda q, whom=whom, at=at: devices.op389(self.paint.owner_of(c.run.who, q), c.run.asks, self.paint.as_seen(whom, q), at),
                            "op389 the defence stops a grenade",
                        )
                    else:
                        self.paint(DUST, x.pos)
            elif c.what == "biovida" and every(0.5):
                self.healing(c.by.pos if c.by else self.me.pos() or c.pos, 10, 10, c.by, "biovida")
            elif c.what == "medic" and every(0.5):
                self.healing(c.pos, 6, 50, c.by, "medic")
            elif c.what == "remedy" and every(0.5):
                self.healing(c.pos, 6, 20, c.by, "remedy")
            if outside:
                self.C.remove(c)
                c.what == "aegis" and self.ended(c.obj)
                if c.i is not None and (c.what in BURSTS or getattr(c, "broken", False)):
                    self.left(c, 0)  # the game plays how it breaks; before its script ends
                    self.leftovers.append((t + 2, c.i))
                    self.after(0.1, lambda c=c: self.cut(c))
                    c.back and self.recharge(c.back, COOLDOWN[DEF[c.back]])
                    continue
                self.cut(c)
                c.back and self.recharge(c.back, COOLDOWN[DEF[c.back]])
                if c.i is not None:
                    self.take_off(c.i)
            elif c.what in HOLD and c.what != "spider":
                self.shows(c, t)
        self.leftovers.sort()
        while self.leftovers and self.leftovers[0][0] <= t:
            self.take_off(self.leftovers.pop(0)[1])
