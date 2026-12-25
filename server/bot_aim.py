"""How a bot shoots: its weapon at its real rate, damage and magazine, and an aim that starts wide and settles while it keeps the target in sight.
Every bullet goes where it is aimed plus an error; it hits if that falls on the body, so far, small or fast targets are harder by themselves."""

import math
import os
import random

from server import attachments, weapons

# easy, normal and hard
WIDE = (14, 9, 7)  # degrees of error on finding a target
FIRM = (5.5, 3.2, 1.8)  # and once settled
SETTLES = (3, 1.5, 1)  # seconds it takes
REACTS = (0.7, 0.4, 0.25)  # seconds before the first bullet
TURNS = (160, 180, 300)  # degrees per second
HARM = (0.6, 0.8, 1)  # part of the damage of the weapon
RESTS = ((0.6, 1.2), (0.35, 0.8), (0.2, 0.5))  # seconds between bursts
RELOADS = 2.3
BODY = (0.3, 0.75)  # half the width and half the height, around CHEST
CHEST, HEAD = 1.0, 0.5  # height of the middle of the body; the head begins this far above
PELLETS_OPEN = 2.2  # degrees
own = lambda name, L, level: float(os.environ.get(name) or L[level - 1])


class Aim:
    def __init__(self, level, weapon, fittings=()):
        self.weapon = weapon
        self.level = level
        a = weapons.sheet(weapon)
        self.group = a["group"]
        self.every = 60 / a["rpm"] * {"Rifle": 1.4, "SniperRifle": 1.2}.get(self.group, 1)
        self.clip = self.left = max(1, attachments.clip(weapon, fittings))
        self.pellets = weapons.pellets(weapon)
        self.automatic = a["rpm"] > 300
        self.ready = 0.0  # when the next bullet can leave
        self.burst = self.new_burst()

    def new_burst(self):
        return random.randint(4, 9) if self.automatic else random.randint(2, 4)

    def error(self, seen, moving, drift):
        """degrees, after that long with the target in sight. drift = degrees per second at which it crosses"""
        k = self.level - 1
        firm = float(os.environ.get("FR_RIVAL_AIM") or FIRM[k])
        e = firm + max(0, WIDE[k] - firm) * max(0, 1 - seen / SETTLES[k]) ** 2
        return e * (1.25 if moving else 1) * (1 + min(drift, 120) / 90)

    def can(self, t, seen):
        return t >= self.ready and seen >= own("FR_RIVAL_REACTION", REACTS, self.level)

    def reload(self, t):
        self.left, self.burst = self.clip, self.new_burst()
        self.ready = t + RELOADS

    def fire(self, t, d, error, helmet=False):
        """a bullet at a body d metres away. Returns (damage, whether the head was hit, error sideways and upwards in metres). helmet = the head hurts like the body"""
        self.left -= 1
        self.burst -= 1
        self.ready = max(self.ready + self.every, t - 0.05 + self.every)
        if self.left <= 0:
            self.reload(t)
        elif self.burst <= 0:
            self.burst = self.new_burst()
            self.ready = t + random.uniform(*RESTS[self.level - 1])
        metres = math.tan(math.radians(error)) * d
        x, y = random.gauss(0, metres), random.gauss(0, metres * 0.7)
        harm, head = 0, False
        open_ = math.tan(math.radians(PELLETS_OPEN)) * d if self.pellets > 1 else 0
        for _ in range(self.pellets):
            u, v = x + random.gauss(0, open_), y + random.gauss(0, open_)
            if abs(u) < BODY[0] and abs(v) < BODY[1]:
                h = self.pellets == 1 and v > HEAD and abs(u) < 0.12
                head = head or h
                harm += weapons.damage(self.weapon, d, h and not helmet)
        return round(harm * own("FR_RIVAL_DAMAGE", HARM, self.level)), head, x, y
