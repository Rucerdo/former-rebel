"""Score notices on screen (op6): "Sidney +100 XP", "Captured +200 XP", "Killstreak"...
The game shows the list it has of each kind and never drops it: an empty list of the same kind is what removes the notice.
op6 = n notices, notices, kind, times, total points, points of that kind, 0. Notice = kind, bonuses [(kind, points)], name, UID (0 = none), points, times, flags (2 bits per notice: one byte every four, in the first), weapon, time.
"""

import json
import time

import paths
from server.scoreboard import uid_bytes, varint, zz

# numbers of BCShared_ScoreEventType and ScoreEventTypeBonus (score_data.fruit of the game)
KILL, ASSIST, CAPTURED, DEFENDS = 1, 2, 30, 37
ESCORTED, STOPPED, CHECKPOINT, BOUNTY, SCORED = 38, 39, 40, 44, 59  # the vehicle, the bounties and what wins a round
FLAG_TAKEN, FLAG_RETURNED, FLAG_SCORED, DEFUSED, PLANTED = 65, 66, 67, 69, 70
TURRET, SHIELD, DRONE, DEVICE, HEALED, BLOCKED = 18, 19, 20, 21, 26, 28  # broken devices of the rivals; health given and damage stopped
SAVIOUR, OFFENSIVE, DEFENSIVE, STREAK = 1, 3, 4, 9
POINTS = {KILL: 100, ASSIST: 50, CAPTURED: 200, DEFENDS: 5, ESCORTED: 50, STOPPED: 50, CHECKPOINT: 500, BOUNTY: 50, SCORED: 200}
POINTS |= {FLAG_TAKEN: 50, FLAG_RETURNED: 50, FLAG_SCORED: 300, DEFUSED: 2000, PLANTED: 2000}
POINTS |= {TURRET: 50, SHIELD: 50, DRONE: 50, DEVICE: 50, HEALED: 25, BLOCKED: 10}
PIECE = 50  # health given, or damage stopped, that is worth its points once
CHARGES = {  # what also charges the Ultra, as its rules call it
    BOUNTY: "TrophyPickUp",
    FLAG_RETURNED: "Flag_Returned",
    FLAG_SCORED: "Flag_Scored",
    DEFUSED: "InteractionComplete",
    PLANTED: "InteractionComplete_Attacker",
}
EXTRA = 25
LASTS = 4  # points of each bonus; seconds on screen (myLifeTimeEvent)


def op6(kind, L, tries, total, add_up):
    o = varint(len(L))
    for k, (title, points, bonus, clock) in enumerate(L):
        n = title.encode()
        o += (
            zz(kind)
            + varint(len(bonus))
            + b"".join(zz(b) + zz(p) for b, p in bonus)
            + varint(len(n))
            + n
            + b"\0"
            + zz(points)
            + zz(1)
            + (b"\0" if k % 4 == 0 else b"")
            + zz(0)
            + zz(clock)
        )
    return o + zz(kind) + zz(tries) + zz(total) + zz(add_up) + b"\0"


class Announcer:
    def __init__(self, send, watch=time.time):
        self.send, self.watch = send, watch
        self.t0 = watch()
        self.L = {}
        self.zero()

    def zero(self):
        self.n = {}
        self.total = 0  # new match; whatever is on screen expires on its own

    def grant(self, kind, title="", bonus=()):
        """shows the notice and returns the points it is worth"""
        t = self.watch()
        B = [(b, EXTRA) for b in bonus]
        p = POINTS[kind] + EXTRA * len(B)
        v, k = self.n.get(kind, (0, 0))
        self.n[kind] = (v + 1, k + p)
        self.total += p
        self.L.setdefault(kind, []).append((t, (title, p, B, int((t - self.t0) * 1000) + 1)))
        self.send_to(kind, f"{title} +{p}")
        return p

    def send_to(self, kind, what):
        self.send(6, op6(kind, [a for _, a in self.L[kind]], *(lambda v, k: (v, self.total, k))(*self.n.get(kind, (0, 0)))), f"op6 notice {kind}: {what}")

    def turn(self):
        """removes those that have had their time (all of one kind at once: it counts from the last)"""
        for kind, L in self.L.items():
            if L and self.watch() - L[-1][0] >= LASTS:
                L.clear()
                self.send_to(kind, "gone")


