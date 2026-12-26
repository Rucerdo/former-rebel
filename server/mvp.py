"""The best player of the match, shown at the end: each game plays one of its scenes with a double dressed like them.

Every map has one to four stages with the 96 scenes (data/scenes.json), and each game uses the stage nearest its own character: the double waits
on that one. Afterwards, on the results, each player can give an emoji to one of their team, once; the bots of the team do it too."""

import math
import random
import time

from server import bot_mind, equipment, tables
from server.bots import AGENT, ANNOUNCER, CHARACTERS, FAC, op3, op26, op32, op153
from server.match_state import PRESENTS, RESULTS
from server.proxy import varint
from server.scoreboard import bot_account, stop
from server.scripts import new_name
from server.skills import Reader

READY, STOPS, PLAYS = 1, 3, 4  # orders of the op115
ABOVE = 0.05  # metres: some stages are a little under their floor
UID = "5844454649414E54%016X"


def op115(scene, order, who=None):
    """a scene of the game: ready, play (with whom) or stop"""
    return varint(scene) + bytes([order]) + (b"\0" if who is None else b"\1\0\1" + varint(who))


def op491(votes):
    """emojis that each one has been given: [(index of who, [indices of the emojis])]"""
    return varint(len(votes)) + b"".join(varint(i) + varint(len(L)) + b"".join(map(varint, L)) for i, L in votes)


def read_vote(m):
    """op492: whom a player gives an emoji to, and which one"""
    r = Reader(m)
    r.number()
    who, _, emoji = [f"{high:016X}{low:016X}" for low, high in [(r.number(), r.number()) for _ in range(3)]]
    return who, emoji


def nearest(stages, p):
    return min(stages, key=lambda s: math.dist(s[:3], p)) if p else stages[0]


class Show:
    """room = room.Room. The match (match_state.py) says when: choose, starts, ends"""

    def __init__(self, room, watch=time.time):
        self.S, self.watch = room, watch
        self.i = self.scene = None  # index of the double and of its scene
        self.given = {}  # who -> (to whom, emoji)
        self.waiting = []  # what the bots are about to give: (when, who)

    def choose(self, u):
        """that is the best player: the double goes to its place while the victory is on the screen"""
        self.ends()
        self.given.clear()
        self.waiting = []
        stages = tables.load("maps")[self.S.arena].get("stages")
        x = self.S.rv.passives.person(u)
        try:
            scenes = tables.load("scenes")
        except SystemExit:  # installed with an older version
            scenes = None
        if not stages or not scenes or not x:
            return
        bot = hasattr(x, "mind")
        e = dict(faction=x.who, character=x.clothes) if bot else x.double.wears
        f = e and FAC.get(str(e["faction"]))
        L = f and CHARACTERS.get(int(e["faction"]))
        if not L:
            return
        c = L[min(e.get("character") or 0, len(L) - 1)]
        S, send = self.S, self.S.send
        scene = random.choice(list(scenes.values()))[bool(c.get("female"))]
        i = self.i = S.n
        name = new_name()
        send(
            26, op26([UID % random.randrange(1 << 40, 1 << 48), (f["skills"] or FAC["0"]["skills"])[0], c["uid"], ANNOUNCER, scene]), "op26 double of the best"
        )
        self.scene = i + 4
        S.fresh(i)
        account = bot_account(name, x.title)
        spot = lambda q: nearest(stages, q and q.pos())
        place = lambda q: ([spot(q)[0], spot(q)[1] + ABOVE, spot(q)[2]], math.radians(spot(q)[3]))
        no = random.randrange(1000, 30000)
        body = lambda q: op32(*place(q), i, no, 100, S.scoreboard.side(x.team, q), int(e["faction"]), i + 1, i + 2, i + 3, account, x.title)
        stop(send, 32, body, f"op32 the best: {x.title}")
        j = S.n
        send(26, op26([equipment.clothes(e), UID % random.randrange(1 << 40, 1 << 48)]), "op26 clothes of the best")
        send(153, op153(i, j + 1, j, 2), "op153 clothes of the best")
        stop(send, 3, lambda q: op3(i, 0, 16, *place(q), 0, 100), None)
        if not bot or x in S.rv.L:
            self.waiting = [(self.watch() + 9 + random.uniform(6, 14), b.u) for b in S.rv.L]

    def starts(self):
        """whether there is a scene: without it, that part of the end is a black screen"""
        if self.i is None:
            return False
        self.S.send(115, op115(self.scene, READY), "op115 scene ready")
        self.S.send(115, op115(self.scene, PLAYS, self.i), "op115 scene of the best")
        return True

    def ends(self):
        if self.i is not None:
            self.S.send(115, op115(self.scene, STOPS), "op115 end of the scene")
            self.S.send(79, b"\1" + varint(self.i), "op79 removes the double of the best")
        self.i = None

    # --- emojis
    def turn(self):
        while self.waiting and self.S.pvp.stage == RESULTS and self.watch() >= self.waiting[0][0]:
            _, u = self.waiting.pop(0)
            b = self.S.rv.passives.person(u)
            L = [x for x in self.S.scoreboard.best() if b and x["team"] == b.team and x["u"] != u]
            emoji = L and bot_mind.answer(True)
            emoji and self.gives(u, L[0]["u"], emoji)

    def gives(self, who, whom, emoji):
        """each one, once, to somebody else of their team"""
        J = self.S.scoreboard.J
        if self.S.pvp.stage not in (PRESENTS, RESULTS) or who in self.given or who == whom or not {who, whom} <= set(J) or J[who]["team"] != J[whom]["team"]:
            return
        self.given[who] = whom, self.S.efb.paint.put(emoji)[0]
        team = J[who]["team"]

        def votes(q):
            if q is None or q.team != team:
                return None
            to = {}
            for a, (b, k) in self.given.items():
                if a in J and b in J and J[a]["team"] == team:
                    to.setdefault(AGENT if q.u == b else J[b]["i"], []).append(k)
            return op491(sorted(to.items()))

        stop(self.S.send, 491, votes, None)
