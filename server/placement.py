"""Hold the player where they appear while the game loads the floors. The game lets go before having them: the character sinks and gets stuck underneath.
It switches off as soon as they walk a few steps on firm ground: after that they are never moved."""

import math
import time

SINKS, STEPS, EVERY, CAP = 1.0, 1.5, 0.4, 60  # metres below, metres walked, seconds between notices and cap
LOADING, FINISHED = 2, 2  # seconds given to load the place before arriving, and how the game says that they have arrived (op483)
LONGEST = 15  # seconds that the game can take to finish the appearance


class Placement:
    def __init__(self, watch=time.time):
        self.watch = watch
        self.spot = None
        self.active = self.seen = False
        self.tries = 0
        self.t0 = self.another = 0

    def places(self, spot):
        """has just appeared (or has just been sent) at spot"""
        self.spot = spot
        self.active = True
        self.seen = False
        self.tries = 0
        self.t0 = self.watch()
        self.another = self.t0 + 1

    def drop(self):
        self.active = False

    def near(self, p):
        return bool(self.spot and p) and math.hypot(p[0] - self.spot[0], p[2] - self.spot[2]) < STEPS

    def look(self, p):
        """True if they have to be put back on their spot"""
        t = self.watch()
        if not self.active or not p:
            return False
        if t > self.t0 + CAP:
            self.active = False
            return False
        deep = p[1] < self.spot[1] - SINKS
        if self.near(p):
            self.seen = True
        elif self.seen and not deep:
            self.active = False
            return False  # walks on their own
        if t < self.another or self.seen and not deep:
            return False
        self.another = t + EVERY
        self.tries += 1
        return True


class Arrival:
    """The first appearance has to be finished the way the game expects, with its own message. Until then it holds them in the air until the last detail of
    the place is loaded, for up to 15 seconds, and so every time they come back; afterwards, only until there is ground to walk on"""

    LOADS, LANDS = "loads", "lands"

    def __init__(self, watch=time.time):
        self.watch = watch
        self.step, self.t0 = None, 0
        self.done = self.early = False

    def turn(self, playing, p):
        """what has to be told to the game now: to load where they are, and a while later that they have arrived. None = nothing.
        It is told in the warm-up; if the game has not finished by the time the match is on, once more"""
        t = self.watch()
        if self.done or not p:
            return None
        if not self.step:
            self.step, self.t0 = self.LOADS, t
            return self.LOADS
        if t > self.t0 + LOADING if self.step == self.LOADS else self.early and playing and t > self.t0 + LONGEST:
            self.step, self.t0, self.early = self.LANDS, t, not playing
            return self.LANDS
        return None

    def says(self, state):
        """the game says how the first appearance goes; True the first time it is finished"""
        first = state == FINISHED and not self.done
        self.done = self.done or first
        return first
