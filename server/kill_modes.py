"""The modes without zones: whoever brings down more rivals. Team Deathmatch counts the kills. In Hot Shot everybody who falls leaves a bounty on the ground and only
the bounties picked up count: a rival's gives points, a teammate's is only taken away from the others. Whoever picks up several in one life becomes the Hot Shot: each one
is worth more to them and they leave more behind when they fall."""

import itertools
import math
import random
import struct

from server.announcer import BOUNTY
from server.capture import SAFE, Capture, op43_props, op401_props
from server.devices import op25
from server.match_state import IN_GAME
from server.scoreboard import stop, uid_bytes, varint, zz
from server.scripts import MARK

THING = 0x91416ACA  # the object of the game that is picked up
REACH, HEIGHT = 1.5, 2.2  # metres at which it is picked up
STAYS = 60  # seconds on the ground
PICKED_UP, VALUE, SOURCE_TEAM = 19, 20, 24  # places of these values among the shared ones of the game's sheet
TEAMS = itertools.count(2)  # those of the modes where each one has their own
BOTH = 3  # both teams can pick it up
HOT, WORTH, LEAVES = 3, 3, 3  # bounties of one life to become the Hot Shot, what each is worth to them and how many they leave


def op469(i, seconds, on=None, teams=BOTH):
    """an object of the mode that is picked up; seconds = what it lasts, 0 to withdraw it (or, with on, for ever). teams = one bit for each that can"""
    return b"\1" + varint(i) + b"\0" + varint(seconds) + bytes([seconds > 0 if on is None else on]) + varint(12) + bytes([teams, 0]) + b"\0"


def op489(*marked):
    """whom or what the map marks for everybody: (position in the table, team, radius, height, [who attacks it], [who defends it]); only the first two are needed"""
    b = varint(len(marked))
    for i, team, *more in marked:
        radius, height, *sides = more or (0, 0, (), ())
        b += varint(i) + zz(team) + struct.pack("<2f", radius, height) + b"".join(varint(len(L)) + b"".join(map(varint, L)) for L in sides) + b"\0"
    return b


class Deathmatch(Capture):
    KILLS = True

    def charge(self):
        self.roles()

    def __init__(self, *a, **k):
        super().__init__(*a, **k)
        self.marks = 0  # when the diamonds have to be drawn again

    def new_one(self, pos):
        pass  # no zones here

    store = outside = take_off = lambda self: None

    def diamond(self, who):
        """the red diamond of the game over those people, seen from everywhere"""
        t = self.watch()
        if self.paint and t > self.marks:
            for u, _, p in self.living():
                if u in who:
                    self.marks = t + 3
                    self.paint(MARK, p, self.index(u, None), hidden=u)


class FreeForAll(Deathmatch):
    """Everybody against everybody. The game only knows two teams, so each one is told that they are alone in theirs and all the rest are in the other;
    the score is their kills against those of the best of the others"""

    RULES = "alone"
    ALONE = True
    KILLS = False  # they are counted one by one (match_state.py)
    joins = lambda self: next(TEAMS)

    def spawn_point(self, team=0, order=None):
        """as far as possible from everybody, and not where somebody has just appeared"""
        points = self.returns or [p for side in ("attack", "defence") for phase in self.arena[side] for p in phase]
        t = self.watch()
        others = [p for _, e, p in self.living() if e != team and p] + [points[k] for k, at in self.used.items() if t - at < 4 and k < len(points)]
        worth = lambda k: min([SAFE, *(math.dist(points[k][:3], q[:3]) for q in others)]) + random.uniform(0, 8)
        k = max(range(len(points)), key=worth)
        self.used[k] = t
        return points[k]


