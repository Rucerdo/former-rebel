"""The modes played in rounds with one life: whoever falls waits for the next one, and each round is worth one point.
Team Elimination: whoever leaves the other team without anybody standing wins the round; near its end a trophy appears in the middle of the map, and touching it wins
the round too. Bomb: the attackers carry a detonator to one of two terminals and plant it; the defenders avoid it, or defuse it before it explodes. The teams take turns
to attack. Planting and defusing take some seconds beside the terminal, holding the key or just standing still."""

import math
import random
import struct

from server.announcer import DEFUSED as DEFUSE
from server.announcer import PLANTED as PLANT
from server.announcer import SCORED
from server.capture import op26, op43_props, op401_props
from server.kill_modes import BOTH, Deathmatch, op469, op489
from server.match_state import IN_GAME, combine, op471, varint, zz
from server.scoreboard import stop
from server.scripts import EXPLOSION

TROPHY, DETONATOR, TERMINAL = 0x06B1CC32, 0x984A0B34, 0x2DC223A3  # objects of the game: the trophy, what is carried and where it is planted
DRAW, WON_BY_TROPHY, TROPHY_WARNING, TROPHY_THERE, KNOCKED_OUT = 36, 37, 60, 73, 75  # notices of the game (op471)
STARTED, ABANDONED, DEFUSED, PLANTED, COLLECTED, DROPPED, LAST_ALIVE, GAVE_UP, PLANTING, ROUND_OVER = 87, 89, 92, 93, 96, 97, 98, 99, 100, 101
INTERACTIONS, SITES = 1, 29  # bits of these lists in the op43
INACTIVE, ACTIVE, ARMED, DISARMED = 0, 1, 2, 3  # how a terminal is
TIME_OVER, EXPLODED, SAVED, ATTACKERS_DOWN, DEFENDERS_DOWN, DEFENDERS_DOWN_LATE = range(6)  # how a round of Bomb ends


def op43_prompts(prompts):
    """whether the game offers to hold the key at an object: [(object, which of its actions, offered)]"""
    parts = [b"\3" + varint(1 << INTERACTIONS) + varint(len(prompts))]
    for i, action, offered in prompts:
        parts += [varint(i) + b"\0" + bytes([action]) + zz(0), False, offered, False, varint(0) + varint(0)]
    return combine([*parts, False])


def op43_sites(sites):
    """the terminals of Bomb: [(identifier of the site, its object, position, state)]"""
    b = b"\3" + varint(1 << SITES) + varint(len(sites))
    for n, (i, thing, pos, state) in enumerate(sites):
        b += varint(i) + varint(thing) + struct.pack("<3f", *pos) + zz(n) + zz(state)
    return b + b"\0"


def flat(a, b):
    return math.hypot(a[0] - b[0], a[2] - b[2])


class OneLife(Deathmatch):
    KILLS = False
    ONE_LIFE = True
    ROUNDS = 11
    BETWEEN, AGAIN = 5, 10
    RESPAWN = math.inf
    SHEET = ""  # what the map has for this mode

    def __init__(self, *a, **k):
        super().__init__(*a, **k)
        self.seen = set()  # teams that have had somebody standing in this round
        self.told = set()  # and those whose last one standing has been announced

    def starts(self, team):
        return self.arena[self.SHEET]["starts"][team]

    def restart(self):
        self.seen, self.told = set(), set()

    def down(self):
        """the teams left without anybody"""
        standing = [sum(e == team for _, e in self.standing()) for team in (0, 1)]
        self.seen |= {team for team in (0, 1) if standing[team]}
        for team in self.seen - self.told:
            if standing[team] == 1:
                self.told.add(team)
                who = next((who for who, t, _ in self.living() if t == team), None)
                who and self.tell(LAST_ALIVE, who)
        return [team for team in sorted(self.seen) if not standing[team]]

    def tell(self, kind, who=None, entity=0, value=0):
        """a notice of the game about somebody, or about nobody"""
        stop(self.send, 471, lambda q: op471(kind, who and self.index(who, q) or 0, entity, value), f"op471 notice {kind}")

    def since(self):
        """seconds of this round"""
        return self.watch() - self.pvp.began

    def named(self, n=1):
        """n new objects: their first position in the table"""
        i = self.uid_table()
        self.send(26, op26([random.randbytes(16) for _ in range(n)]), "op26 objects of the mode")
        return i

    def lay(self, thing, i, pos, yaw=0.0, teams=BOTH):
        """[(op, message, text)] that show something to pick up"""
        return [
            (43, op43_props(i, [(thing, pos, yaw, (1.0, 1.0, 1.0))]), "op43 object of the mode"),
            (469, op469(i, 0, True, teams), "op469 it can be picked up"),
        ]

    def picked(self, i, teams=BOTH):
        self.send(401, op401_props(i, 1), "op401 the object goes")
        self.send(469, op469(i, 0, False, teams), "op469 it can no longer be picked up")


