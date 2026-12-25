"""The modes with a vehicle that follows a path of the map. Whoever is beside it moves it, faster the more they are, and with people of both teams it stops.
Escort: the attackers take it from one end to the other; at each stop it waits a little, there is more time and both teams start closer. Left alone for a while it goes
back, but never beyond the last stop. Then the teams change sides. Tilt: it starts in the middle and each team pushes it towards the other's side; whoever
takes it further wins. The game moves it by itself along the path: it is told the speed, and now and then where it is."""

import math
import random
import struct

from server.announcer import CHECKPOINT, ESCORTED, STOPPED
from server.bots import op27
from server.capture import NOBODY
from server.kill_modes import Deathmatch, op489
from server.match_state import IN_GAME, PREPARES, op471, op472, varint, zz
from server.scoreboard import stop, uid_bytes

STOP_REACHED, OVERTIME, FIRST_STOP, SECOND_STOP, NEARLY_THERE, LAST_STOP = 27, 31, 32, 33, 34, 35  # notices of the game (op471)
SECOND_ROUND = 29


def op398(i, path, speed, pos, progress):
    """puts the vehicle on its path. progress = from 0 to 1"""
    return varint(i) + varint(path) + struct.pack("<5f", speed, *pos, progress) + b"\0"


def op399(i, speed, pos, progress):
    """how fast it goes from there, backwards if less than zero"""
    return varint(i) + struct.pack("<5f", speed, *pos, progress)


def op400(i, progress):
    return varint(i) + struct.pack("<f", progress) + b"\0"


def op468(stops):
    """the stops of the path: [(its volume of the map, progress, seconds it waits, whether it is the last one)]"""
    b, bits = varint(len(stops)), None
    b = bytearray(b)
    for n, (i, progress, waits, last) in enumerate(stops):
        b += varint(i) + struct.pack("<2f", progress, waits) + zz(n + 1)
        if n % 8 == 0:
            bits = len(b)
            b.append(0)
        b[bits] |= last << n % 8
    return bytes(b)


def op490(pos, path=None):
    """where it is and, with path, the line it follows"""
    b = bytes([2 | (path is not None)]) + struct.pack("<3f", *pos)
    return b if path is None else b + varint(len(path)) + b"".join(struct.pack("<3f", *p) for p in path)


