"""What each faction has all the time, without pressing anything, and who shows up on the minimap.

The game draws and works out its part with a script for each passive (rate of fire, reload, the bar of the Highwaymen, the sparks of the helmet...),
which the server starts for each player when they pick a faction. The rest is worked out here, for players and bots alike:

Cleaners       their bullets set on fire: a little damage each second, starting again with each bullet. Their range is a bit shorter
DedSec         when they have thrown their device they make another one; the others get theirs back when they respawn
Wolves         devices and electronic abilities do not see them
Echelon        they do not show up on the minimap when they shoot
Highwaymen     each kill charges a bar: they shoot and reload faster
Libertad       they heal themselves and the teammates around, little by little
Phantoms       more health (game_server.py)
Assassins      the Hidden Blade (game_server.py)
GS-Kommando    their helmet: a hit in the head hurts like one in the body"""

import math
import random
import time

from server import attachments
from server.announcer import HEALED
from server.proxy import varint
from server.scoreboard import zz

CLEANERS, DEDSEC, WOLVES, ECHELON, HIGHWAYMEN, LIBERTAD, GSK = 0, 1, 2, 4, 5, 7, 11
SCRIPT = {  # faction -> its script (data/scripts.json)
    CLEANERS: "scr_factionattribute_applyburnonshotsfired",
    DEDSEC: "scr_factionattribute_mirrordisrupt",
    WOLVES: "scr_factionattribute_trait009",
    ECHELON: "scr_factionattribute_trait011",
    HIGHWAYMEN: "scr_factionattribute_revvedreload",
    LIBERTAD: "scr_factionattribute_proximityheal",
    9: "scr_factionattribute_trait010",
    GSK: "scr_factionattribute_trait008",
}
ELECTRONIC = ("turret", "drone", "landmine", "intel", "spider")  # what does not see the Wolves
PRINTS = 15  # seconds that a new device takes
EMBERS, BURNS = 2, 4  # damage of each second, and how many seconds
BOT_BURNS = 0.25  # chance that a bullet of a bot sets on fire
SHORTER = 0.95  # times the range of a weapon
AROUND, UP_OR_DOWN = 6, 4  # metres around whoever heals
HEALS = 3  # health each second
HEARD = 1  # seconds that a shot keeps somebody on the minimap
EVERY = 0.25  # seconds between two looks at the minimap
SEEN, SHOOTS = 2, 4 | 16  # marks of the op7: in sight; a teammate who shoots


def faction(x):
    """the one of a bot or of a player"""
    return getattr(x, "who" if hasattr(x, "mind") else "faction", None)


def silenced(weapon, P):
    """that weapon with those attachments does not give away who shoots"""
    return any(attachments.ATTACHMENTS[m]["quiet"] for m, _ in P) or "suppressor" in str(attachments.WEAPONS.get(weapon, {}).get("id", ""))


def op524(i, heard):
    """rival i shows up on the minimap of whoever gets it, or no longer. The game trusts that the rival exists: it has to be told before they go"""
    return varint(i) + b"\0" + zz(1) + bytes([heard])


def op7(me, L):
    """what a player sees of each of the others. L = [(index, marks)]"""
    return varint(me) + varint(len(L)) + b"".join(varint(i) + bytes([n]) for i, n in L)


class Own:
    """the script of the passive of a player, only in their game"""

    def __init__(self, paint, send, name):
        self.paint, self.send, self.name = paint, send, name  # name() = a new one for the script
        self.now, self.i = None, None

    def wear(self, f, who):
        """who = the place of their character in the table"""
        if f == self.now:
            return
        if self.i:
            self.send(37, b"\2" + varint(who) + varint(self.i) + b"\0", "op37 end of the passive of the faction")
        self.now, self.i = f, None
        u = self.paint.G.get(SCRIPT.get(f))
        if u:
            s, self.i = self.paint.put(u, self.name())
            self.send(40, varint(who) + varint(s) + b"\0" + varint(self.i) + bytes(7), f"op40 passive of the faction: {SCRIPT[f]}")


