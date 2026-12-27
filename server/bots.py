"""Bots driven by the server, rivals and teammates: other PLAYERS (op32) with clothes and weapon that go to the zones, fight for them and against each other and you.
Messages built by hand and checked byte by byte with the emulator (tests/test_bots.py):
  op32 = create player (op27 is only for non-players: with kind 1 it freezes the game)
  op153 category 2 = clothes (player_gear_*), category 0 = weapon in hand
  op3  = full state order (20/s): position, heading, health, walking
They move on the original meshes of the game (navigation.py): they respect walls and only see what is ahead in a clear straight line. They use the ability of their faction (ABLE; effects.py does the effect).
How the body moves is in bot_moves.py; how it shoots, in bot_aim.py; what it is like, in bot_mind.py.
"""

import math
import os
import queue
import random
import struct
import threading
import time

from server import attachments, bot_mind, bot_moves, tables, weapons
from server.announcer import ASSIST, CAPTURED, CHARGES, DEFENDS, DEFENSIVE, KILL, OFFENSIVE, PIECE, POINTS, SAVIOUR, STREAK
from server.bot_aim import CHEST, TURNS, Aim
from server.bot_moves import Moves, apart, towards
from server.capture import NOBODY, inside
from server.passives import Passives, silenced
from server.scoreboard import DEAD, bot_account, stop

FAC = tables.load("factions")
ANNOUNCER = "D45163A662BA18210002E450E3658540"
AGENT = 2  # everybody sees their own character at this position of the table
# characters of each faction in the order of the catalogue: name shown by the game and basic outfit
CHARACTERS = {int(f): [c for c in d["characters"] if c["outfit"]] for f, d in FAC.items()}
CLOTHING = {f: [c["outfit"] for c in L] for f, L in CHARACTERS.items() if L}
NAMES = {f: [tables.text(c["title"]) for c in L] for f, L in CHARACTERS.items() if L}
ABLE = {
    0: ("molotov", "incendiary"),
    1: ("spider",),
    2: ("landmine", "drone"),
    4: ("intel",),
    5: ("turret",),
    7: ("biovida", "remedy"),
    8: ("barrier",),
    9: ("cherry",),
    11: ("wire", "defence"),
}  # effects.py
USED_BY = os.environ.get("FR_BOT_ABILITIES", "1") == "1"
ABILITY_DELAY = (30, 50)  # seconds between two uses
OF_BOTS = [f for f in CLOTHING if f < 12]  # number 15 was left half done in the game
SELF = "5844454649414E540000000000000001"  # the player's character
CLOTHES = os.environ.get("FR_RIVAL_CLOTHES")  # UID of one outfit; without it, a random one of its faction
LEVEL = min(3, max(1, int(os.environ.get("FR_RIVAL", "2") or 2)))  # 1 easy, 2 normal, 3 hard
WEAPON = os.environ.get("FR_RIVAL_WEAPON")  # UID of one weapon for all; without it, one of weapons.BOTS
SPEED = float(os.environ.get("FR_RIVAL_SPEED", "1"))  # times the speed of a player
REACH = float(os.environ.get("FR_RIVAL_RANGE", "25"))  # metres at which they see you and stop to shoot
RETURNS = float(os.environ.get("FR_RIVAL_RETURNS", "0"))  # seconds until respawn after dying; 0 = those of the mode, with time for the body to fall
GONE = 0.5  # seconds between taking off a body and its return: it comes back with the same identity
HEALS = 5  # seconds without being hit until its health comes back, as for a player
HEARS = 22  # metres at which a shot makes them turn round
UP_OR_DOWN = 14  # metres of difference in height at which they still look at somebody
STANDS_BACK = {"Shotgun": 5, "SubMachinegun": 9, "SniperRifle": 26, "Rifle": 20}  # metres each weapon likes; 14 the rest
PAUSES = ((1, 3), (0.25, 1.5), (0.25, 0.7))  # in a fight: chance of standing still instead of moving, and seconds. Easy, normal and hard
DUCKS = (0.1, 0.4, 0.6)  # chance of crouching when standing still
TRICKS = (0, 0.15, 0.4)  # chance of a slide when it can, and of a jump when it changes place in a fight
IN_GAME = 11


def difficulty(n):
    """change it during the match (admin.py)"""
    global LEVEL
    LEVEL = n


def varint(v):
    o = bytearray()
    while True:
        b = v & 0x7F
        v >>= 7
        if v:
            o.append(b | 0x80)
        else:
            o.append(b)
            return bytes(o)


def zz(v):
    return varint(v << 1 if v >= 0 else (-v << 1) - 1)


def uid_bytes(u):
    return varint(int(u[16:], 16)) + varint(int(u[:16], 16))


def op26(uids):
    return b"\0" + varint(len(uids)) + b"".join(map(uid_bytes, uids))


def op27(pos, yaw, agent, sheet, agent_no, health, owner=0, run=0):
    """Creates a non-player agent (indices of the table; agent_no = number of agent, > 0). run = the script that asked for it.
    The game cuts the match (DELTA-08) if the angle goes beyond half a turn"""
    return (
        struct.pack("<4f", *pos, apart(yaw, 0))
        + b"\0" * 6
        + b"\2"
        + b"\0" * 36
        + varint(agent)
        + varint(agent_no)
        + b"\1\0\4"
        + zz(health)
        + b"\0" * 17
        + b"\3"
        + varint(int(owner))
        + b"\xff\xff\xff\xff\x0f\0"
        + varint(sheet)
        + b"\0\x74\0"
        + varint(run)
        + b"\0\0"
    )


def op32(pos, yaw, i_agent, agent_no, health, team, faction, i_ability, i_character, i_loc, ident=b"\0\0", title=""):
    """create player. Indices = positions in the UID table"""
    n = title.encode()[:40]
    n = (
        (varint(i_agent) if n else b"\0") + varint(len(n)) + n + b"\0"
    )  # +0x30 and +0x148, with identifier (+0x20, +0x138): without it 0x627bb0 does not copy the text. The one shown on the scoreboard and death screen (agent+0x460)
    return (
        struct.pack("<4f", *pos, apart(yaw, 0))
        + n * 2
        + b"\2"
        + b"\0" * 36
        + varint(i_agent)
        + varint(agent_no)
        + b"\1\0\2"
        + zz(health)
        + b"\0" * 17
        + b"\3"
        + b"\0" * 17
        + ident
        + b"\0" * 16
        + b"\xff"
        + zz(team)
        + zz(faction)
        + varint(i_ability)
        + varint(i_character)
        + varint(i_loc)
        + b"\0" * 6
        + b"\2"
        + b"\0" * 17
    )


def op153(i_who, i_inst, i_def, category):
    """give an object to a character (operation 0: into the hand if it is a weapon)"""
    return b"\0" + varint(i_who) + varint(i_inst) + varint(i_def) + bytes.fromhex("0000000001000100002200") + zz(category) + bytes.fromhex("000000000000ff")


def op153_own(i_who, i_inst, i_def, slot_no=0, acc=()):
    """weapon into the hand. acc = [(index of the instance, index of the model, slot)].
    One-bit fields go in eights: every fourth attachment opens one more byte"""
    return (
        b"\0"
        + varint(i_who)
        + varint(i_inst)
        + varint(i_def)
        + bytes.fromhex("00000000010001000022")
        + zz(0)
        + zz(slot_no)
        + b"\0\0"
        + varint(len(acc))
        + b"".join(varint(a) + varint(b) + b"\0" * (11 if k % 4 == 3 else 10) + b"\2" + zz(h) + b"\0" for k, (a, b, h) in enumerate(acc))
        + b"\0\0\0\xff"
    )