class HotShot(Deathmatch):
    KILLS = False
    OVERTIME = 0

    def __init__(self, *a, **k):
        super().__init__(*a, **k)
        self.bounties = []  # [position, team of who left it, position in the table, until when]
        self.held = {}  # what each one has picked up in this life
        self.hot = None

    def falls(self, who, team, pos):
        """somebody has died there"""
        n = LEAVES if who == self.hot else 1
        self.forget(who)
        if self.pvp.stage != IN_GAME or not pos:
            return
        turn = random.uniform(0, 2 * math.pi)
        for k in range(n):
            a = turn + 2 * math.pi * k / n
            r = 0.8 * (n > 1)
            self.drop([pos[0] + math.sin(a) * r, pos[1], pos[2] + math.cos(a) * r], team)

    def pressing(self):
        """the match goes on while the team of the Hot Shot is not ahead"""
        team = next((team for who, team, _ in self.living() if who == self.hot), None)
        return team is not None and self.pvp.points[team] <= self.pvp.points[1 - team]

    def forget(self, who):
        """that life is over: what they had picked up no longer counts"""
        if self.held.pop(who, None):
            self.shows_held(who)
        if who == self.hot:
            self.hot = None
            self.shows_hot()

    def drop(self, pos, team):
        i = self.uid_table()
        self.send(26, b"\0\1" + uid_bytes("5844454649414E55%016X" % random.randrange(1 << 40, 1 << 48)), "op26 bounty")
        self.bounties.append((pos, team, i, self.watch() + STAYS))
        for m in self.drawing(self.bounties[-1]):
            self.send(*m)

    def drawing(self, b):
        pos, team, i, until = b
        return [
            (43, op43_props(i, [(THING, pos, 0.0, (1.0, 1.0, 1.0))]), "op43 bounty on the ground"),
            (469, op469(i, max(1, int(until - self.watch()))), "op469 it can be picked up"),
            (25, op25(i, [(VALUE, 1), (SOURCE_TEAM, team)]), "op25 value and team of the bounty"),
        ]

    def objects(self):
        return [m for b in self.bounties for m in self.drawing(b)]

    def shows_held(self, who):
        """on the screen of each player, what they have picked up in this life"""
        stop(self.send, 25, lambda q: op25(self.index(who, q), [(PICKED_UP, self.held.get(who, 0))]) if q and q.u == who else None, "op25 bounties of one life")

    def shows_hot(self):
        team = next((team for who, team, _ in self.living() if who == self.hot), 0)

        def body(q):
            i = self.hot and self.index(self.hot, q)
            return op489((i, team)) if i else op489()

        stop(self.send, 489, body, "op489 the Hot Shot on the map")

    def erase_bounty(self, b):
        self.bounties.remove(b)
        self.send(401, op401_props(b[2], 1), "op401 the bounty goes")
        self.send(469, op469(b[2], 0), "op469 it can no longer be picked up")

    def take_off(self):
        for b in list(self.bounties):
            self.erase_bounty(b)

    outside = take_off

    def restart(self):
        self.take_off()
        for who in [*self.held]:
            self.forget(who)

    def repeats(self):
        super().repeats()
        self.shows_hot()

    def wants(self, pos, team, who=None):
        """the bounty a bot would go for from there, or None"""
        near = [b for b in self.bounties if math.dist(b[0], pos) < 30]
        return min(near, key=lambda b: math.dist(b[0], pos) + 10 * (b[1] == team), default=(None,))[0]

    def turn(self):
        super().turn()
        t = self.watch()
        if self.pvp.stage != IN_GAME:
            return
        people = self.living()
        for who in {*self.held} - {who for who, _, _ in people}:  # gone, or fallen without a rival
            self.forget(who)
        for b in list(self.bounties):
            near = [
                (math.dist(b[0], p), who, team)
                for who, team, p in people
                if math.hypot(p[0] - b[0][0], p[2] - b[0][2]) < REACH and abs(p[1] - b[0][1]) < HEIGHT
            ]
            if near:
                _, who, team = min(near)
                self.erase_bounty(b)
                if team != b[1]:
                    self.secures(who, team)
                    if self.pvp.stage != IN_GAME:
                        return
            elif t > b[3]:
                self.erase_bounty(b)
        self.diamond([self.hot])

    def secures(self, who, team):
        t = self.watch()
        n = WORTH if who == self.hot else 1
        self.held[who] = self.held.get(who, 0) + n
        self.shows_held(who)
        if not self.hot and self.held[who] >= HOT and t < self.pvp.until:
            self.hot, self.marks = who, 0  # not in overtime: it would never end
            self.shows_hot()
        self.picks(who, BOUNTY, n)
        self.pvp.point(team, n)
