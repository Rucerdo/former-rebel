"""How the body of a bot moves: pace, sprint, jumps, slides and crouching, told to the games the way a player's game tells them.
An order carries a state (STANDS...) and, once each, the gestures that begin or end something (JUMP...). A jump is four gestures: take-off, in the air, fall and end.
Speeds measured on a real player: 4.9 m/s running, 7.2 sprinting."""

import math

STANDS, RUNS, SPRINTS, CROUCHES, SLIDES = 0, 2, 3, 4, 6
JUMP, IN_AIR, FALLS, ENDS, SLIDE, SLIDE_ENDS = 7, 8, 9, 10, 18, 20
RUN, SPRINT, SIDEWAYS, CROUCHED = 4.9, 7.2, 3.9, 2.7  # m/s
PICKS_UP = 30  # m/s2, also to stop
JUMP_HEIGHT, JUMP_LASTS = 0.52, 0.45
SLIDE_START, SLIDE_BRAKE, SLIDE_LENGTH = 8.4, 5, 3.0  # m/s, m/s2, m
EVERY = 0.016  # seconds between two orders. The games guess where a body goes until its next order and then correct it: at any other pace, or an uneven one, it jerks
MOST = 12  # orders at once after a pause; what is older is skipped
TURNS = math.radians(420)  # per second, when it only looks where it goes


def apart(a, b):
    """from angle b to angle a by the short side"""
    return (a - b + math.pi) % (2 * math.pi) - math.pi


def towards(a, b, most):
    """angle a after turning towards b no more than that"""
    d = apart(b, a)
    return apart(b if abs(d) <= most else a + math.copysign(most, d), 0)


class Moves:
    def __init__(self):
        self.speed = 0.0
        self.way = None  # where it moves, in radians; None = still
        self.state = STANDS
        self.gestures = []  # those the next order carries
        self.later = []
        self.leaves = None  # (when it left the ground, how long it is in the air)
        self.slides = None  # metres left of the slide
        self.sliding_again = 0

    def jump(self, t, lasts=JUMP_LASTS):
        if self.leaves:
            return
        if self.slides is not None:
            self.end_slide()
        self.gestures.append(JUMP)
        self.later = [IN_AIR]
        self.leaves = (t, max(lasts, 0.1))

    def slide(self, t):
        if self.leaves or self.slides is not None or t < self.sliding_again:
            return
        self.slides = SLIDE_LENGTH
        self.speed = SLIDE_START
        self.gestures.append(SLIDE)

    def end_slide(self):
        self.slides = None
        self.gestures.append(SLIDE_ENDS)

    def pace(self, wanted, dt):
        """metres of this step"""
        if self.slides is not None:
            self.speed = max(RUN, self.speed - SLIDE_BRAKE * dt)
        elif self.speed < wanted:
            self.speed = min(wanted, self.speed + PICKS_UP * dt)
        else:
            self.speed = max(wanted, self.speed - PICKS_UP * dt)
        return self.speed * dt

    def moved(self, t, metres, way):
        """after each step: what the body is seen doing"""
        self.way = way if metres > 1e-3 else None
        if self.slides is not None:
            self.slides -= metres
            if self.slides <= 0 or self.way is None:
                self.end_slide()
                self.sliding_again = t + 4
                self.jump(t)  # players come out of a slide with a jump, and without it the others keep seeing the slide
        if self.slides is not None:
            self.state = SLIDES
        elif self.way is None:
            self.state = STANDS
            self.speed = 0.0
        else:
            self.state = SPRINTS if self.speed > RUN + 0.5 else RUNS

    def crouch(self):
        """it stays down where it is"""
        self.state = CROUCHES

    def take_gestures(self, t):
        """the gestures of the order about to be sent"""
        L, self.gestures = self.gestures, self.later
        self.later = []
        if self.leaves and t >= sum(self.leaves):
            self.leaves = None
            self.gestures = self.gestures + [FALLS]
            self.later = [ENDS]
        return L

    def lift(self, t):
        """height over the ground in a jump"""
        k = (t - self.leaves[0]) / self.leaves[1] if self.leaves else 0
        return 4 * JUMP_HEIGHT * k * (1 - k) if 0 < k < 1 else 0