def op19(i, category, tries=1):
    """a completed challenge (i = its UID in the table, instance and definition at once: with another instance the sign has no name). Category 2 = medal, 8 = weapon medal.
    Instance, group, definition, flags (1 progress + 4 completed), progress, two zeros, category, times, switches"""
    return b"\1" + varint(i) + b"\0" + varint(i) + b"\5" + zz(1) + zz(0) + zz(0) + zz(category) + zz(tries) + b"\0"


AT_ONCE = {2: "double_kill", 3: "triple_kill", 4: "multi_kill"}  # and from 5 on, "monster_kill"
ROWS = {5: "rampage", 10: "dominating"}  # without dying; from 15 on, "unstoppable" every five


class Voice:
    """the announcer of the player's kills: which line of companion/voice.py deserves each one. say(name) tells it to their launcher"""

    def __init__(self, say, watch=time.time):
        self.say, self.watch = say, watch
        self.zero()

    def zero(self):
        self.first = False
        self.n, self.last = 0, -99
        self.owed = None  # who brought them down last

    def dies(self, killer):
        self.owed = killer
        self.n = 0

    def other(self):
        """somebody else has killed"""
        self.first = True

    def kill(self, dies, streak, dist=None, head=False, melee=False):
        t = self.watch()
        self.n = self.n + 1 if t - self.last < IN_A_ROW else 1
        self.last = t
        at_once = AT_ONCE.get(self.n, "monster_kill") if self.n > 1 else None
        row = ROWS.get(streak) or ("unstoppable" if streak >= 15 and streak % 5 == 0 else None)
        L = [x for x in (None if self.first else "first_blood", at_once, row) if x]
        if not L:  # only one of the small ones, and only when there is nothing better to say
            back = self.owed is not None and self.owed == dies
            L = ["humiliation" if melee else "revenge" if back else "headshot" if head else "longshot" if dist is not None and dist > FAR else None]
        self.first = True
        if self.owed == dies:
            self.owed = None
        for x in L[-2:]:
            x and self.say(x)


FAR, NEAR, IN_A_ROW = 30, 4, 4  # metres of "Longshot" (>30, from the game) and "Point blank", and seconds between two kills for "Multikill" (own values)


class Medals:
    """the original medals (data/medals.json): the game puts name, icon and XP"""

    def __init__(self, send, n, watch=time.time):
        self.send, self.n, self.watch, self.seen = send, n, watch, {}
        self.U = {}
        try:
            with open(paths.data("medals.json")) as f:
                D = json.load(f)
            for c, k in ((8, "weapon"), (2, "match")):
                for u, medal, *_ in D[k]:
                    medal and self.U.setdefault(medal, (u, c))
        except (OSError, ValueError, KeyError):
            pass
        self.zero()

    def zero(self):
        self.first = False
        self.last = -99
        self.zones = self.assists_made = 0

    def grant(self, medal):
        if medal not in self.U:
            return
        u, c = self.U[medal]
        if medal not in self.seen:
            self.seen[medal] = self.n()
            self.send(26, b"\0\1" + uid_bytes(u), "op26 medal")
        self.send(19, op19(self.seen[medal], c), f"op19 medal {medal}")

    def kill(self, is_mine, dist=None, head=False, streak=0):
        """somebody dies. is_mine = you killed them; dist = metres, when it was with a weapon"""
        if is_mine:
            t = self.watch()
            if not self.first:
                self.grant("first_blood")
            if t - self.last < IN_A_ROW:
                self.grant("multikill")
            self.last = t
            if streak and streak % 3 == 0:
                self.grant("killstreak")
            if dist is not None and dist > FAR:
                self.grant("longshot")
            elif dist is not None and dist < NEAR:
                self.grant("pointblank")
            if head:
                self.grant("headshot")
        self.first = True

    def zone(self):
        self.zones += 1
        self.zones % 3 == 0 and self.grant("objective")

    def assisted(self):
        self.assists_made += 1
        self.assists_made % 5 == 0 and self.grant("assist")
