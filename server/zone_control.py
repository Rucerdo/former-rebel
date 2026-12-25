"""Zone control with the five zones A-E and the original spawn points of the map (data/maps.json).
One team attacks: each pair of zones is taken to open the next and the spawn moves forward. What was taken is not lost. Then the teams change sides, and the
second attack has to get further, or do it all in less time. Each zone is worth 100 points, and what is halfway counts.
From the game: 60 s per zone for a single player, 30 for two, 20 for three or more, and what is left halfway stays; 3 min for each attack, 90 s more for each zone, and it does not end while
the attackers are on a zone.
FR_CAPTURE changes the 60 s; FR_EXTRA, the 90.
"""

import math
import os

from server.capture import CONTROL, NOBODY, Capture, inside
from server.match_state import IN_GAME


class Control(Capture):
    SCORES = False  # here the point is each zone taken
    TAKES = 60
    KIND = CONTROL
    ROUNDS, OVERTIME = 2, 5
    ROLES = (1, 2)
    WORTH = 100  # points of each zone
    EACH_ONE, MOST = 1, 3
    RESPAWN = 5

    def __init__(self, *a, **k):
        super().__init__(*a, **k)
        self.extra = float(os.environ.get("FR_EXTRA", "90"))

    defender = property(lambda s: 1 - s.attacker)

    def takes_sides(self):
        self.attacker = self.pvp.round % 2
        self.ROLES = (2, 1) if self.attacker else (1, 2)
        self.roles()

    def starts(self, team):
        return super().starts(int(team != self.attacker))

    def pressing(self):
        return self.watch() - self.pressed < 0.5

    def charge(self):
        self.takes_sides()
        self.phase = 0
        for f, L in enumerate(self.arena["phases"]):
            for i, n in enumerate(L):
                self.place(**self.arena["zones"][n], owner=self.defender, title=n, phase=f, letter=i + 1, locked=f > 0)

    def new_one(self, pos):
        pass  # the zones of this mode are fixed

    def store(self):
        pass

    def restart(self):
        self.phase = 0
        self.pressed = -math.inf
        self.takes_sides()
        for z in self.Z:
            z.update(self.fresh() | dict(owner=self.defender, locked=z["phase"] > 0))
            self.send_to(z)

    def zone(self, z, team, n, dt):
        if z["locked"] or z["owner"] != self.defender:
            return
        if not n or team == self.defender:
            z["capture"] = NOBODY
            return
        z["capture"] = z["holder"] = team
        z["prog"] += dt * self.pace(n) / self.take
        if z["prog"] < 1:
            self.count()
            return
        z.update(owner=team, capture=NOBODY, holder=NOBODY, prog=0.0)
        self.send_to(z)
        self.count()
        if self.pvp.stage != IN_GAME:
            return
        self.pvp.extend(self.extra)
        if all(y["owner"] != self.defender for y in self.Z if y["phase"] == self.phase):
            self.phase += 1
            for y in self.Z:
                if y["phase"] == self.phase:
                    y["locked"] = False
                    self.send_to(y)

    def count(self):
        done = sum(z["prog"] if z["owner"] == self.defender else 1 for z in self.Z)
        self.pvp.reach(self.attacker, int(self.WORTH * done + 1e-6))

    def turn(self):
        if self.pvp.stage == IN_GAME and any(not z["locked"] and z["owner"] == self.defender and inside(z, p) for z in self.Z for p in self.attackers()):
            self.pressed = self.watch()
        super().turn()

    def attackers(self):
        L = self.people(self.attacker)
        return [p for p in [*L, self.where() if self.attacker == self.pvp.mine else None] if p]