def mounted_weapon(i_who, i, weapon, P, instance):
    """(op26, op153) of a weapon with its attachments P = [(attachment, slot)]. i = size of the UID table; instance_() gives new UIDs"""
    return (
        op26([weapon, instance()] + [u for m, _ in P for u in (m, instance())]),
        op153_own(i_who, i + 1, i, 0, [(i + 3 + 2 * k, i + 2 + 2 * k, h) for k, (_, h) in enumerate(P)]),
    )


def op437(i_who, i_inst, clip, reserve):
    """ammo of the weapon in hand (event 7, Correction)"""
    return varint(i_who) + varint(i_inst) + bytes.fromhex("0000010e01") + zz(clip) + zz(reserve) + b"\0\0\0"


MATERIAL = "84B8EF744FFE8DAC000000048239FD54"  # surface of the impact (seen in real shots of the player)


def shot(i_yo, i_inst, i_def, i_mat, k, origin, destination):
    """action 12 of an order (shot): shooter, weapon, counter k, origin of the bullet and point of impact. Copied from a real shot; the rest is fixed"""
    return (
        b"\x0c"
        + varint(0x40 + k)
        + varint(i_yo)
        + varint(i_inst)
        + varint(i_def)
        + b"\0\1\x0a"
        + bytes([k & 255])
        + b"\x36\1\x81\x32"
        + struct.pack("<3f", *origin)
        + b"\x9a\x03"
        + struct.pack("<3f", *destination)
        + b"\2\0"
        + varint(i_mat)
        + bytes.fromhex("03bce301f909f0d90100feff0300020002100000")
    )


def heading_bytes(heading, way, pitch=0.0):
    """input and heading of op3: movement seen from where it looks (sideways and forwards, a tenth of the range), its direction, and heading and pitch as 1/65536 of a turn"""
    part = lambda a: round(a * 32768 / math.pi)
    turn = struct.pack("<H", part(heading) & 0xFFFF) + zz(part(pitch)) + b"\xd7\4"
    if way is None:
        return bytes(4) + turn
    return b"".join(zz(round(f(way - heading) * k)) for k in (3195, 32767) for f in (math.sin, math.cos)) + turn


def gesture(k, kind):
    """action 1 of an order (bot_moves.py), with counter k"""
    return b"\1" + varint(0x40 + k) + zz(kind)


def op3(i, n, ms, pos, heading, state, health, actions=(), way=None, pitch=0.0):
    """full state order for agent i. heading and way (where it moves; None = still) in radians (0 = +z, pi/2 = +x); state: bot_moves.py"""
    return (
        varint(i)
        + b"\x6a\x01\xff"
        + varint(2 * n + 1)
        + b"\0"
        + zz(ms)
        + heading_bytes(heading, way, pitch)
        + struct.pack("<3f", *pos)
        + b"\0" * 12
        + zz(max(0, health))
        + bytes([state])
        + b"\x7f"
        + bytes([len(actions)])
        + b"".join(actions)
        + bytes([0x81 if n else 0x80])
    )
    # last byte: 7 bits = how many orders back it depends on, high bit = confirmed. The queue (controller+0x6f0) only starts with order 0
    # without dependency; then each one depends on the previous. Otherwise they pile up unused and at ~1000 the game hangs up (DELTA-42)


def reloads(i, left, reserve):
    """op17: the agent reloads the weapon in its hands"""
    return varint(i) + b"\2" + varint(0x41001) + b"\4\4" + zz(left) + zz(reserve) + b"\0"


def agent_health(i, v):
    return varint(i) + b"\2\x10\2" + zz(v) + zz(v)


STREAKS = "9F7DE20C6509D38D00033101F5E75292"  # the statistic of the game: kills without dying


def op24(i, n):
    """a statistic of the match (i = its index): with that of the kills without dying, the game shows the counter"""
    return b"\1" + varint(i) + varint(n) + b"\0\0"


class Human:
    """a real player, as bots, abilities and the others see them. wound(n) = takes health from them, returns True if they die"""

    def __init__(self, u=SELF, i=2, team=0, title="Player", pos=None, lives=None, wound=None, yaw=None, healing=None, extra=None):
        self.u, self.i, self.team, self.title = u, i, team, title
        self.pos, self.lives, self.wound = pos, lives, wound
        self.yaw = yaw or (lambda: 0)
        self.healing = healing or (lambda n: None)
        self.extra = extra or (lambda n: None)
        self._streak = 0
        self.counts = lambda n: None  # their game shows how many they have brought down without dying
        self.guard = 0
        self.helped = {}  # health given and damage stopped that have had no points yet
        self.is_mine = (
            weapons.M4,
            False,
            None,
            False,
        )  # their kills in a row; next notice for defending; what the last hit was made with, whether it was in the head, the ability, and whether it was a blow
        self.attacker = None
        self.hit_by = None  # until it is told to their game: (who, weapon, from where, whether it is a burn)
        self.touched = {}  # where whoever just hit them is; who hit them and when
        self.announcer = self.medals = self.ultra = self.voice = None
        self.hidden = lambda bot: False
        self.faction = None
        self.clock = lambda others=False: 1  # one that their game, or those of the others, has not seen yet
        self.health = 100
        self.rearms = lambda: None  # their session gives them the weapon of the mode
        self.kills = lambda: None  # and the health of the cheat, when they bring somebody down

    @property
    def streak(self):
        """how many they have brought down without dying"""
        return self._streak

    @streak.setter
    def streak(self, n):
        n != self._streak and self.counts(n)
        self._streak = n


