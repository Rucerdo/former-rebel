"""Modes of this project, which the game never had. For the game they are a Team Deathmatch; what makes them different is all here and in the server.
Gun Game: everybody against everybody, each kill gives the next weapon, and whoever goes through all of them wins.
Infected: one starts infected, without weapons, and whoever they bring down changes sides. The survivors win if one of them lasts until the end."""

import math
import random

from server import weapons
from server.capture import SAFE
from server.kill_modes import Deathmatch, FreeForAll
from server.match_state import IN_GAME
from server.scoreboard import DEAD

LADDER = (
    "6ACD23B05EDFD4340003313AA01992C1",  # MP7
    "6ACD23B05F5FDDFC00042E8F5F69E9F0",  # Vector .45 ACP
    "6ACD23B05F5FDB5700042E7EA68EBA32",  # P90
    "6ACD23B05EDFC6A500033109DC46488C",  # M4A1
    "DD5C99645E55979300030891AEDA3051",  # AK-47
    "6945663662559D1C0002BC94AE29C372",  # G36K
    "F0F399BA62BCC8700002BDDE3A3F63E5",  # FAMAS
    "6ACD23B05EDFE6F40003319DA6FC7575",  # AA-12
    "69456636644C4637000FCDFED5554D86",  # SPAS-12
    "6ACD23B05F5FB90F0003BA1A95C668C2",  # M249
    "F0F399BA62C488100005804A4CA832E3",  # MG5
    "6ACD23B05EDFEACD000331C139446B47",  # MK 20 SSR
    "6ACD23B05EDFFA50000331D5DBB8EE54",  # SVD
    "6ACD23B05EDFFC8A000331EA89FF2EC6",  # M44
    "6ACD23B05F5FE4ED00042EC058AB59C4",  # L115
    "DD5C99645E544383000309C60895D950",  # 93R
    "DD5C99645E55AAE500030890C04AA62F",  # D50
    "6ACD23B05EFA510C000EAE1925F6932D",  # 686 Magnum
)
EMPTY = "694566366196C7620002DF68CCF14EE3"  # M9: what the infected have in the hand, without a bullet
REACH, HEIGHT = 1.8, 1.5  # metres at which an infected touches somebody
TOUCH, AGAIN = 50, 0.7  # damage of each touch, and seconds between two
FATAL = 100  # damage of their melee attack
TURNS = 1  # seconds from falling to changing sides: first the game shows who did it
CHOSEN = 5  # seconds of the match until the first ones are chosen
EACH = 6  # one infected at the start for every so many
TOUGH = 0.5  # part of the damage that reaches the infected while they are very few; all of it once they are as many as the survivors
LEAVES = 0.35  # how often an infected bot leaves a weapon on the ground, with its bullets: the survivors have no other way to get more


class GunGame(FreeForAll):
    """The weapon is that of their level; a melee kill also takes one from whoever falls"""

    RULES = "gungame"
    COUNTS = "level"
    ABILITIES = DROPS = False

    def level(self, who):
        return self.pvp.board.J.get(who, {}).get("level", 0)

    def arms(self, who, team=0):
        return LADDER[max(0, min(self.level(who), len(LADDER) - 1))]

    def arms_next(self, who):
        """the one that they will have with one more level"""
        n = max(0, self.level(who)) + 1
        return LADDER[n] if n < min(self.pvp.limit or len(LADDER), len(LADDER)) else None

    def killed(self, killer, dies, weapon, melee=False):
        if self.pvp.stage != IN_GAME or killer == dies:
            return
        if melee and self.level(dies):
            self.pvp.board.add_up(dies, level=-1)  # they come back with the one before
        if melee or weapon == self.arms(killer):  # not with the bullets still in the air of the one before
            self.pvp.board.add_up(killer, level=1)
            if self.level(killer) < min(self.pvp.limit or len(LADDER), len(LADDER)):
                self.rearms(killer)


