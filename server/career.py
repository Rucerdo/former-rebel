"""What each player does in a match, besides what the scoreboard says. When it ends they are told, and it is added up on their own computer
(companion/career.py): the server keeps nothing."""

import collections
import time


class Feats:
    """of one player in one match"""

    def __init__(self, now):
        self.since = now
        self.heads = self.blows = self.abilities = self.streak = self.now = 0
        self.weapons = collections.Counter()


class Careers:
    def __init__(self, watch=time.time):
        self.watch = watch
        self.of = {}  # player -> Feats

    def begins(self, u):
        self.of[u] = Feats(self.watch())

    def restart(self, players):
        self.of.clear()
        for u in players:
            self.begins(u)

    def kill(self, killer, dies, weapon, head=False, ability=False, melee=False):
        x = self.of.get(dies)
        if x:
            x.now = 0
        x = self.of.get(killer)
        if not x or killer == dies:
            return
        x.now += 1
        x.streak = max(x.streak, x.now)
        x.heads += bool(head)
        if ability:
            x.abilities += 1
        elif melee:
            x.blows += 1
        elif weapon:
            x.weapons[weapon] += 1

    def of_match(self, u, sheet, mode, arena, finished, won=None):
        """sheet = theirs in the scoreboard; won = None if nobody did"""
        x = self.of.pop(u, None)  # only once
        if not x or not sheet:
            return None
        return dict(
            {k: sheet[k] for k in ("points", "kills", "deaths", "assists", "zones")},
            **{k: getattr(x, k) for k in ("heads", "blows", "abilities", "streak")},
            weapons=dict(x.weapons),
            seconds=round(self.watch() - x.since),
            mode=mode,
            map=arena,
            finished=finished,
            won=won,
        )
