"""Capture the Flag: each team has a flag at its base and takes the other one to it. The one that carries it falls and the flag stays on the ground: whoever of its team
touches it sends it back, and it goes back by itself after a while. It only counts with the own flag at home. The base of each team shows as a zone of its colour.
"""

import math
import random

from server.announcer import FLAG_RETURNED, FLAG_SCORED, FLAG_TAKEN
from server.capture import op26, op43_props, op401_props
from server.devices import op25
from server.kill_modes import BOTH, Deathmatch, op469, op489
from server.match_state import IN_GAME, op471
from server.scoreboard import stop

FLAG = 0xA3095507  # the object of the game
TEAM, AT_HOME = 56, 57  # places of these values among the shared ones of the game's sheet
STOLEN, ALLY_HAS_IT, YOU_HAVE_IT, ENEMY_DROPPED, ALLY_RETURNED, ALLY_DROPPED, WENT_BACK, SCORED, DENIED = 61, 62, 63, 64, 66, 67, 69, 70, 71  # notices (op471)


class Flags(Deathmatch):
    KILLS = False
    SCORES = False
    OVERTIME = 25
    RESPAWN = 5
    BASE = 2.5  # metres of the base: where it is taken from and where it is brought to
    TOUCH, HEIGHT = 1.5, 2.2  # metres at which one on the ground is picked up
    BACK = 30  # seconds on the ground until it goes home by itself

    def __init__(self, *a, **k):
        super().__init__(*a, **k)
        self.F = []  # the flag of each team: where it lies (None = somebody has it), who has it, its object, since when
        self.uses = ({}, {})
        self.plans = {}  # where each bot goes, and until when
        self.denied = {}

    def base(self, team):
        return self.arena["flags"]["bases"][team]

    # --- where they appear
    def starts(self, team):
        return self.arena["flags"]["starts"][team]

    def spawn_point(self, team=0, order=None):
        self.returns, self.used = self.arena["flags"]["returns"][team], self.uses[team]
        return super().spawn_point(team, order)

    # --- what is seen
    def charge(self):
        self.roles()
        for team in (0, 1):
            self.place(self.base(team), owner=team, holder=team, prog=1.0, letter=4, radius=self.BASE)
        self.F = [dict(team=team, at=list(self.base(team)), who=None, i=None, since=0, home=True) for team in (0, 1)]
        for f in self.F:
            self.shows(f)

    @staticmethod
    def fresh():
        return {}  # the bases never change hands

    def zone(self, z, team, n, dt):
        pass

    def flag(self, f):
        """[(op, message, text)] that draw a flag on the ground"""
        if f["i"] is None:
            return []
        return [
            (43, op43_props(f["i"], [(FLAG, f["at"], 0.0, (1.0, 1.0, 1.0))]), "op43 flag"),
            (469, op469(f["i"], 0, True, BOTH), "op469 it can be picked up"),
            (25, op25(f["i"], [(TEAM, f["team"]), (AT_HOME, f["home"])]), "op25 team of the flag, and whether it is at home"),
        ]

    def objects(self):
        return super().objects() + [m for f in self.F for m in self.flag(f)]

    def shows(self, f):
        """the flag, where it is now"""
        if f["i"] is not None:
            self.send(401, op401_props(f["i"], 1), "op401 the flag goes")
            self.send(469, op469(f["i"], 0, False, BOTH), "op469 it can no longer be picked up")
            f["i"] = None
        if f["at"]:
            f["i"] = self.uid_table()
            self.send(26, op26([random.randbytes(16)]), "op26 flag")
            for m in self.flag(f):
                self.send(*m)

    def marks_them(self):
        """whoever has a flag, on the map of everybody"""

        def body(q):
            L = [(self.index(f["who"], q), 1 - f["team"]) for f in self.F if f["who"]]
            return op489(*(x for x in L if x[0]))

        stop(self.send, 489, body, "op489 who has a flag")
        self.marks = 0

    def tell(self, team, who, mine, ally, enemy, value=0):
        """a notice for whoever does it, another one for their team and another one for the rest (None = nothing)"""

        def body(q):
            kind = mine if q and q.u == who else ally if (q.team if q else team) == team else enemy
            return None if kind is None else op471(kind, who and self.index(who, q) or 0, 0, value)

        stop(self.send, 471, body, "op471 notice of the flag")

    def repeats(self):
        super().repeats()
        self.marks_them()

    def take_off(self):
        for f in self.F:
            f.update(at=None, who=None)
            self.shows(f)
        self.F and self.marks_them()
        self.F = []
        for z in list(self.Z):
            self.remove(z)

    outside = take_off

    def restart(self):
        self.plans, self.denied = {}, {}
        for f in self.F:
            self.goes_home(f)
        self.marks_them()

    # --- what happens to them
    def goes_home(self, f):
        if not f["home"]:
            f.update(at=list(self.base(f["team"])), who=None, home=True)
            self.shows(f)

    def takes(self, f, who, team):
        f.update(at=None, who=who, home=False)
        self.shows(f)
        self.marks_them()
        self.tell(team, who, YOU_HAVE_IT, ALLY_HAS_IT, STOLEN)
        self.picks(who, FLAG_TAKEN)

    def drops(self, f, pos):
        """whoever had it is no longer there"""
        who, team = f["who"], 1 - f["team"]
        if not pos or self.nav and self.nav.ground(pos, 1.5)[0] is None:
            self.goes_home(f)  # where nobody could get it back
        else:
            f.update(at=list(pos), who=None, since=self.watch())
            self.shows(f)
        self.marks_them()
        self.tell(team, who, ALLY_DROPPED, ALLY_DROPPED, ENEMY_DROPPED)

    def falls(self, who, team, pos):
        for f in self.F:
            if f["who"] == who and self.pvp.stage == IN_GAME:
                self.drops(f, pos or f.get("last"))

    def near(self, pos, team, people, radius):
        """who of that team touches that place, the nearest one"""
        L = [(math.hypot(p[0] - pos[0], p[2] - pos[2]), who) for who, e, p in people if e == team and abs(p[1] - pos[1]) < self.HEIGHT]
        return next((who for d, who in sorted(L) if d < radius), None)

    def pressing(self):
        return any(not f["home"] for f in self.F)

    def turn(self):
        super().turn()
        if self.pvp.stage != IN_GAME or not self.F:
            return
        t, people = self.watch(), self.living()
        where, standing = {who: p for who, _, p in people}, {who for who, _ in self.standing()}
        for f in self.F:
            team = f["team"]
            if f["who"]:
                if f["who"] in where:
                    f["last"] = where[f["who"]]
                elif f["who"] not in standing:
                    self.drops(f, f.get("last"))
                continue
            who = self.near(f["at"], 1 - team, people, self.BASE if f["home"] else self.TOUCH)
            if who and all(g["who"] != who for g in self.F):
                self.takes(f, who, 1 - team)
            elif not f["home"]:
                who = self.near(f["at"], team, people, self.TOUCH)
                if who or t - f["since"] > self.BACK:
                    self.goes_home(f)
                    self.marks_them()
                    self.tell(team, who, ALLY_RETURNED, ALLY_RETURNED, WENT_BACK)
                    who and self.picks(who, FLAG_RETURNED)
        if self.pressing():
            self.pressed = t
        for f in self.F:
            who, team = f["who"], 1 - f["team"]
            p, home = where.get(who), self.base(team)
            if not p or math.dist(p, home) > self.BASE + 0.5:
                continue
            if not self.F[team]["home"]:  # not until the own one is back
                if t > self.denied.get(who, 0):
                    self.denied[who] = t + 5
                    self.tell(team, who, DENIED, None, None)
                continue
            self.goes_home(f)
            self.marks_them()
            self.tell(team, who, SCORED, SCORED, SCORED)
            self.picks(who, FLAG_SCORED)
            self.pvp.point(team)
            if self.pvp.stage != IN_GAME:
                return
        self.diamond([f["who"] for f in self.F if f["who"]])

    # --- the bots
    def around(self, p, radius):
        return self.nav and self.nav.random_point(p, radius) or list(p)

    def wants(self, pos, team, who=None):
        if not self.F or self.pvp.stage != IN_GAME:
            return None
        mine, theirs = self.F[team], self.F[1 - team]
        if theirs["who"] == who:
            return self.base(team) if mine["home"] or math.dist(pos, self.base(team)) > 12 else self.plan(who, lambda: self.around(self.base(team), 8), 4)
        guard = sum(map(ord, who or "")) % 3 == 0
        if not mine["home"]:  # first of all, the own one
            at = mine["at"] or mine.get("last")
            # both flags are away: if everybody stays with whoever carries theirs, nobody scores. They take turns to go for their own
            fetches = theirs["who"] and (sum(map(ord, who or "")) + int(self.watch() / 20)) % 3
            if at and (guard or fetches or mine["at"] and math.dist(pos, at) < 25 or math.dist(pos, at) < 15):
                return mine["at"] or self.plan(who, lambda: list(at), 1.5)
        if guard:
            return self.plan(who, lambda: self.around(self.base(team), 12), random.uniform(7, 14))
        if theirs["who"]:  # with whoever brings the flag
            at = theirs.get("last") or pos
            return self.plan(who, lambda: self.around(at, 6), 3)
        return theirs["at"]

    def plan(self, who, where, lasts):
        """the same place for a while: a new way every moment costs a lot"""
        t = self.watch()
        if t > self.plans.get(who, (0, 0))[1]:
            self.plans[who] = where(), t + lasts
        return self.plans[who][0]

    def insists(self, who):
        return any(f["who"] == who for f in self.F)