class Vehicle(Deathmatch):
    KILLS = False
    RESPAWN = 5
    OVERTIME = 5
    SHEET = ""  # what the map has for this mode
    SPEED = 2.0  # metres per second with one person, and how much faster with more
    FASTER = (1, 1, 1.15, 1.3)
    REACH, ABOVE, BELOW = 6.0, 5.5, 2.75  # metres around it that count as being beside it
    TELLS = 0.5  # seconds between two messages about where it is while it moves
    PAID = 3  # seconds beside it that give points

    def __init__(self, *a, **k):
        super().__init__(*a, **k)
        self.i = None  # position in the table of the vehicle, its model, its path and its stops
        self.at = self.speed = 0.0  # metres of the path, and metres per second
        self.beside = [[], []]  # who of each team is beside it
        self.ties_at = []  # when the game is told again to put it on its path: just created it may not listen
        self.said = 0
        self.paid = {}
        self.plans = {}
        self.moved = 0

    data = property(lambda s: s.arena[s.SHEET])
    path = property(lambda s: s.data["path"])

    # --- the path
    def measure(self):
        self.metres = [0.0]
        for a, b in zip(self.path, self.path[1:]):
            self.metres.append(self.metres[-1] + math.dist(a, b))
        self.long = self.metres[-1]

    def point(self, at):
        """the point of the path at so many metres"""
        at = max(0.0, min(self.long, at))
        n = next((n for n in range(1, len(self.metres)) if self.metres[n] >= at), len(self.metres) - 1)
        a, b, begins, ends = self.path[n - 1], self.path[n], self.metres[n - 1], self.metres[n]
        t = (at - begins) / (ends - begins) if ends > begins else 0
        return [x + (y - x) * t for x, y in zip(a, b)]

    def metre(self, p):
        """metres of the path at its point nearest to p"""
        return self.metres[min(range(len(self.path)), key=lambda n: math.dist(self.path[n], p))]

    pos = property(lambda s: s.point(s.at))
    progress = property(lambda s: s.at / s.long)

    def heading(self):
        a, b = self.point(self.at - 0.5), self.point(self.at + 0.5)
        return math.atan2(b[0] - a[0], b[2] - a[2])

    # --- what is seen
    def stops(self):
        return []

    def charge(self):
        self.roles()
        self.measure()
        self.at = self.begins()
        self.appears()

    def begins(self):
        """metre of the path where it starts"""
        return 0.0

    def appears(self):
        self.i = self.uid_table()
        U = ["5844454649415641%016X" % random.randrange(1 << 40, 1 << 48), self.data["vehicle"], self.data["spline"], *(s["uid"] for s in self.stops())]
        self.send(26, b"\0" + varint(len(U)) + b"".join(map(uid_bytes, U)), "op26 vehicle, its path and its stops")
        for m in self.objects():
            self.send(*m)
        self.again()

    def again(self):
        t = self.watch()
        self.ties_at = [t + 1, t + 4]

    def objects(self):
        if self.i is None:
            return []
        stops = [(self.i + 3 + n, min(1, s["at"] / self.long), s["waits"], s["last"]) for n, s in enumerate(self.stops())]
        return [
            (27, op27(self.pos, self.heading(), self.i, self.i + 1, self.i + 1000, 100), "op27 vehicle"),
            *([(468, op468(stops), f"op468 {len(stops)} stops")] if stops else []),
            (490, op490(self.pos, self.path), "op490 path of the vehicle"),
        ]

    def tie(self):
        self.send(398, op398(self.i, self.i + 2, self.speed, self.pos, self.progress), f"op398 the vehicle on its path, {self.progress:.0%}")
        self.send(400, op400(self.i, self.progress), "op400 progress")

    def tells(self, speed=False):
        """how it goes. speed = it has changed"""
        self.said = self.watch()
        if speed:
            self.send(399, op399(self.i, self.speed, self.pos, self.progress), f"op399 the vehicle goes at {self.speed:g}, {self.progress:.0%}")
        self.send(400, op400(self.i, self.progress))
        self.send(490, op490(self.pos))

    def tracks(self):
        """the vehicle on the map, and who is beside it"""
        side = self.side()

        def body(q):
            L = [[i for i in (self.index(who, q) for who in self.beside[team]) if i] for team in ((side, 1 - side) if side in (0, 1) else (0, 1))]
            return op489((self.i, side, self.REACH, self.ABOVE, *L)) if self.i is not None else op489()

        stop(self.send, 489, body, "op489 the vehicle on the map")

    def side(self):
        """the team it is of"""
        return self.attacker

    def tell(self, kind, value=0):
        self.send(471, op471(kind, self.i or 0, 0, value), f"op471 notice {kind}")

    def repeats(self):
        super().repeats()
        self.tracks()
        self.again()

    def take_off(self):
        if self.i is not None:
            i, self.i = self.i, None
            self.tracks()
            self.send(79, b"\1" + varint(i), "op79 removes the vehicle")

    outside = take_off

    def restart(self):
        self.at, self.speed = self.begins(), 0.0
        self.beside, self.paid, self.plans = [[], []], {}, {}
        if self.i is not None:
            self.tie()
            self.tells(True)
            self.tracks()
            self.again()

    # --- how it moves
    def near(self, p):
        x, y, z = self.pos
        return math.hypot(p[0] - x, p[2] - z) < self.REACH and -self.BELOW < p[1] - y < self.ABOVE

    def pace(self, n):
        return self.SPEED * self.FASTER[min(n, 3)]

    def goes(self, t):
        """metres per second it goes at now, backwards if less than zero"""

    def reaches(self, before, t):
        """it has moved from that metre: what happens on the way"""

    def turn(self):
        t = self.watch()
        dt = min(1, t - self.moved)
        super().turn()
        if self.i is None:
            return
        if self.ties_at and t >= self.ties_at[0] and self.pvp.stage in (PREPARES, IN_GAME):
            self.ties_at.pop(0)
            self.tie()
            self.tracks()
        if self.pvp.stage != IN_GAME:
            self.moved = t
            if self.speed:
                self.speed = 0.0
                self.tells(True)
            return
        if dt < 0.1:
            return
        self.moved = t
        if self.speed:
            before = self.at
            self.at = max(0.0, min(self.long, self.at + self.speed * dt))
            self.reaches(before, t)
            if self.pvp.stage != IN_GAME:
                return self.tells(True)
        now = [[who for who, e, p in self.living() if e == team and self.near(p)] for team in (0, 1)]
        if now != self.beside:
            self.beside = now
            self.tracks()
        if self.pressing():
            self.pressed = t
        speed = self.goes(t)
        if speed != self.speed:
            self.speed = speed
            self.tells(True)
        elif speed and t - self.said >= self.TELLS:
            self.tells()
        for team in (0, 1):
            what = {"EscortingPayload": ESCORTED, "DefendingPayload": STOPPED}.get(self.does(team))
            for who in self.beside[team] if what else ():
                self.paid[who] = self.paid.get(who, 0) + dt
                if self.paid[who] >= self.PAID:
                    self.paid[who] = 0
                    self.picks(who, what)

    def does(self, team):
        """what those of that team beside it are doing, as the rules of the Ultra call it, or None"""

    def doing(self, who):
        return next((self.does(team) for team in (0, 1) if who in self.beside[team]), None)

    # --- the bots
    def plan(self, who, where, lasts):
        """the same place for a while: a new way every moment costs a lot"""
        t = self.watch()
        if t > self.plans.get(who, (0, 0))[1]:
            self.plans[who] = where(), t + lasts
        return self.plans[who][0]

    def around(self, at, radius):
        """a walkable place near that metre of the path"""
        p = self.point(at)
        return self.nav and self.nav.random_point(p, radius) or p

    def pushes(self, who, pos, team, how_many):
        """whether that bot is one of those that go to the vehicle: the nearest ones, and no more than are needed"""
        p = self.pos
        others = sorted(math.dist(q, p) for u, e, q in self.living() if e == team and u != who)
        return sum(d < math.dist(pos, p) for d in others) < how_many