class Infected(Deathmatch):
    """Team 0 are the survivors and team 1 the infected. The infected only hurt by touching, or with the melee attack"""

    RULES = "infected"
    KILLS = False
    RESPAWN = 5

    def __init__(self, *a, **k):
        super().__init__(*a, **k)
        self.turning = {}  # who has fallen -> when they change sides
        self.touched = {}  # when each infected can touch again
        self.chases = {}  # bot -> (where it goes, until when, the place it was chosen for)
        self.told = self.last = None

    def joins(self):
        """team of whoever comes in: once it has begun, there is no other way than infected"""
        return int(self.pvp.stage == IN_GAME and self.watch() > self.pvp.began + CHOSEN)

    def claws(self, who, team):
        return team == 1 or who in self.turning

    def arms(self, who, team=0):
        return EMPTY if self.claws(who, team) else None

    def leaves(self, bot):
        if not self.claws(bot.u, bot.team):
            return super().leaves(bot)
        u = random.choice([*weapons.BOTS])
        return (u, bot.fitted(u)) if random.random() < LEAVES else None

    def hurts(self, who, team, damage):
        """the fewer the infected, the more they stand: otherwise the first ones never get to anybody"""
        if not damage or not self.claws(who, team):
            return damage
        alive, infected = self.sides()
        return max(1, round(damage * min(1, max(TOUGH, len(infected) / max(1, len(alive))))))

    def sides(self):
        """([survivors], [infected]) of those playing: whoever has fallen no longer counts as a survivor"""
        J = self.pvp.board.J
        return [u for u, j in J.items() if not self.claws(u, j["team"])], [u for u, j in J.items() if self.claws(u, j["team"])]

    def wins(self):
        alive, infected = self.sides()
        return int(bool(infected) and not alive)

    def restart(self):
        self.turning, self.touched, self.chases = {}, {}, {}
        self.told = self.last = None
        for u, j in list(self.pvp.board.J.items()):
            j["team"] and self.converts(u, 0)

    def turn(self):
        super().turn()
        if self.pvp.stage != IN_GAME:
            return
        t = self.watch()
        J = self.pvp.board.J
        for u, j in J.items():
            if j["team"] == 0 and j["stage"] == DEAD:
                self.turning.setdefault(u, t + TURNS)
        for u in [u for u, at in self.turning.items() if t >= at or u not in J]:
            del self.turning[u]
            if u in J:
                self.converts(u, 1)
                self.signs(u, "infected")
        alive, infected = self.sides()
        if not infected and len(alive) > 1 and t > self.pvp.began + CHOSEN:
            for u in random.sample(alive, 1 + (len(alive) - 1) // EACH):
                self.converts(u, 1, True)
                self.signs(u, "chosen")
            alive, infected = self.sides()
        self.touches(t)
        alive, infected = self.sides()
        if (len(alive), len(infected)) != self.told:
            self.told = len(alive), len(infected)
            self.pvp.points = [*self.told]
            self.pvp.tells_points()
            if infected and not alive:
                return self.pvp.finish()
        if len(alive) == 1 and infected:
            if alive[0] != self.last:
                self.last = alive[0]
                self.signs(self.last, "last")
            self.diamond(alive)

    def touches(self, t):
        people = self.living()
        prey = [(u, p) for u, team, p in people if not self.claws(u, team)]
        for u, team, p in people:
            if not self.claws(u, team) or t < self.touched.get(u, 0):
                continue
            near = [(math.dist(p, q), v) for v, q in prey if math.hypot(p[0] - q[0], p[2] - q[2]) < REACH and abs(p[1] - q[1]) < HEIGHT and self.reaches(p, q)]
            if near:
                self.touched[u] = t + AGAIN
                self.strikes(u, min(near)[1], TOUCH)

    def reaches(self, p, q):
        return not self.nav or self.nav.shows(p, q)

    def spawn_point(self, team=0, order=None):
        """the survivors, together; the infected, near them but not in sight"""
        prey = [p for u, e, p in self.living() if not self.claws(u, e)]
        if team == 0 or not prey:
            return super().spawn_point(0, order)
        points = self.returns or [p for side in ("attack", "defence") for phase in self.arena[side] for p in phase]
        t = self.watch()

        def worth(k):
            p = points[k][:3]
            q = min(prey, key=lambda q: math.dist(p, q))
            d = math.dist(p, q)
            return (
                (SAFE - d if d < SAFE else (d - SAFE) / 2)
                + 15 * (d < SAFE and self.reaches(p, q))
                + 10 * (t - self.used.get(k, -99) < 3)
                + random.uniform(0, 8)
            )

        k = min(range(len(points)), key=worth)
        self.used[k] = t
        return points[k]

    def wants(self, pos, team, who=None):
        """an infected goes for the closest survivor; a survivor waits somewhere with others, and from time to time they move"""
        t = self.watch()
        goal, until, _ = self.chases.get(who, (None, 0, None))
        if t < until:
            return goal
        place = None
        if self.claws(who, team):
            goal = min((p for u, e, p in self.living() if not self.claws(u, e)), key=lambda p: math.dist(p, pos), default=None)
            d = math.dist(goal, pos) if goal else 0
            lasts = 2.5 if d > 30 else 1 if d > 10 else 0.3
        else:
            points = [z["pos"] for z in self.arena["zones"].values()]
            points = sorted(points, key=lambda p: math.dist(p, pos))[:3]
            shared = [x for u, (_, _, x) in self.chases.items() if u != who and x in points]
            place, lasts = random.choice(shared or points or [None]), random.uniform(18, 35)
            goal = place and self.nav and self.nav.random_point(place, 4) or place
        self.chases[who] = (goal, t + lasts, place)
        return goal
