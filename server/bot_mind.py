"""What makes a bot look like a person: each has its own character, takes cover when it is badly hurt or empty, keeps an eye on where somebody has just gone out of sight,
avenges whoever falls beside it, glances around on the way, reloads when nobody is looking, breaks the devices of the rivals and answers with an emoji when it is killed.
"""

import math
import random

from server import tables

# easy, normal and hard
FLEES = (0, 30, 45)  # health under which it looks for cover
WAITS = (0.2, 0.5, 0.7)  # chance of waiting for somebody who has gone out of sight, instead of running after them
AVENGES = 25  # metres at which it sees a teammate fall
HIDES = 14  # metres it goes to take cover
FAR = 7  # nearer than this it does not turn its back on anybody
WELL = 75  # health with which it comes out again
GLANCES = (2.5, 6)  # seconds between two looks aside
ANSWERS = 0.3  # chance of an emoji on dying


class Mind:
    def __init__(self, level):
        self.level = level
        self.bold = random.random()  # 0 = careful, 1 = goes for everything
        self.clean()

    def clean(self):
        self.refuge = None  # [where it hides, until when, from whom]
        self.again = 0  # until when it does not hide again
        self.waits = None  # (where they went out of sight, until when it looks there)
        self.glance = None  # (angle, until when)
        self.looks_at = 0  # when it looks aside again

    # --- cover
    def hurt(self, health, empty):
        """whether it wants to get out of there"""
        limit = FLEES[self.level - 1] * (1.4 - 0.8 * self.bold)
        return health < limit or empty and self.level > 1 and self.bold < 0.7 and health < 80

    def hide(self, bot, nav, threat, t):
        """looks for a spot near it that the one who shoots does not see. True if there is one"""
        if t < self.again or self.refuge or not nav or not nav.walls:
            return bool(self.refuge)
        self.again = t + 2.5
        away = lambda q: math.dist(q, threat) - math.dist(bot.pos, threat)
        L = [q for q in (nav.random_point(bot.pos, HIDES) for _ in range(10)) if q and abs(q[1] - bot.pos[1]) < 3 and away(q) > -3]
        L.sort(key=lambda q: math.dist(q, bot.pos) - 0.5 * away(q))
        for q in L[:6]:
            if not nav.shows(q, threat) and (math.dist(q, bot.pos) < HIDES * 0.7 or nav.straight(bot.pos, q)):
                self.refuge = [list(q), t + random.uniform(5, 8), list(threat)]
                self.again = t + 12
                self.waits = None
                return True
        return False

    def hiding(self, bot, t):
        """where it hides, or None if it is time to come out"""
        if self.refuge and (t > self.refuge[1] or bot.health >= WELL and t >= bot.aim.ready):
            self.refuge = None
        return self.refuge and self.refuge[0]

    # --- somebody who has gone out of sight
    def loses(self, bot, t):
        """it stops seeing its target: it waits for them where they went, or goes after them"""
        d = math.dist(bot.aim_at[1], bot.pos)
        if d > 5 and random.random() < WAITS[self.level - 1] * (1.3 - 0.8 * self.bold):
            self.waits = (list(bot.aim_at[1]), t + random.uniform(0.8, 2.6))

    def watches(self, t):
        if self.waits and t > self.waits[1]:
            self.waits = None
        return self.waits and self.waits[0]

    # --- on the way
    def aside(self, t):
        """angle to one side where it is looking while it walks, or None"""
        if self.glance:
            if t < self.glance[1]:
                return self.glance[0]
            self.glance = None
        if t >= self.looks_at:
            first, self.looks_at = not self.looks_at, t + random.uniform(*GLANCES)
            if not first and self.level > 1:
                self.glance = (random.choice((-1, 1)) * math.radians(random.uniform(20, 65)), t + random.uniform(0.35, 0.8))
        return None


def answer(head):
    """an emoji of the game for whoever has just died, by how it feels about it; None if it says nothing or the tables are older"""
    if random.random() >= ANSWERS:
        return None
    try:
        L = tables.load("emojis")
    except SystemExit:
        return None
    likes = random.choice(("Surprised", "Approval") if head else ("Angry", "Sad", "Funny", "Approval"))
    return random.choice([u for u, feeling in L.items() if feeling == likes] or list(L) or [None])