class Elimination(OneLife):
    SHEET = "elimination"
    COMES, WARNING = 65, 10  # seconds of the round when the trophy appears, and how long before it is announced
    REACH, HEIGHT = 2.0, 2.2

    def __init__(self, *a, **k):
        super().__init__(*a, **k)
        self.trophy = None
        self.warned = False
        self.posts = {}

    def restart(self):
        super().restart()
        self.posts = {}
        self.take_off()

    def take_off(self):
        self.warned = False
        if self.trophy is not None:
            self.picked(self.trophy)
            self.trophy = None

    def objects(self):
        return [] if self.trophy is None else self.lay(TROPHY, self.trophy, self.arena["elimination"]["trophy"])

    def turn(self):
        super().turn()
        if self.pvp.stage != IN_GAME:
            return
        out = self.down()
        if out:
            self.tell(KNOCKED_OUT)
            return self.over(None if len(out) > 1 else 1 - out[0])
        t, where = self.since(), self.arena["elimination"]["trophy"]
        if not self.warned and t >= self.COMES - self.WARNING:
            self.warned = True
            self.tell(TROPHY_WARNING)
        if self.trophy is None:
            if t < self.COMES:
                return
            self.trophy = self.named()
            for m in self.objects():
                self.send(*m)
            self.tell(TROPHY_THERE)
        near = [(flat(p, where), who, team) for who, team, p in self.living() if flat(p, where) < self.REACH and abs(p[1] - where[1]) < self.HEIGHT]
        if near:
            _, who, team = min(near)
            self.picks(who, SCORED)
            self.tell(WON_BY_TROPHY)
            self.over(team)

    def over(self, team):
        self.take_off()
        self.pvp.round_won(team)

    def time_over(self):
        self.take_off()
        self.tell(DRAW)

    def wants(self, pos, team, who=None):
        """around the place as soon as it is announced, and to the trophy when it is there"""
        where = self.arena["elimination"]["trophy"]
        if self.trophy is None and self.warned and who not in self.posts:
            self.posts[who] = self.nav and self.nav.random_point(where, 14) or where
        return where if self.trophy is not None else self.posts.get(who)


