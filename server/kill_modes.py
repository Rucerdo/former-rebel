"""The modes without zones: whoever brings down more rivals. Team Deathmatch counts the kills. In Hot Shot everybody who falls leaves a bounty on the ground and only
the bounties picked up count: a rival's gives points, a teammate's is only taken away from the others. Whoever picks up several in one life becomes the Hot Shot: each one
is worth more to them and they leave more behind when they fall."""

import math
import random
import struct

from server.capture import Capture, op43_props, op401_props
from server.match_state import IN_GAME
from server.scoreboard import stop, uid_bytes, varint, zz
from server.scripts import MARK

BOUNTY = 0x91416ACA  # the object of the game that is picked up
REACH, HEIGHT = 1.5, 2.2  # metres at which it is picked up
STAYS = 60  # seconds on the ground
PICKED_UP, VALUE, SOURCE_TEAM = 19, 20, 24  # places of these values among the shared ones of the game's sheet
BOTH = 3  # both teams can pick it up
HOT, WORTH, LEAVES = 3, 3, 3  # bounties of one life to become the Hot Shot, what each is worth to them and how many they leave
POINTS = 50  # for the player who picks one up


def op469(i, seconds):
    """an object of the mode that is picked up; seconds = what it lasts, 0 to withdraw it"""
    return b"\1" + varint(i) + b"\0" + varint(seconds) + bytes([seconds > 0]) + varint(12) + bytes([BOTH, 0]) + b"\0"


def op25(i, values):
    """whole values of an object or of a character: [(place, value)]"""
    return varint(i) + varint(len(values)) + b"".join(zz(k) + b"\1" + zz(v) for k, v in values) + b"\0"


def op489(i=None, team=0):
    """whom the map marks for everybody"""
    return b"\0" if i is None else b"\1" + varint(i) + zz(team) + struct.pack("<2f", 0, 0) + b"\0\0\0"


class Deathmatch(Capture):
    KILLS = True

    def charge(self):
        self.roles()

    def new_one(self, pos):
        pass  # no zones here

    store = outside = take_off = lambda self: None


class HotShot(Deathmatch):
    KILLS = False
    OVERTIME = 0

    def __init__(self, *a, **k):
        super().__init__(*a, **k)
        self.bounties = []  # [position, team of who left it, position in the table, until when]
        self.held = {}  # what each one has picked up in this life
        self.hot = None
        self.marks = 0
        self.living = lambda: []  # [(who, team, position)] of everybody alive (bots.py)
        self.picks = lambda who, points: None  # somebody has picked one up
        self.index = lambda who, q: None  # position in the table of that character, as player q sees it (bots.py)
        self.paint = None  # draws a script of the game on somebody (room.py)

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
            (43, op43_props(i, [(BOUNTY, pos, 0.0, (1.0, 1.0, 1.0))]), "op43 bounty on the ground"),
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
            return op489(i, team) if i else op489()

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

    def wants(self, pos, team):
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
        if self.hot and self.paint and t > self.marks:  # the diamond over the Hot Shot
            self.marks = t + 3
            for who, _, p in people:
                who == self.hot and self.paint(MARK, p, self.index(who, None), hidden=who)

    def secures(self, who, team):
        t = self.watch()
        n = WORTH if who == self.hot else 1
        self.held[who] = self.held.get(who, 0) + n
        self.shows_held(who)
        if not self.hot and self.held[who] >= HOT and t < self.pvp.until:
            self.hot, self.marks = who, 0  # not in overtime: it would never end
            self.shows_hot()
        self.picks(who, n * POINTS)
        self.pvp.point(team, n)