class Bot:
    """team 0 = yours, 1 = the rival. g = Bots (the group)"""

    def __init__(self, g, team, faction, order=0):
        self.g, self.team, self.fac, self.order_count = g, team, faction, order
        self.u = self.i = self.pos = None
        self.placed = False
        self.health = 0
        self.dead = 0
        self.stunned = 0
        self.claws = False  # it does not shoot: it goes for the closest one and touches them
        self.given = None  # the weapon the mode has given it
        self.n = -1
        self.heading = self.pitch = 0.0
        self.moves = Moves()
        self.mind = bot_mind.Mind(LEVEL)
        self.last = self.think = self.hurt = 0
        self.ms = 0  # clock of its orders
        self.shown = None  # where the last one left it: place, heading and pitch
        self.clean()

    def arm_yourself(self, given=None):
        """the weapon given by the mode, or a random one"""
        self.given = given
        self.weapon = given or WEAPON or random.choices(list(weapons.BOTS), weapons.BOTS.values())[0]
        f = weapons.sheet(self.weapon)
        self.attachments = attachments.official(self.weapon)
        self.aim = Aim(LEVEL, self.weapon, self.attachments)
        self.ranges = REACH * {"Shotgun": 0.6, "SniperRifle": 1.8, "Rifle": 1.5}.get(f["group"], 1)
        self.likes = STANDS_BACK.get(f["group"], 14)

    def clean(self):
        self.route = []
        self.meta = None
        self.plan = 0
        self.seen = 0
        self.aim_at = None
        self.con = self.fires_from = None  # the ability it kills with, and the device that fires for it
        self.bomb = time.time() + random.uniform(8, 35)
        self.hunt = self.patrol = self.zone = self.side = None  # target = (key, position, blow); seen = since when they see it
        self.alert = None  # (where something was heard, until when it looks there)
        self.rest = 0  # until when it does not move in a fight
        self.ducks = False
        self.drift = 0.0  # degrees per second at which the target crosses
        self.moves = Moves()
        self.mind.clean()

    fitted = staticmethod(attachments.official)

    walks = property(lambda self: self.moves.way is not None)

    def still(self):
        self.moves.way, self.moves.state, self.moves.speed = None, bot_moves.STANDS, 0.0

    def alive(self):
        return self.placed and self.health > 0

    def spawn_point(self):
        x, y, w, g = self.g.zones.spawn_point(self.team, self.order_count + (not self.team))  # the first attack one is left free: it is usually yours
        nav = self.g.nav
        if nav and nav.ground([x, y, w])[0] in nav.traps:  # on top of an object: a person jumps off, a bot would stay there
            x, y, w = nav.nearest([x, y, w], lambda p: True) or (x, y, w)
        return [x, y + 0.1, w], math.radians(g)

    def create(self, pos=None, yaw=None):
        """on spawn and respawn. Keeps identity, faction and name: it is the same row of the scoreboard"""
        if pos is None:
            pos, yaw = self.spawn_point()
        self.take_off()
        g = self.g
        what = "teammate" if not self.team else "rival"
        fresh = self.u is None
        if fresh:
            self.arm_yourself()
        if fresh:
            self.who = self.fac if self.fac in CLOTHING else random.choice(OF_BOTS)
            used = [(b.who, b.clothes) for b in g.L if b.u]  # -1 = a random faction
            self.clothes = min(range(len(CLOTHING[self.who])), key=lambda r: (used.count((self.who, r)), random.random()))
            n = NAMES[self.who][self.clothes]  # the least repeated character
            k = used.count((self.who, self.clothes))
            self.title = n if not k else f"{n} {k + 1}"
            self.ability_id = random.choice(ABLE.get(self.who, (None,)))
            self.human_time = time.time() + random.uniform(8, 30)
            self.i = g.uid_table()
            self.u = "5844454649414E54%016X" % random.randrange(1 << 40, 1 << 48)
            self.account = bot_account(self.u, self.title)
            f = FAC[str(self.who)]
        i = self.i
        if fresh:
            g.send(26, op26([self.u, (f["skills"] or FAC["0"]["skills"])[0], f["characters"][0]["uid"], ANNOUNCER]), "op26 " + what)
        g.fresh(i)
        self.red = []
        place = lambda op, b, t: (self.red.append((op, b)), g.send(op, b, t))  # net = for whoever arrives later (room.py)
        number = random.randrange(1000, 30000)
        body = lambda q=None: (
            op32(
                pos,
                yaw,
                i,
                number,
                100,
                g.scoreboard.side(self.team, q) if g.scoreboard else self.team,
                self.who,
                i + 1,
                i + 2,
                i + 3,
                self.account,
                self.title,
            )
        )
        self.red.append((32, body))
        stop(g.send, 32, body, f"op32 {what} at {[round(v, 1) for v in pos]}")
        self.placed = True
        self.health = 100
        given = g.zones.arms(self.u, self.team) if g.zones.RULES else None
        if given != self.given:
            self.arm_yourself(given)
        self.touched = {}
        self.stunned = 0
        # without seeing, shooting or walking until that time (abilities); slowed: walks with difficulty
        self.slowed = 0
        self.pos = list(pos)
        self.firm, self.air = None, False  # the last place where it stood on the ground; halfway up or down a jump
        self.heading, self.pitch = yaw, 0.0
        self.aim = Aim(LEVEL, self.weapon, self.attachments)
        self.n = -1
        self.ms, self.last, self.shown = 0, time.time(), None
        self.clean()
        new_uid = lambda: "5844454649414E54%016X" % random.randrange(1 << 40, 1 << 48)
        j = g.uid_table()
        g.send(26, op26([CLOTHES or CLOTHING[self.who][self.clothes], new_uid()]), f"op26 clothes of {what}")
        place(153, op153(self.i, j + 1, j, 2), f"op153 clothes of {what}")
        self.carries()
        self.i_mat = g.uid_table()
        g.send(26, op26([MATERIAL]), "op26 material of the impact")
        self.k = 0
        if g.scoreboard:
            g.scoreboard.join_up(self.u, self.i, self.title, self.team, self.account)

    def carries(self):
        """its weapon, into the hand"""
        j = self.g.uid_table()
        self.i_arma = (j + 1, j)
        a, b = mounted_weapon(self.i, j, self.weapon, self.attachments, lambda: "5844454649414E54%016X" % random.randrange(1 << 40, 1 << 48))
        self.g.send(26, a, "op26 weapon of a bot")
        self.red = [*self.red[:2], (153, b)]
        self.g.send(153, b, f"op153 {self.title} carries {weapons.title(self.weapon)}")

    def take_off(self):
        if self.placed:
            self.g.send(79, b"\1" + varint(self.i), "op79 removes a bot")
        self.placed = False
        self.health = 0

    def blow(self, d, since=None, who=None):
        """they were hit from that point. Returns True if they die"""
        if not self.alive():
            return False
        if who is not None:
            self.touched[who] = time.time()
        if self.g.zones.RULES:
            d = self.g.zones.hurts(self.u, self.team, d)
        self.health = max(0, self.health - d)
        self.hurt = time.time()
        self.g.send(17, agent_health(self.i, self.health), f"op17 bot {self.i} health {self.health}")
        if self.health:
            if since and not self.seen:
                self.hunt = (list(since), time.time() + 8)  # goes after whoever hit them
                self.alert = (list(since), time.time() + 2)
                if random.random() < TRICKS[LEVEL - 1]:
                    self.throw_down(time.time())
            return False
        self.dead = time.time()
        self.still()
        self.order()
        if self.g.scoreboard:
            self.g.scoreboard.stage(self.u, DEAD)
        left = self.g.zones.leaves(self) if self.g.zones.RULES else (self.weapon, self.attachments)
        if self.g.drop and left:
            self.g.drop(left[0], self.pos, left[1])
        return True

    def healing(self, n):
        self.health = min(100, self.health + n)
        self.g.send(17, agent_health(self.i, self.health), f"op17 heals the bot {self.i}: {self.health}")

    def goal(self):
        """where to go: where an enemy was last seen (or where the shot came from), a zone that is not theirs or is being taken, or on patrol"""
        t = time.time()
        g = self.g
        refuge = self.mind.hiding(self, t)
        if refuge:
            return refuge
        first = g.zones.wants(self.pos, self.team, self.u)
        if first and (not self.hunt or t > self.hunt[1] or g.zones.insists(self.u)):
            return list(first)
        Z = [z for z in g.zones.Z if not z.get("locked")] or g.zones.Z[:1]
        busy = self.zone and self.team != self.zone[0]["owner"] and inside(self.zone[0], self.pos)  # taking it comes first
        if self.hunt and not busy and t < self.hunt[1] and math.dist(self.hunt[0], self.pos) > 2:
            return self.hunt[0]
        if not busy or self.hunt and t > self.hunt[1]:
            self.hunt = None
        if not Z:  # a mode without zones: it looks for the others
            if not self.patrol or t > self.patrol[1] or math.dist(self.patrol[0], self.pos) < 2:
                E = [e[1] for e in g.enemies(self)]
                q = min(random.sample(E, min(2, len(E))), key=lambda p: math.dist(p, self.pos)) if E else None
                n = g.nav
                self.patrol = ((n and q and n.random_point(q, 18)) or q or list(self.pos), t + random.uniform(8, 14), None)
            return self.patrol[0]
        F = [z for z in Z if z["owner"] != self.team or self.threatened(z)]
        if self.keeps(Z, F):
            F = [z for z in F if z["owner"] == self.team]
        if F:  # the closest one, counting the teammates already on their way
            if not self.zone or not any(z is self.zone[0] for z in F):
                crowding = lambda z: sum(1 for b in g.L if b is not self and b.team == self.team and b.alive() and b.zone and b.zone[0] is z)
                z = min(F, key=lambda z: math.dist(z["pos"], self.pos) + 30 * crowding(z))
                self.zone = [z, self.spot(g.footing(z), 3.5), 0]
                self.side = self.way_round(self.zone[1], t) if self.order_count % 3 == 1 else None
            if self.side:
                if t < self.side[1] and math.dist(self.side[0], self.pos) > 4:
                    return self.side[0]
                self.side = None
            if math.dist(self.zone[1], self.pos) < 1:  # there: it does not stand on the same spot all the time
                if not self.zone[2]:
                    self.zone[2] = t + random.uniform(1.5, 4)
                elif t > self.zone[2]:
                    z = self.zone[0]
                    q = self.spot(g.footing(z), 4)
                    self.zone = [z, q if inside(z, q) else self.zone[1], 0]
            return self.zone[1]
        self.zone = None
        if not self.patrol or t > self.patrol[1]:
            mine = [z for z in Z if z["owner"] == self.team] or Z
            others = lambda z: sum(1 for b in g.L if b is not self and b.team == self.team and b.alive() and b.patrol and b.patrol[2] is z)
            z = min(mine, key=lambda z: (others(z), random.random()))
            self.patrol = (self.spot(g.footing(z), 9), t + random.uniform(6, 14), z)
        return self.patrol[0]

    def threatened(self, z):
        """a zone of theirs that the others are taking, or left halfway"""
        return z["owner"] == self.team and (z.get("capture", NOBODY) not in (NOBODY, self.team) or 0 < z.get("prog", 1) < 1)

    def keeps(self, Z, F):
        """one of every three stays with the zones they hold, if there are others to take the rest"""
        mates = sum(1 for b in self.g.L if b.team == self.team)
        return self.order_count % 3 == 2 and mates > 2 and len(Z) > 1 and any(z["owner"] == self.team for z in Z)

    def way_round(self, goal, t):
        """a place to one side of the straight way, to arrive from somewhere else: (point, until when) or None"""
        n, d = self.g.nav, math.dist(goal, self.pos)
        if not n or d < 25:
            return None
        middle = [(a + b) / 2 for a, b in zip(self.pos, goal)]
        x, z = (goal[2] - self.pos[2]) / d, (self.pos[0] - goal[0]) / d
        s = random.choice((-1, 1)) * random.uniform(0.25, 0.4) * d
        i, q = n.ground([middle[0] + x * s, middle[1], middle[2] + z * s], 6)
        return (q, t + d / 4 + 6) if i is not None and i not in n.traps else None

    def spot(self, p, radius):
        """a walkable point near p reachable in a straight line from p, so that they do not pile up"""
        n = self.g.nav
        for _ in range(4):
            q = n and n.random_point(p, radius)
            if q and abs(q[1] - p[1]) < 1.5 and n.straight(p, q):
                return q
        return list(p)

    def order(self, point=None, steps=1):
        """what it has done in that many steps of EVERY seconds, an order for each; with a point, it also shoots there"""
        t = time.time()
        A = []
        for kind in self.moves.take_gestures(t):
            self.k += 1
            A.append(gesture(self.k, kind))
        p = [self.pos[0], self.pos[1] + self.moves.lift(t), self.pos[2]]
        if point:
            self.k += 1
            o = (p[0] + math.sin(self.heading) * 0.6, p[1] + 1.45, p[2] + math.cos(self.heading) * 0.6)
            A.append(shot(self.i, *self.i_arma, self.i_mat, self.k, o, point))
        m = self.moves
        q, h, v = self.shown if self.shown and math.dist(self.shown[0], p) < 2 * steps else (p, self.heading, self.pitch)
        for j in range(1, steps + 1):
            f, end = j / steps, j == steps
            self.n += 1
            self.ms += round(bot_moves.EVERY * 1000)
            self.g.send(
                3,
                op3(
                    self.i,
                    self.n,
                    self.ms,
                    [a + (b - a) * f for a, b in zip(q, p)],
                    h + bot_moves.apart(self.heading, h) * f,
                    m.state,
                    self.health,
                    A if end else (),
                    m.way,
                    v + (self.pitch - v) * f,
                ),
                f"op3 the bot shoots {self.i}" if point and end else None,
            )
        self.shown = p, self.heading, self.pitch

    def sees(self, me):
        """sees it: near, ahead and with nothing in between. Without the walls of the map, in a straight line over walkable ground, or almost"""
        d = math.dist(me, self.pos)
        nav = self.g.nav
        if d > self.ranges or abs(me[1] - self.pos[1]) > (UP_OR_DOWN if nav and nav.walls else 4):
            return False
        g = (math.atan2(me[0] - self.pos[0], me[2] - self.pos[2]) - self.heading + math.pi) % (2 * math.pi) - math.pi
        if not self.seen and d > 5 and abs(g) > math.radians(75) and not self.hunt:
            return False  # not from behind, unless already looking for it
        if nav and nav.walls:
            return nav.shows(self.pos, me)
        if d < 2.5 or not nav or nav.straight(self.pos, me):
            return True
        c = nav.route_to(self.pos, me, 1.1 * d + 2) if d < 12 else None
        return bool(c) and sum(map(math.dist, c, c[1:])) < 1.08 * d + 0.5

    def look(self, t):
        """four times per second: who they see. Stays with the same target while in sight"""
        E = self.g.enemies(self)
        if not any(math.dist(e[1], self.pos) < self.ranges for e in E):
            E += self.g.devices(self)  # nobody near: what they have left there
        E = sorted(E, key=lambda e: (not (self.aim_at and self.seen and e[0] == self.aim_at[0]), math.dist(e[1], self.pos)))
        if t < self.stunned:
            self.seen = 0
            return
        for e in E[:3]:
            if self.sees(e[1]) and not self.g.cover(self.pos, e[1]) and not self.g.hidden(self, e[0]):
                if not self.seen or e[0] != self.aim_at[0]:
                    self.seen = t
                    self.rest = 0
                    self.g.warn(self, e[1])
                self.aim_at = e
                self.hunt = (list(e[1]), t + 8)
                return
        if self.seen:
            self.mind.loses(self, t)
        self.seen = 0
        if self.hunt and not E:
            self.hunt = None

    def advance(self, dt):
        """a step towards the goal along the mesh, or in a straight line without one"""
        m = self.goal()
        t = time.time()
        if m and (m != self.meta or not self.route and math.dist(m, self.pos) > 2 and t - self.plan > 3):
            self.meta, self.plan = m, t
            self.g.ask(self, m)  # until it arrives, it goes on with the route it had
        self.walk(dt, t)

    def walk(self, dt, t, facing=None):
        """a step along its route. facing = where it looks meanwhile; without it, where it goes"""
        nav, m = self.g.nav, self.moves
        q = self.route[0] if self.route else None
        ahead = math.dist(self.pos, q) if q else 0
        length = ahead + (math.dist(q, self.route[-1]) if q else 0)
        way = math.atan2(q[0] - self.pos[0], q[2] - self.pos[2]) if q else self.heading
        if self.claws:
            facing = None  # only its prey matters
        elif facing is None and self.alert and not self.air:
            if t < self.alert[1]:
                facing = math.atan2(self.alert[0][0] - self.pos[0], self.alert[0][2] - self.pos[2])
            else:
                self.alert = None
        if facing is None and q and not self.air and not self.claws:
            aside = self.mind.aside(t)
            facing = None if aside is None else way + aside
        off = abs(apart(way, self.heading))
        if facing is not None:
            wanted = bot_moves.RUN if off < math.radians(40) else bot_moves.SIDEWAYS
        elif self.air or (length > 4 or self.claws) and off < math.radians(45):
            wanted = bot_moves.SPRINT
        else:
            wanted = bot_moves.RUN
        remains = m.pace(wanted * SPEED * (0.4 if t < self.slowed else 1) if q else 0, dt)
        done, before = 0.0, self.pos
        while self.route and remains > 1e-4:  # no > 0: the rest can end up as a tiny number and never finish
            q = self.route[0]
            dx, dy, dz = q[0] - self.pos[0], q[1] - self.pos[1], q[2] - self.pos[2]
            d = math.hypot(dx, dz)
            if d < (0.8 if len(self.route) == 1 else 0.3):
                self.route.pop(0)
                continue
            p = min(1, remains / d)
            self.pos = [self.pos[0] + dx * p, self.pos[1] + dy * p, self.pos[2] + dz * p]
            remains -= d * p
            done += d * p
        if done > 1e-3:
            way = math.atan2(self.pos[0] - before[0], self.pos[2] - before[2])
        self.heading = towards(self.heading, way if facing is None else facing, bot_moves.TURNS * dt)
        self.pitch *= 0.8 ** (dt / 0.05)
        m.moved(t, done, way)
        if done and nav:  # feet on the ground: there can be a slope or stairs between two points
            i, g = nav.ground(self.pos, 0.6)
            air = i is None and bool(self.route)
            if air and not self.air:  # up to the next point
                m.jump(t, max(bot_moves.JUMP_LASTS, math.dist(self.pos, self.route[0]) / max(m.speed, bot_moves.RUN)))
            self.air = air
            if i is not None:
                self.pos[1] = g[1]
                self.firm = list(self.pos)
        if facing is None and not self.air and m.state == bot_moves.SPRINTS and t >= m.sliding_again and random.random() < TRICKS[LEVEL - 1] * dt / 2:
            self.throw_down(t)

    def throw_down(self, t):
        """a slide, if it is sprinting with nothing in the way"""
        q = self.route[0] if self.route else None
        if (
            q
            and not self.air
            and self.moves.state == bot_moves.SPRINTS
            and math.dist(self.pos, q) > bot_moves.SLIDE_LENGTH + 1
            and abs(q[1] - self.pos[1]) < 0.6
        ):
            self.moves.slide(t)

    def fight(self, dt, t):
        """faces its target, moves to one side and the other, and shoots when the aim is on it. Returns the point it shoots at, or None"""
        password, me, give = self.aim_at
        d = math.dist(me, self.pos)
        facing = math.atan2(me[0] - self.pos[0], me[2] - self.pos[2])
        self.heading = towards(self.heading, facing, math.radians(TURNS[LEVEL - 1]) * dt)
        off = abs(apart(facing, self.heading))
        if self.route and t >= self.rest:
            h = self.heading
            self.walk(dt, t, facing)
            self.heading = h  # it turns at the pace of its aim
        else:
            self.route = []
            if t >= self.rest and not self.ducks:
                self.next_place(t, me, d)
            elif t >= self.rest:
                self.ducks = False  # up again, and to another place
            self.still()
            if self.ducks:
                self.moves.crouch()
        self.pitch = math.atan2(me[1] - self.pos[1] - 0.4, max(d, 0.5))
        if self.g.bombs and t > self.bomb and t - self.seen > 0.8 and 8 < d < 20:
            self.bomb = t + random.uniform(25, 50)
            self.g.grenade(self, me)
            self.aim.ready = t + 0.6  # with_ = weapon of the kill if it is not their own
        if self.moves.slides is not None or off > math.radians(6) or not self.aim.can(t, t - self.seen):
            return None
        first = self.aim.left == self.aim.clip
        harm, head, x, y = self.fire(t, d, self.aim.error(t - self.seen, self.walks, self.drift))
        if first:
            self.g.heard(self.team, self.pos)
        point = (me[0] + math.cos(facing) * x, max(me[1], me[1] + CHEST + y), me[2] - math.sin(facing) * x)
        if harm:
            give(harm, self)
            self.g.passives.lights(self, password, self.weapon)
        return point

    def fire(self, t, d, error):
        r = self.aim.fire(t, d, error, self.g.passives.helmet(self.aim_at[0]))
        self.g.minimap and not silenced(self.weapon, self.attachments) and self.g.minimap.shot(self.u)
        if self.aim.left == self.aim.clip:
            self.shows_reload(0)
        return r

    def shows_reload(self, left):
        self.g.send(17, reloads(self.i, left, 5 * self.aim.clip), None)

    def calm(self, dt, t):
        """nobody in sight: it reloads, waits for whoever has gone out of sight, or goes on"""
        if self.aim.left < 0.6 * self.aim.clip and t > max(self.aim.ready, self.hurt) + 1.5:
            self.shows_reload(self.aim.left)
            self.aim.reload(t)
        refuge = self.mind.hiding(self, t)
        q = self.mind.refuge[2] if refuge and math.dist(refuge, self.pos) < 1 else not refuge and self.mind.watches(t)
        if not q:
            return self.advance(dt)
        self.heading = towards(self.heading, math.atan2(q[0] - self.pos[0], q[2] - self.pos[2]), math.radians(TURNS[LEVEL - 1]) * dt)
        self.route, self.meta = [], None
        self.still()
        if refuge or self.mind.bold < 0.5 and LEVEL > 1:
            self.moves.crouch()
        if not refuge and self.g.bombs and t > self.bomb and 9 < math.dist(q, self.pos) < 20 and random.random() < 0.6 * dt:
            self.bomb = t + random.uniform(25, 50)
            self.g.grenade(self, q)

    def flees(self, dt, t):
        """badly hurt or empty, and not face to face: it goes to where they do not see it. Returns whether it does"""
        me = self.aim_at[1]
        d = math.dist(me, self.pos)
        if self.mind.refuge and d < bot_mind.FAR:
            self.mind.refuge = None  # they have come for it: it fights
        if d < bot_mind.FAR or not self.mind.refuge and not self.mind.hurt(self.health, self.aim.ready - t > 1):
            return False
        if not self.mind.hide(self, self.g.nav, me, t) or math.dist(self.mind.refuge[0], self.pos) < 1:
            self.mind.refuge = None
            return False
        self.advance(dt)
        return True

    def next_place(self, t, me, d):
        """where it moves to in a fight: in sight of its target and near the distance its weapon likes; or it stays a moment"""
        n = self.g.nav
        chance, lasts = PAUSES[LEVEL - 1]
        L = [n.random_point(self.pos, 6) for _ in range(4)] if n and random.random() >= chance else []
        L = [q for q in L if q and abs(q[1] - self.pos[1]) < 1 and n.straight(self.pos, q, None, False) and n.free(self.pos, q, 0.35) and n.shows(q, me)]
        if not L:
            self.rest = t + random.uniform(0.5, 1) * lasts
            self.ducks = d > 6 and random.random() < DUCKS[LEVEL - 1]
            return
        z = self.zone and self.zone[0]
        leaves = lambda q: 8 if z and inside(z, self.pos) and not inside(z, q) else 0
        self.route = [min(L, key=lambda q: abs(math.dist(q, me) - self.likes) + leaves(q))]
        self.meta = None  # afterwards it looks for the way again
        if d > 5 and random.random() < TRICKS[LEVEL - 1]:
            self.moves.jump(t)

    def ability(self, t):
        """uses the one of its faction when it helps"""
        g, q = self.g, self.ability_id
        d = math.dist(self.aim_at[1], self.pos) if self.seen else 0
        if q in ("molotov", "incendiary", "landmine", "drone", "spider", "turret"):
            going = self.seen and t - self.seen > 0.4 and 5 < d < 18
        elif q in ("biovida", "remedy"):
            going = any(b.team == self.team and b.alive() and b.health < 60 and math.dist(b.pos, self.pos) < 5 for b in g.L)
        elif q == "barrier":
            going = self.seen and d > 7 and self.health < 90
        elif q == "cherry":
            going = self.seen and 3 < d < 14
        else:
            going = not self.seen and any(inside(z, self.pos) for z in g.zones.Z)  # wire, defence and intelligence: inside a zone
        if not going:
            return
        self.human_time = t + random.uniform(*ABILITY_DELAY)
        self.aim.ready = max(self.aim.ready, t + 0.5)
        if self.seen:
            self.heading = math.atan2(self.aim_at[1][0] - self.pos[0], self.aim_at[1][2] - self.pos[2])
        g.used_ones = getattr(g, "used_ones", 0) + 1
        g.able(self, q, self.aim_at[1] if self.seen else None)

    def turn(self):
        t = time.time()
        if self.u is None:
            return
        if not self.health:
            if self.g.zones.ONE_LIFE:
                return  # until the next round
            returns = RETURNS or max(3.5, self.g.zones.RESPAWN)
            if t - self.dead >= returns:
                self.create()
            elif self.placed and t - self.dead >= returns - GONE:
                self.take_off()  # the body leaves first: it returns with the same identity
            return
        steps = int((t - self.last) / bot_moves.EVERY)
        if steps < 1:
            return
        if steps > bot_moves.MOST:
            self.ms += (steps - bot_moves.MOST) * round(bot_moves.EVERY * 1000) if self.last else 0
            self.last, steps = t - bot_moves.MOST * bot_moves.EVERY, bot_moves.MOST
        dt = steps * bot_moves.EVERY
        self.last += dt
        if self.g.pvp and self.g.pvp.stage != IN_GAME:
            self.still()
            return self.order(None, steps)  # doors close or match over
        if self.health < 100 and t - self.hurt > HEALS:
            self.hurt += 0.2
            self.health = min(100, self.health + 5)
            self.g.send(17, agent_health(self.i, self.health), None)
        if t < self.stunned:
            self.still()
            self.seen = 0
            return self.order(None, steps)
        self.claws = bool(self.g.zones.RULES) and self.g.zones.claws(self.u, self.team)
        if self.claws:
            self.seen, self.hunt, self.alert = 0, None, None
        elif t >= self.think:
            self.think = t + 0.25
            self.look(t)
            if USED_BY and self.ability_id and self.g.able and t >= self.human_time and (not self.g.zones.RULES or self.g.zones.ABILITIES):
                self.ability(t)
        if self.seen:
            self.follow(dt)
        point = None
        if (self.air or self.moves.slides is not None) and self.route:
            self.walk(dt, t)  # it finishes the jump or the slide before anything else
        elif self.seen:
            point = None if self.flees(dt, t) else self.fight(dt, t)
        else:
            if self.rest:
                self.rest, self.ducks = 0, False
            self.calm(dt, t)
        self.order(point, steps)

    def follow(self, dt):
        """where its target is now, between one look and the next"""
        e = next((e for e in self.g.enemies(self) + self.g.devices(self) if e[0] == self.aim_at[0]), None)
        if not e:
            self.seen = 0
            return
        a, b = (math.atan2(p[0] - self.pos[0], p[2] - self.pos[2]) for p in (self.aim_at[1], e[1]))
        k = 0.8 ** (dt / 0.05)
        self.drift = k * self.drift + (1 - k) * math.degrees(abs(apart(b, a))) / max(dt, 0.01)
        self.aim_at = e