class Escort(Vehicle):
    SHEET = "escort"
    ROUNDS = 2
    ROLES = (1, 2)
    LEFT = 20  # seconds alone until it goes back
    WHOLE = 1000  # points of the whole path

    def __init__(self, *a, **k):
        super().__init__(*a, **k)
        self.reached = 0
        self.waits = self.last = 0

    def stops(self):
        return self.data["stops"]

    def starts(self, team):
        return self.data["defence" if team != self.attacker else "attack"][min(self.phase, 2)]

    def charge(self):
        self.takes_sides()
        self.zero()
        super().charge()

    def zero(self):
        self.reached = self.phase = 0
        self.waits = 0
        self.last = self.watch()
        self.pressed = -math.inf

    def restart(self):
        self.takes_sides()
        self.zero()
        super().restart()
        if self.pvp.beat:
            self.tell(SECOND_ROUND)

    def spawn_point(self, team=0, order=None):
        points = self.starts(team)
        return random.choice(points) if order is None else points[order % len(points)]

    def pressing(self):
        return bool(self.beside[self.attacker])

    def goes(self, t):
        attack, defence = self.beside[self.attacker], self.beside[self.defender]
        if attack:
            self.last = t
        if t < self.waits or attack and defence:
            return 0.0
        if attack:
            return self.pace(len(attack))
        behind = self.stops()[self.reached - 1]["at"] if self.reached else 0.0
        return -self.SPEED if t - self.last > self.LEFT and self.at > behind else 0.0

    def reaches(self, before, t):
        stops = self.stops()
        behind = stops[self.reached - 1]["at"] if self.reached else 0.0
        self.at = max(self.at, min(behind, self.long))
        ahead = stops[self.reached] if self.reached < len(stops) else None
        if ahead and self.at >= min(ahead["at"], self.long):
            self.at = self.long if ahead["last"] else ahead["at"]
            self.reached += 1
            self.waits = t + ahead["waits"]
            for who in self.beside[self.attacker]:
                self.picks(who, CHECKPOINT)
            self.tell(STOP_REACHED, self.reached)
            if not ahead["last"]:
                self.phase += 1
                self.tell(FIRST_STOP if self.reached == 1 else SECOND_STOP)
                self.pvp.extend(ahead["extra"])
        elif self.at >= self.long:
            for who in self.beside[self.attacker]:
                self.picks(who, CHECKPOINT)
        if self.at >= self.long:
            self.tell(LAST_STOP)
        self.pvp.stands(self.attacker, int(self.WHOLE * self.progress + 1e-6))

    def turn(self):
        if self.pvp.stage != IN_GAME:
            self.last = self.watch()  # it does not count until they can go out
            self.told = False
        elif not self.told:
            self.told = True
            if self.pvp.beat:
                self.send(472, op472(self.pvp.beat, self.pvp.beat), f"op472 to beat: {self.pvp.beat:.0f} s")
        super().turn()

    told = False

    def does(self, team):
        if self.speed > 0 and team == self.attacker:
            return "EscortingPayload"
        if team == self.defender and self.beside[self.attacker]:
            return "DefendingPayload"

    def wants(self, pos, team, who=None):
        """the attackers push and clear the way; the defenders wait ahead and stop it when it moves"""
        if self.pvp.stage != IN_GAME:
            return None
        n = sum(map(ord, who or ""))
        if team == self.attacker:
            if self.pushes(who, pos, team, 2):
                return self.plan(who, lambda: self.around(self.at + 1, 4), 1.5)
            return self.plan(who, lambda: self.around(self.at + 9 + n % 8, 7), 4)
        if self.watch() - self.last < 10 and self.pushes(who, pos, team, 2):
            return self.plan(who, lambda: self.around(self.at + 2, 4), 1.5)
        return self.plan(who, lambda: self.around(self.at + 13 + n % 12, 9), 5)

    def insists(self, who):
        return who not in self.beside[self.attacker] and any(u == who and e == self.attacker and self.pushes(u, p, e, 1) for u, e, p in self.living())