class Bomb(OneLife):
    SHEET = "bomb"
    ROLES = (1, 2)
    FUSE, PLANTS, DEFUSES = 40, 5, 7
    PICKUP = 1.0  # metres at which the detonator is picked up
    KEY, STANDS = 3.0, 2.2  # metres from a terminal to work on it holding the key, or just standing still
    LEVEL = 2.5  # and how much higher or lower
    STILL, SETTLES = 0.4, 0.5  # what somebody who stands still can move, and seconds until it counts
    PLAYERS_FIRST = 12  # seconds the bots leave the detonator to the players of their team

    def __init__(self, *a, **k):
        super().__init__(*a, **k)
        self.i = None  # position in the table of the two terminals and then of the two sites
        self.names = []  # their identifiers, as the game writes them
        self.open = False
        self.detonator = None  # [its object, where it lies, since when]
        self.carrier = self.armed = None  # who has it; the terminal where it has been planted
        self.defused = False
        self.job = None  # [who, terminal, since when]
        self.keys = {}  # who holds the key, and at which terminal
        self.rests = {}  # where each one has stopped, and since when
        self.last = None  # where the carrier was
        self.target = 0  # terminal the attacking bots go for
        self.posts = {}

    def starts(self, team):
        return super().starts(int(team != self.attacker))

    # --- what is seen
    def charge(self):
        self.takes_sides()
        L = [random.randbytes(16) for _ in range(4)]
        self.i = self.uid_table()
        self.names = ["%016X%016X" % struct.unpack("<QQ", b) for b in L[:2]]
        self.send(26, op26(L), "op26 terminals")
        for m in self.objects():
            self.send(*m)

    def objects(self):
        if self.i is None:
            return []
        L = [(TERMINAL, s[:3], math.radians(s[3]), (1.0, 1.0, 1.0)) for s in self.arena["bomb"]["sites"]]
        return [(43, op43_props(self.i, L), "op43 terminals"), *self.states(), *self.lying()]

    def lying(self):
        return self.lay(DETONATOR, *self.detonator[:2], teams=1 << self.attacker) if self.detonator else []

    def states(self):
        def state(n):
            if self.armed is None:
                return ACTIVE if self.open else INACTIVE
            return INACTIVE if n != self.armed else DISARMED if self.defused else ARMED

        sites = [(self.i + 2 + n, self.i + n, s[:3], state(n)) for n, s in enumerate(self.arena["bomb"]["sites"])]
        prompts = [(self.i + n, k, on) for n in (0, 1) for k, on in ((0, self.carrier is not None), (1, n == self.armed and not self.defused))]
        return [(43, op43_sites(sites), f"op43 terminals {[s[3] for s in sites]}"), (43, op43_prompts(prompts), "op43 what can be done at them")]

    def shows(self):
        """the terminals, and who carries the detonator: without it the game does not offer to plant it"""

        def body(q):
            i = self.carrier and self.index(self.carrier, q)
            return op489((i, self.attacker)) if i else op489()

        for m in self.states() if self.i is not None else ():
            self.send(*m)
        stop(self.send, 489, body, "op489 who carries the detonator")

    def repeats(self):
        super().repeats()
        self.shows()

    def take_off(self):
        self.erase_detonator()
        if self.i is not None:
            self.carrier = self.armed = None
            self.open = False
            self.shows()
            self.send(401, op401_props(self.i, 2), "op401 the terminals go")
            self.i = None

    def restart(self):
        super().restart()
        self.erase_detonator()
        self.carrier = self.armed = self.job = None
        self.open = self.defused = False
        self.keys, self.rests, self.posts = {}, {}, {}
        self.takes_sides()
        self.shows()

    # --- the detonator
    def erase_detonator(self):
        if self.detonator:
            self.picked(self.detonator[0], 1 << self.attacker)
            self.detonator = None

    def lays(self, pos):
        self.detonator = [self.named(), list(pos), self.watch()]
        for m in self.lying():
            self.send(*m)

    def loses(self, pos=None):
        """whoever carried it is no longer there"""
        who, self.carrier = self.carrier, None
        if self.nav and pos and self.nav.ground(pos, 1.5)[0] is None:
            pos = None  # where nobody could get it back
        self.lays(pos or self.arena["bomb"]["detonator"])
        self.shows()
        self.tell(DROPPED, who)

    def falls(self, who, team, pos):
        if who == self.carrier and self.pvp.stage == IN_GAME:
            self.loses(pos or self.last)

    # --- planting and defusing
    def holds(self, who, uid, on):
        n = self.names.index(uid) if uid in self.names else None
        if on and n is not None:
            self.keys[who] = n
        else:
            self.keys.pop(who, None)

    def site_for(self, who, team, p, reach):
        """the terminal that person can work on from there, or None"""
        if self.armed is None:
            sites = (0, 1) if who == self.carrier else ()
        else:
            sites = (self.armed,) if team == self.defender else ()
        S = self.arena["bomb"]["sites"]
        return next((n for n in sites if flat(S[n], p) <= reach and abs(S[n][1] - p[1]) <= self.LEVEL), None)

    def works(self, people, t):
        """who is working on a terminal, and whether they have finished"""
        self.rests = {who: r if (r := self.rests.get(who)) and math.dist(r[0], p) < self.STILL else (p, t) for who, _, p in people}
        ready = {}
        for who, team, p in people:
            if who in self.keys and self.site_for(who, team, p, self.KEY) == self.keys[who]:
                ready[who] = self.keys[who]
            elif t - self.rests[who][1] >= self.SETTLES:
                n = self.site_for(who, team, p, self.STANDS)
                if n is not None:
                    ready[who] = n
        attack = self.armed is None
        if self.job and ready.get(self.job[0]) != self.job[1]:
            self.tell(GAVE_UP if attack else ABANDONED, self.job[0], self.i + self.job[1])
            self.job = None
        if not self.job and ready:
            who, n = next(iter(ready.items()))
            self.job = [who, n, t]
            self.tell(PLANTING if attack else STARTED, who, self.i + n)
        if not self.job or t - self.job[2] < (self.PLANTS if attack else self.DEFUSES):
            return
        (who, n, _), self.job = self.job, None
        self.picks(who, PLANT if attack else DEFUSE)
        if attack:
            self.carrier, self.armed = None, n
            self.posts = {}
            self.pvp.sets(self.FUSE)
            self.shows()
            self.tell(PLANTED, who, self.i + n)
        else:
            self.defused = True
            self.tell(DEFUSED, who, self.i + n)
            self.over(self.defender, SAVED)

    def turn(self):
        super().turn()
        if self.pvp.stage != IN_GAME or self.i is None:
            return
        t, people = self.watch(), self.living()
        if not self.open:
            self.open, self.target = True, random.randrange(2)
            self.lays(self.arena["bomb"]["detonator"])
            self.shows()
        where = {who: p for who, _, p in people}
        if self.carrier in where:
            self.last = where[self.carrier]
        elif self.carrier and all(who != self.carrier for who, _ in self.standing()):
            self.loses(self.last)
        if self.detonator:
            at = self.detonator[1]
            near = [(flat(p, at), who) for who, team, p in people if team == self.attacker and flat(p, at) < self.PICKUP and abs(p[1] - at[1]) < 2]
            if near:
                self.erase_detonator()
                self.carrier = min(near)[1]
                self.last = where[self.carrier]
                self.shows()
                self.tell(COLLECTED, self.carrier)
        self.works(people, t)
        if self.pvp.stage != IN_GAME:
            return
        out = self.down()
        if self.defender in out:
            self.over(self.attacker, DEFENDERS_DOWN if self.armed is None else DEFENDERS_DOWN_LATE)
        elif self.attacker in out and self.armed is None:
            self.over(self.defender, ATTACKERS_DOWN)

    def closes(self, how):
        """the round is over"""
        self.erase_detonator()
        self.carrier = self.job = None
        self.shows()
        self.tell(ROUND_OVER, value=how)

    def over(self, team, how):
        self.closes(how)
        self.pvp.round_won(team)

    def time_over(self):
        if self.armed is None:
            self.closes(TIME_OVER)
            return self.defender
        x, y, z, _ = self.arena["bomb"]["sites"][self.armed]
        self.closes(EXPLODED)
        self.paint and self.paint(EXPLOSION, (x, y + 1, z))
        return self.attacker

    # --- the bots
    def stand(self, n):
        """where to stand to work on that terminal: the terminal itself is in the way"""
        if ("stand", n) not in self.posts:
            x, y, z, _ = self.arena["bomb"]["sites"][n]
            L = [(x + 1.4 * math.sin(a), y, z + 1.4 * math.cos(a)) for a in (k * math.pi / 6 for k in range(12))]
            on = [q for i, q in (self.nav.ground(p, 0.6) for p in L) if i is not None and i not in self.nav.traps] if self.nav else L
            self.posts["stand", n] = min(on or [(x, y, z)], key=lambda q: abs(q[1] - y))
        return self.posts["stand", n]

    def post(self, who, n):
        """a place near that terminal, a different one from time to time"""
        t = self.watch()
        place, until = self.posts.get((who, n), (None, 0))
        if t > until:
            s = self.arena["bomb"]["sites"][n][:3]
            place = self.nav and self.nav.random_point(s, 12) or self.stand(n)
            self.posts[who, n] = place, t + random.uniform(7, 14)
        return place

    def closest(self, p, team):
        """the bot of that team nearest to p"""
        players = self.players()
        return min(((math.dist(q, p), who) for who, e, q in self.living() if e == team and who not in players), default=(0, None))[1]

    def wants(self, pos, team, who=None):
        if not self.open:
            return None
        attacks = team == self.attacker
        if self.armed is not None:
            s = self.stand(self.armed)
            return s if not attacks and who == self.closest(s, team) else self.post(who, self.armed)
        if not attacks:
            return self.post(who, sum(map(ord, who or "")) % 2)
        if who == self.carrier:
            return self.stand(self.target)
        if self.detonator:
            _, at, since = self.detonator
            theirs = any(u in self.players() for u, e, _ in self.living() if e == team)
            if who == self.closest(at, team) and (not theirs or self.watch() - since > self.PLAYERS_FIRST):
                return at
        elif self.carrier in self.players() and self.last:  # they go where the player with the detonator goes
            near = min((0, 1), key=lambda n: math.dist(self.arena["bomb"]["sites"][n][:3], self.last))
            return self.post(who, near)
        return self.post(who, self.target)

    def insists(self, who):
        return who == self.carrier or self.armed is not None and who == self.closest(self.stand(self.armed), self.defender)