class Passives:
    """what the server does, for everybody in the match. rv = Bots, which knows them all"""

    def __init__(self, rv, watch=time.time):
        self.rv, self.watch = rv, watch
        self.fires = {}  # who burns -> [until, next damage, who lit it, their weapon]
        self.heals = 0
        rv.passives = self

    def everybody(self):
        """[(player or bot, where they stand)] of those alive"""
        return [(b, b.pos) for b in self.rv.L if b.alive()] + [(h, h.pos()) for h in self.rv.H if h.lives() and h.pos()]

    def person(self, u):
        return next((b for b in self.rv.L if b.u == u), None) or self.rv.human(u)

    # --- bullets
    def helmet(self, u):
        return faction(self.person(u)) == GSK

    def lights(self, who, u, weapon):
        """a bullet of who has hit u"""
        x = self.person(u)
        if faction(who) != CLEANERS or not x or x.team == who.team:
            return
        t = self.watch()
        if u in self.fires:
            self.fires[u][0] = t + BURNS
            self.fires[u][2:] = who, weapon
        elif not hasattr(who, "mind") or random.random() < BOT_BURNS:
            self.fires[u] = [t + BURNS, t + 1, who, weapon]
        else:
            return
        ef = getattr(x, "ef", None)
        ef and ef.notice("embers", BURNS)

    def turn(self):
        t = self.watch()
        for u, x in list(self.fires.items()):
            until, following, who, weapon = x
            alive = self.person(u)
            alive = alive and (alive.alive() if hasattr(alive, "alive") else alive.lives())
            if alive and t >= following:
                x[1] += 1
                self.rv.burnt(who, u, EMBERS, weapon)
            if not alive or t >= until:
                self.fires.pop(u, None)
        if t >= self.heals:
            self.heals = t + 1
            L = self.everybody()
            helped = set()
            for x, p in L:
                if faction(x) != LIBERTAD:
                    continue
                for y, q in L:
                    if y.team == x.team and y.u not in helped and abs(p[1] - q[1]) <= UP_OR_DOWN / 2 and math.dist(p[::2], q[::2]) <= AROUND:
                        helped.add(y.u)  # only one heals at a time
                        if y.health < 100 and y.u not in self.fires:
                            x is y or hasattr(x, "mind") or self.rv.helps(x, HEALED, min(HEALS, 100 - y.health))
                            y.healing(HEALS)
                            getattr(y, "ef", None) and y.ef.notice("near", 1.5)


class Minimap:
    """who appears on the minimap of each player: teammates always, rivals for a moment when they shoot without a silencer.
    emit(player, op, body) = only to that player"""

    def __init__(self, rv, emit, watch=time.time):
        self.rv, self.emit, self.watch = rv, emit, watch
        self.noisy = {}  # who has shot -> until when they are heard
        self.told = {}  # player -> {index of another one: (marks, heard)}
        self.next = 0

    def shot(self, u):
        self.noisy[u] = self.watch() + HEARD

    def gone(self, i, only=None):
        """character i is about to disappear, for everybody or for one player"""
        for h in [only] if only else self.rv.H:
            x = self.told.get(h.u, {}).pop(i, None)
            x and x[1] and self.emit(h, 524, op524(i, False))

    def turn(self):
        t = self.watch()
        if t < self.next:
            return
        self.next = t + EVERY
        self.noisy = {u: x for u, x in self.noisy.items() if x > t}
        L = [(b, b.i, b.pos if b.alive() else None) for b in self.rv.L if b.placed]
        L += [(h, h.i, h.pos() if h.lives() else None) for h in self.rv.H]
        for u in set(self.told) - {h.u for h in self.rv.H}:
            del self.told[u]
        for h in self.rv.H:
            told, new = self.told.setdefault(h.u, {}), []
            me = h.pos() if h.lives() else None
            for x, i, p in L:
                if x is h or i is None:
                    continue
                before, heard = told.get(i, (None, False))
                loud = p is not None and x.u in self.noisy
                if x.team == h.team:
                    marks, now = SEEN | (SHOOTS if loud else 0), False
                else:
                    now = loud and faction(x) != ECHELON
                    if me and p:
                        nav = self.rv.nav
                        marks = SEEN if not nav or nav.shows(me, p) else 0
                    else:
                        marks = before or 0
                if marks != (before or 0) or before is None and marks:
                    new.append((i, marks))
                if now != heard:
                    self.emit(h, 524, op524(i, now))
                told[i] = marks, now
            if new:
                self.emit(h, 7, op7(2, new))