class Tilt(Vehicle):
    SHEET = "tilt"
    WHOLE = 100  # points of taking it to the other end
    SAFE = 25  # metres of the path between the vehicle and where they return

    def begins(self):
        return self.long / 2

    def measure(self):
        super().measure()
        self.places = sorted((self.metre(p[:3]), p) for L in self.data["sectors"] for p in L)

    def starts(self, team):
        """the ones nearest to the end of that team"""
        L = self.places if hasattr(self, "places") else (self.measure(), self.places)[1]
        return [p for _, p in (L[:6] if not team else L[-6:])]

    def spawn_point(self, team=0, order=None):
        points = self.starts(team)
        if self.pvp.stage == IN_GAME:  # behind the vehicle, not too far
            limit = self.at - self.SAFE if not team else self.at + self.SAFE
            behind = [p for at, p in (self.places if team else self.places[::-1]) if (at > limit if team else at < limit)]
            points = behind[:8] or points
        return random.choice(points) if order is None else points[order % len(points)]

    def side(self):
        a, b = map(len, self.beside)
        return NOBODY if bool(a) == bool(b) else int(b > 0)

    def pressing(self):
        return bool(self.beside[0]) != bool(self.beside[1])

    def goes(self, t):
        a, b = map(len, self.beside)
        if bool(a) == bool(b):
            return 0.0
        return self.pace(a) if a else -self.pace(b)

    def reaches(self, before, t):
        half = self.long / 2
        gone = (self.at - half) / half
        team = int(gone < 0)
        n = int(self.WHOLE * abs(gone) + 1e-6)
        if n > self.pvp.points[team]:  # what counts is the furthest they have taken it
            self.pvp.stands(team, n)

    def does(self, team):
        if self.speed and team == int(self.speed < 0):
            return "EscortingPayload"

    def wants(self, pos, team, who=None):
        if self.pvp.stage != IN_GAME:
            return None
        way = 1 if not team else -1
        if self.pushes(who, pos, team, 2):
            return self.plan(who, lambda: self.around(self.at, 4), 1.5)
        return self.plan(who, lambda: self.around(self.at + way * (6 + sum(map(ord, who or "")) % 10), 8), 4)