class Bots:
    """send(op, body, text or None); table() = size of the UID table; zones = Capture; where() = your position; you_live() = you are alive;
    damage(n) = takes n of your health (the server does it). Call turn() often."""

    devices = staticmethod(lambda bot: [])  # Effects: those of its rivals that it can break, as enemies() gives people
    grenade = drop = able = None  # Effects: a bot throws one at that point; the weapon of the dead falls to the ground

    def __init__(
        self,
        send,
        uid_table,
        zones,
        where,
        you_live,
        damage,
        pvp,
        nav,
        rivals=1,
        allies=0,
        rival_factor=-1,
        ally_factor=-1,
        thread=True,
        scoreboard=None,
        announcer=None,
        H=None,
    ):
        self.cover = lambda a, b: False  # effects.py changes it: something blocks the view
        self.H = [Human(pos=where, lives=you_live, wound=damage)] if H is None else H
        self.scoreboard = scoreboard  # H = the real players (the room passes its list)
        if announcer:
            self.H[0].announcer = announcer
        self.Q = queue.Queue() if thread else None  # long routes take tenths of a second: in their own thread
        if thread:
            threading.Thread(target=self.compute, daemon=True).start()
        self.send, self.uid_table, self.pvp = send, uid_table, pvp
        self.kind = {1: rival_factor, 0: ally_factor}
        self.minimap = None  # the room puts it
        self.L = [Bot(self, 1, rival_factor, i) for i in range(rivals)] + [Bot(self, 0, ally_factor, i) for i in range(allies)]
        if zones.RULES:
            for b in self.L:
                b.team = zones.joins()
        self.waiting = []
        self.answers = []  # emojis of those who have died: (when, who, which)
        self.t = 0
        self.passives = Passives(self)
        self.place(zones, nav)

    def place(self, zones, nav):
        self.zones, self.nav = zones, nav
        zones.on_taking = self.take
        zones.living = lambda: [(b.u, b.team, b.pos) for b in self.L if b.alive()] + [(h.u, h.team, p) for h in self.H if h.lives() for p in [h.pos()] if p]
        zones.index = lambda u, q: AGENT if q and q.u == u else next((x.i for x in (*self.L, *self.H) if x.u == u), None)
        zones.picks = self.did
        zones.rearms, zones.strikes = self.rearms, self.strikes
        zones.converts = lambda *a: self.converts(*a)
        zones.signs = lambda u, what: self.signs(u, what)
        zones.nav = nav
        zones.players = lambda: {h.u for h in self.H}
        zones.standing = lambda: [(b.u, b.team) for b in self.L if b.alive() or b in self.waiting] + [(h.u, h.team) for h in self.H if h.lives()]
        zones.people = lambda e: [b.pos for b in self.L if b.team == e and b.alive()] + (
            [p for h in self.H if h.team == e and h.lives() for p in [h.pos()] if p] if self.room else []
        )

    def fresh(self, i):
        pass

    room = False  # with a room, capture.py counts the players through here; without it, through its where()
    medals = property(lambda s: s.H[0].medals, lambda s, v: setattr(s.H[0], "medals", v))  # the match of a single player
    announcer = property(lambda s: s.H[0].announcer)
    streak = property(lambda s: s.H[0].streak)
    attacker = property(lambda s: s.H[0].attacker)

    def human(self, u):
        return next((h for h in self.H if h.u == u), None)

    @property
    def bombs(self):
        """whether they carry grenades"""
        return self.grenade and (not self.zones.RULES or self.zones.ABILITIES)

    def hidden(self, bot, u):
        h = self.human(u)
        return bool(h) and h.hidden(bot)

    def adjust(self, n0, n1):
        """how many bots in each team: they leave their place to the players who come in and take it back when they go"""
        rules = self.zones.RULES
        for e, n in ((1, n0 + n1),) if rules else ((0, n0), (1, n1)):
            L = [b for b in self.L if rules or b.team == e]
            for b in L[max(0, n) :]:
                b.take_off()
                self.L.remove(b)
                self.waiting = [x for x in self.waiting if x is not b]
                if self.scoreboard and b.u:
                    self.scoreboard.outside(b.u)
            for k in range(len(L), n):
                b = Bot(self, self.zones.joins() if rules else e, self.kind[e], k)
                self.L.append(b)
                self.t and self.waiting.append(b)

    def create(self, delay=0, first=True):
        """all at their spawn, one by one so as not to flood the game. delay = seconds until the first; first = first round: what they did starts from zero"""
        gone = [b for b in self.L if b.placed]
        for b in gone:
            b.take_off()
        self.waiting = list(self.L)
        self.t = time.time() + max(delay, GONE if gone else 0)
        for h in self.H if first else ():
            h.streak = 0
            h.touched = {}
            if h.announcer:
                h.announcer.zero()
            if h.medals:
                h.medals.zero()
            if h.voice:
                h.voice.zero()
            if h.ultra:
                h.ultra.zero()

    def footing(self, z):
        """a spot of the zone where one can stand: the middle of some is over an object"""
        if "footing" not in z:
            z["footing"] = z["pos"]
            i = self.nav and self.nav.ground(z["pos"])[0]
            if self.nav and (i is None or i in self.nav.traps):
                z["footing"] = self.nav.nearest(z["pos"], lambda p: inside(z, p)) or z["pos"]
        return z["footing"]

    def ask(self, b, m):
        if not self.nav:
            b.route = [m]
        elif self.Q:
            self.Q.put((b, b.u, list(b.pos), m, self.nav))
        else:
            self.route(b, b.u, b.pos, m, self.nav)

    def route(self, b, u, pos, m, nav):
        if b.u != u or b.meta != m:
            return  # already going somewhere else
        c = nav.route_to(pos, m) or b.firm and nav.route_to(b.firm, m)  # stopped halfway up a jump, the closest ground can lead nowhere
        if not c and nav.ground(pos)[0] in nav.traps:  # on top of something without a way down in the mesh
            out = nav.nearest(pos, lambda p: True)
            c = out and [list(pos), out] + (nav.route_to(out, m) or [])[1:]
        if b.u == u and b.meta == m:
            while c and len(c) > 2 and nav.straight(b.pos, c[2], None, False):
                c.pop(1)  # it has kept walking meanwhile
            b.route = c[1:] if c else []

    def compute(self):
        while True:
            try:
                self.route(*self.Q.get())
            except Exception:
                pass  # a failed route is asked for again after 3 s

    def enemies(self, b):
        """[(key, position, blow(damage, who))]"""
        o = []
        for h in self.H:
            p = h.pos() if h.team != b.team and h.lives() else None
            if p:
                o.append((h.u, p, lambda d, q, h=h: self.hits(q, h, d)))
        for x in self.L:
            if x.team != b.team and x.alive():
                o.append((x.u, x.pos, lambda d, q, x=x: x.blow(d, q.pos, q.u) and self.falls(x, q)))
        return o

    def burnt(self, who, u, d, weapon):
        """u is burning since a bullet of who"""
        if not isinstance(who, Bot):
            self.yours(u, d, weapon, who=who, burn=True)
            return
        x = self.passives.person(u)
        if isinstance(x, Bot):
            x.blow(d, None, who.u) and self.falls(x, who)
        else:
            self.hits(who, x, d, True)

    def hits(self, q, h, d, burn=False):
        """bot q hits player h, itself or with a device of its own"""
        h.attacker = q.pos
        h.hit_by = q.u, q.con or q.weapon, q.fires_from or q.pos, burn
        if h.wound(d):
            self.note_down(q.u, h.u)

    def heard(self, team, pos):
        """a shot of that team: the bots of the other one that are near turn round"""
        t = time.time()
        for b in self.L:
            if b.team != team and b.alive() and not b.seen and math.dist(b.pos, pos) < HEARS and not b.alert:
                b.alert = (list(pos), t + 1.5)

    def warn(self, who, pos):
        """a bot has found somebody: its teammates around look there too"""
        t = time.time()
        for b in self.L:
            if b is not who and b.team == who.team and b.alive() and not b.seen and math.dist(b.pos, who.pos) < 12:
                b.alert = (list(pos), t + 1.5)

    def note_down(self, killer, dies, x=None):
        """a kill. x = bot that dies, if it is a bot: whoever hit it recently gets the assist"""
        F = self.scoreboard
        p = 100
        k, v = self.human(killer), self.human(dies)  # k = player who kills, v = player who dies
        if v:
            v.streak = 0
        where = x.pos if x else v and v.pos()
        self.zones.falls(dies, (x or v).team if x or v else 0, where)
        touched = x.touched if x else v.touched if v else {}
        title = x.title if x else v.title if v else ""
        for h in self.H:
            if h.medals:
                m = h is k
                h.medals.kill(
                    m,
                    math.dist(where, h.pos() or where) if m and where and not h.is_mine[2] and not h.is_mine[3] else None,
                    m and h.is_mine[1],
                    h.streak + 1 if m else 0,
                )
            if h.voice and h is v:
                h.voice.dies(killer)
            if h.voice and h is k and killer != dies:
                d = math.dist(where, h.pos() or where) if where and not h.is_mine[2] else None
                h.voice.kill(dies, h.streak + 1, d, h.is_mine[1], h.is_mine[3])
            elif h.voice:
                h.voice.other()
        if k:
            k.streak += 1
            k is v or k.kills()
            if k.is_mine[3] and hasattr(k, "ef"):
                k.ef.refreshes()
            z = next((z for z in self.zones.Z if inside(z, where)), None)
            B = []
            if x and x.seen and x.aim_at and x.aim_at[0] != k.u:
                B.append(SAVIOUR)  # was shooting at a teammate
            if z and z["owner"] != NOBODY:
                B.append(DEFENSIVE if z["owner"] == k.team else OFFENSIVE)
            if k.streak >= 3:
                B.append(STREAK)
            if k.announcer:
                p = k.announcer.grant(KILL, title, B)
            if k.ultra:
                k.ultra.add("Kill")
                for bonus, event in ((OFFENSIVE, "KillOffensiveBonus"), (DEFENSIVE, "KillDefensiveBonus")):
                    bonus in B and k.ultra.add(event)
        if x and where:
            self.avenge(x, k.pos() if k else next((b.pos for b in self.L if b.u == killer), None))
        if F:
            F.kill(
                killer,
                dies,
                k.is_mine[0] if k else next((b.con or b.weapon for b in self.L if b.u == killer), weapons.M4),
                bool(k) and k.is_mine[1],
                where,
                k.is_mine[2] if k else None,
                k.is_mine[3] if k else any(b.u == killer and b.claws for b in self.L),
                {x.u: x.ms + 1} if x else v and {None: v.clock(True), dies: v.clock()},
            )
            F.add_up(killer, kills=1, points=p)
            F.add_up(dies, deaths=1)
            for u, t in touched.items():
                if u == killer or time.time() - t >= 10:
                    continue
                h = self.human(u)
                if h and h.medals:
                    h.medals.assisted()
                if h and h.ultra:
                    h.ultra.add("DamageAssist")
                F.add_up(u, assists=1, points=h.announcer.grant(ASSIST, title) if h and h.announcer else 50)
            if self.zones.RULES:
                b = next((b for b in self.L if b.u == killer), None)
                how = (k.is_mine[0] if not k.is_mine[2] else None, k.is_mine[3]) if k else (b and not b.con and b.weapon, False)
                self.zones.killed(killer, dies, *how)
                self.pvp.counts()
        if v:
            v.touched = {}
        emoji = x and F and bot_mind.answer(bool(k) and k.is_mine[1])
        if emoji:
            self.answers.append((time.time() + random.uniform(0.9, 2.2), x.u, emoji))

    # --- the modes with RULES
    def rearms(self, u):
        """that one carries now the weapon the mode says"""
        b = next((b for b in self.L if b.u == u), None)
        h = self.human(u)
        if b and b.alive():
            b.arm_yourself(self.zones.arms(u, b.team))
            b.carries()
        elif h:
            h.rearms()

    def strikes(self, u, v, d):
        """u touches v"""
        b = next((b for b in self.L if b.u == u), None)
        if not b:
            h = self.human(u)
            return h and self.yours(v, d, self.zones.arms(u, h.team), who=h, melee=True)
        give = next((e[2] for e in self.enemies(b) if e[0] == v), None)
        if give:
            b.con = b.fires_from = None
            b.moves.jump(time.time())  # what is seen of the blow
            give(d, b)

    def converts(self, u, team, appears=False):
        """to the other team. appears = whoever is alive goes to its spawn"""
        x = next((b for b in self.L if b.u == u), None) or self.human(u)
        self.scoreboard.J[u]["team"] = team
        if x:
            x.team = team
            x.touched = {}
        self.scoreboard.send_to(u)
        if appears and isinstance(x, Bot) and x.alive():
            x.take_off()
            self.waiting.append(x)
            self.t = max(self.t, time.time() + GONE)

    signs = staticmethod(lambda u, what: None)  # the room puts it

    def avenge(self, x, pos):
        """those of its team who were near go for whoever did it"""
        t = time.time()
        for b in self.L if pos else ():
            if b is not x and b.team == x.team and b.alive() and not b.seen and math.dist(b.pos, x.pos) < bot_mind.AVENGES:
                b.alert = (list(pos), t + 2)
                if b.mind.bold > 0.35 and not b.mind.refuge:
                    b.hunt = (list(pos), t + 8)

    def falls(self, x, q):  # a bot kills another
        self.note_down(q.u, x.u, x)
        if self.pvp:
            self.pvp.falls(x.team)

    def take(self, team, inside):  # the team keeps a zone: it counts for those inside
        if not self.scoreboard:
            return
        for b in self.L:
            if b.team == team and b.alive() and inside(b.pos):
                self.scoreboard.add_up(b.u, zones=1, points=200)
        for h in self.H:
            p = h.pos() if h.team == team and h.lives() else None
            if not p or not inside(p):
                continue
            if h.medals:
                h.medals.zone()
            if h.ultra:
                h.ultra.add("Captured")
            self.scoreboard.add_up(h.u, zones=1, points=h.announcer.grant(CAPTURED) if h.announcer else 200)

    def did(self, u, what, times=1):
        """somebody has done something for the objective: points, their notice and their Ultra"""
        h = self.human(u)
        if h and h.announcer:
            h.announcer.grant(what)
        if h and h.ultra and what in CHARGES:
            h.ultra.add(CHARGES[what])
        if self.scoreboard:
            self.scoreboard.add_up(u, points=POINTS[what] * times)

    def helps(self, h, what, amount):
        """a player has given that much health to their team, or stopped that much damage: every so much there are points"""
        n = h.helped.get(what, 0) + amount
        h.helped[what] = n % PIECE
        for _ in range(int(n // PIECE)):
            self.did(h.u, what)

    def yours(self, u, d, weapon=None, head=False, ability_id=None, who=None, melee=False, burn=False):
        """a player (who; the first one if not said) has hit agent u. None = it is neither a bot nor another player"""
        k = who or self.H[0]
        k.is_mine = (weapon or weapons.M4, head, ability_id, melee)
        x = next((b for b in self.L if b.u == u), None)
        v = None if x else self.human(u)
        a = x or v
        if a is None:
            return None
        if a.team == k.team or self.zones.RULES and (self.pvp.stage != IN_GAME or not melee and not ability_id and self.zones.claws(k.u, k.team)):
            return True  # no friendly fire, nor without doors before it begins, nor bullets from whoever only has claws
        if x:
            if x.blow(d, None if burn else k.pos(), k.u):
                self.note_down(k.u, x.u, x)
                if self.pvp:
                    self.pvp.falls(x.team)
        elif v.lives():
            v.attacker = k.pos()
            v.hit_by = k.u, weapon or weapons.M4, k.pos(), burn
            v.touched[k.u] = time.time()
            if v.wound(d):
                self.note_down(k.u, v.u)
        return True

    def targets(self, team=0):
        """whom a player of that team can hit"""
        return {b.u: dict(i=b.i, health=b.health) for b in self.L if b.team != team and b.alive()} | {
            h.u: dict(i=h.i, health=h.health) for h in self.H if h.team != team and h.lives()
        }

    def turn(self):
        if self.waiting and time.time() - self.t > 0.25:
            self.t = time.time()
            self.waiting.pop(0).create()
        for b in self.L:
            b in self.waiting or b.turn()  # whoever waits for their turn does not respawn on their own as well
        self.passives.turn()
        self.minimap and self.minimap.turn()
        while self.answers and self.answers[0][0] <= time.time():
            _, u, emoji = self.answers.pop(0)
            self.scoreboard.reacts(u, emoji)
        for h in self.H:
            if h.announcer:
                h.announcer.turn()
                self.defends(h)

    def defends(self, h):
        """every 5 s inside a zone of theirs"""
        t = time.time()
        p = h.pos() if h.lives() and self.pvp and self.pvp.stage == IN_GAME else None
        if not p or not any(z["owner"] == h.team and not z.get("locked") and inside(z, p) for z in self.zones.Z):
            h.guard = t + 5
        elif t >= h.guard:
            h.guard = t + 5
            n = h.announcer.grant(DEFENDS)
            if self.scoreboard:
                self.scoreboard.add_up(h.u, points=n)
