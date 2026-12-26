"""Team match (times and limit of Domination from the game): scores, clock, winner and end screens.
op272 = state, duration, time left, 0, paused; op33 = points of the 12 teams; op277 = limit; op282 = visible clock;
op278 = list of winning teams (empty = draw); op271 = rounds; op486 = overtime. States: 10 preparation (doors close), 11 in game, 13 end of a round, 15 VICTORY/DEFEAT/DRAW, 16 the best player (mvp.py), 17 WINNERS/DEFEATED.
"""

import os
import struct
import time


def varint(v):
    o = b""
    while v > 0x7F:
        o += bytes([v & 0x7F | 0x80])
        v >>= 7
    return o + bytes([v])


def zz(v):
    return varint(v << 1)


PREPARES, IN_GAME, ROUND_ENDED, ENDED, PRESENTS, RESULTS = 10, 11, 13, 15, 16, 17
SCENE = 9  # seconds of the scene of the best player
RESULTS_LAST = 20, 8  # seconds of the results: as in the game, and for somebody who plays on their own
BETWEEN = 8  # seconds from one round to the preparation of the next
LEAST = 5  # seconds of preparation of the second round, even without warm-up
LATE, LATEST = 3, 180  # overtime: seconds since somebody was at it for it to start, and the longest it lasts


def op272(stage, lasts=0, remains=None, pause=False):
    ms = int(lasts * 1000)
    return zz(stage) + zz(ms) + zz(ms if remains is None else int(remains * 1000)) + zz(0) + bytes([pause])


def op487(lasts, pause=False):
    ms = int(lasts * 1000)
    return zz(ms) + zz(ms) + bytes([pause]) + zz(ms)  # second clock: in Occupy, "the zone expires in"


def op488(roles):
    return b"".join(map(zz, (list(roles) + [0] * 12)[:12])) + b"\0"  # role of each team: 1 attacker, 2 defender, 0 none


def op271(done, lasts=None):
    """rounds played [(duration, time played, winner or None, points)] and, with lasts, the one under way"""
    b = varint(len(done) + (lasts is not None))
    for whole, played, wins, points in done:
        b += (
            zz(int(whole * 1000))
            + zz(int(played * 1000))
            + (b"\0" if wins is None else b"\1" + zz(wins))
            + varint(12)
            + b"".join(map(zz, [*points] + [0] * 10))
        )
    if lasts is not None:
        b += zz(int(lasts * 1000)) + b"\0\0" + varint(12) + bytes(12)
    return b + b"".join(zz(sum(r[2] == team for r in done)) for team in range(12)) + b"\0"


def op486(left=None, drains=0.0, stopped=False):
    """bar of the overtime: what is left of it, from 0 to 1, and how much goes each second; without left, none"""
    on = left is not None
    return struct.pack("<2f", left if on else -1, drains if on else 0) + bytes([on | (on and stopped) << 1])


def op472(lasts, remains):
    """time to beat, counting down on the screen"""
    return b"\1" + zz(int(lasts * 1000)) + zz(int(remains * 1000)) + b"\0\0" + zz(2) + b"\0"


def op33(points):
    return b"".join(map(zz, list(points) + [0] * (12 - len(points))))


def op273(lasts):
    return zz(int(lasts * 1000)) * 22  # duration of each state; it starts the clock even when the state does not change


def op278(winners):
    return varint(len(winners)) + b"".join(map(zz, winners)) + b"\0"


def op471(kind, agent=0, entity=0, value=0):
    """something of the mode that the game shows or says: kind = its place in the list of notices of the game; agent and entity = positions in the table"""
    return zz(kind) + varint(agent) + varint(entity) + zz(value)


BIT = False


def combine(parts):
    """Message with one-bit fields (True or False among its parts): the game keeps them eight by eight in a byte, which goes where the first of each eight falls"""
    o = bytearray()
    n, at = 8, 0
    for p in parts:
        if not isinstance(p, bool):
            o += p
            continue
        if n == 8:
            at = len(o)
            o += b"\0"
            n = 0
        o[at] |= p << n
        n += 1
    return bytes(o)


NAMED = "4F408CC9262A9E45928415589F6E2459"  # what the game puts in a text that is not one of its own
STATISTICS = {5: "deaths", 11: "kills", 25: "zones", 26: "points", 28: "assists"}  # place of each one among the 59 of the summary


def op285(wins, mvp, mine, teams, named=0):
    """Summary of the match (mode+0x558): winning team, team of the best player, mine (12 = none) and the players of each team, the best first.
    teams = [[sheet of the player (scoreboard.py), ...], ...], six at most. named = index of NAMED, for the texts that are written as they are"""
    P = [bytes(9) + b"\1" + bytes(23) + zz(wins) + zz(mvp) + zz(mine)]
    for e in range(12):
        L = teams[e][:6] if e < len(teams) else []
        P.append(varint(len(L)))
        for j in L:
            n = j["title"].encode()[:40]
            stats = [0.0] * 59
            for k, what in STATISTICS.items():
                stats[k] = float(j[what])
            text = varint(named) + varint(len(n)) + n + varint(0xFFFFFFFF)
            P += [varint(j["i"]) + j["ident"] + text + bytes(20) + struct.pack("<59f", *stats) + zz(1) + bytes(34), BIT]
        P.append(bytes(2))
    return combine(P + [BIT] * 3 + [bytes(13), BIT, bytes(20), BIT, bytes(6), BIT, bytes(1)] + [BIT] * 3 + [bytes(46), BIT])


class Match:
    """send(op, body, text) sends to the game. mine = team of the player (op147+0x74c)"""

    kills = True  # kills give points (not in the zone modes)

    def __init__(self, send, minutes=None, limit=None, mine=0, watch=time.time, warmup=None):
        self.send, self.mine, self.watch = send, mine, watch
        self.lasts = 60 * float(os.environ.get("FR_MINUTES", "10") if minutes is None else minutes)
        self.limit = int(os.environ.get("FR_LIMIT", "750") if limit is None else limit)  # points to win (0 = by time only)
        self.warmup = float(os.environ.get("FR_PREPARES", "20") if warmup is None else warmup)  # seconds with the doors close (Zone Control: 20)
        self.stage = None
        self.until = 0
        self.held = None  # seconds left while the clock is stopped
        self.points = [0, 0]
        self.rounds, self.round, self.done = 1, 0, []  # how many a match has, the current one from 0 and those played
        self.began = 0  # when the current one started
        self.beat = None  # seconds the first attack took to get everything: the second has to be quicker
        self.late = None  # overtime: [seconds left, last time looked at, when it ends at the latest, whether it is stopped]
        self.mode = None  # the zones or whatever the mode has: they say whether there is overtime
        self.show = None  # mvp.py: the scene of the best player
        self.goes_on = None  # goes_on() -> True if it has already started something else (map rotation)
        self.alone = lambda: False  # a single player: nobody else is reading the results
        self.names = None  # names() -> index of NAMED in the table
        self.board = None  # in the modes with RULES, the scoreboard: it knows how each player sees the teams
        self.counted = None  # where everybody plays on their own, which number of the scoreboard counts
        self.order = None  # order() -> [[sheets of team 0, the best first], [team 1]] for the final summary

    def place(self, stage, lasts):
        self.stage = stage
        self.held = None
        self.stops_late()
        self.until = self.watch() + lasts
        if stage == IN_GAME:
            self.began = self.watch()
        self.send(272, op272(stage, lasts), f"op272 state {stage}, {lasts:g} s")

    def begins(self):
        self.points = [0, 0]
        self.round, self.done, self.beat = 0, [], None
        self.tell_rounds(self.lasts)
        self.send(278, op278([]), "op278 without winner")
        self.send(277, zz(self.limit), f"op277 limit {self.limit}")
        self.tells_points()
        self.send(282, b"\1", "op282 visible clock")
        if self.warmup:
            self.start_up(PREPARES, self.warmup)
        else:
            self.start_up(IN_GAME, self.lasts)

    def tell_rounds(self, lasts=None):
        self.rounds > 1 and self.send(271, op271(self.done, lasts), f"op271 round {self.round + 1} of {self.rounds}")

    def start_up(self, stage, lasts):  # from paused to running: that is how the clock starts
        self.send(273, op273(lasts), "op273 duration of the states")
        self.send(272, op272(stage, lasts, pause=True), "op272 paused")
        self.place(stage, lasts)

    def repeats(self):
        """the whole state, for whoever arrives halfway through the match"""
        q = max(0, self.until - self.watch()) if self.held is None else self.held
        stage = RESULTS if self.stage == PRESENTS else self.stage  # they do not have the scene
        self.tell_rounds(self.lasts if self.stage in (PREPARES, IN_GAME) else None)
        self.send(278, op278([]), None)
        self.send(277, zz(self.limit), None)
        self.tells_points()
        self.send(282, b"\1", None)
        self.send(273, op273(q), None)
        self.send(272, op272(stage, q, pause=True), None)
        self.send(272, op272(stage, q, pause=self.held is not None), f"op272 repeats the state {stage}, left {q:.0f} s")

    def point(self, team, n=1):
        if self.stage != IN_GAME:
            return
        self.stands(team, self.points[team] + n)

    def stands(self, team, n):
        """that team has n points now: where something moves back and forth they can go down too"""
        if self.stage != IN_GAME or n == self.points[team]:
            return
        self.points[team] = n
        self.tells_points()
        if self.limit and self.points[team] >= self.limit or self.round and team == self.mode.attacker and self.points[team] > self.points[1 - team]:
            self.finish()

    def seen(self, q=None):
        """the score, as that player sees it: of the two teams or, where everybody plays on their own, theirs and that of the best of the others"""
        if not self.counted:
            return self.points[::-1] if q and self.board and q.team else self.points
        kills = {j["team"]: j[self.counted] for j in self.board.J.values()}
        own = kills.pop(q.team, 0) if q else None
        L = sorted(kills.values(), reverse=True) + [0, 0]
        return L[:2] if q is None else [own, L[0]]

    def tells_points(self):
        from server.scoreboard import stop  # scoreboard does not depend on match_state, but this way the module can be used on its own

        a, b = self.seen()
        stop(self.send, 33, lambda q: op33(self.seen(q)), f"op33 {a}-{b}")

    def counts(self):
        """somebody has brought down somebody, where everybody plays on their own"""
        if self.counted and self.stage == IN_GAME:
            self.tells_points()
            if self.limit and self.seen()[0] >= self.limit:
                self.finish()

    def reach(self, team, n):
        """that team has n points in all"""
        n > self.points[team] and self.point(team, n - self.points[team])

    def extend(self, seconds):
        """Adds time to the match under way"""
        self.until += seconds
        if self.beat:
            self.until = min(self.until, self.began + self.beat)
        self.until > self.watch() and self.stops_late()
        q = max(0, self.until - self.watch())
        self.send(272, op272(IN_GAME, max(self.lasts, q), q), f"op272 left {q:.0f} s")

    def hold(self, on):
        """stops the clock of the match under way, or lets it go on"""
        if self.stage != IN_GAME or on == (self.held is not None):
            return
        if on:
            self.held, self.until = max(0, self.until - self.watch()), float("inf")
        q = self.held
        if not on:
            self.held, self.until = None, self.watch() + q
        self.send(272, op272(IN_GAME, self.lasts, q, on), f"op272 clock {'stopped' if on else 'goes on'}, left {q:.0f} s")

    def sets(self, seconds):
        """what is left of the match, or of the round, from now on"""
        self.until = self.watch() + seconds
        self.send(272, op272(IN_GAME, max(self.lasts, seconds), seconds), f"op272 left {seconds:.0f} s")

    def falls(self, team):
        self.kills and self.point(1 - team)  # somebody of that team dies

    def stops_late(self):
        if self.late:
            self.late = None
            self.send(486, op486(), "op486 no overtime")

    def goes_late(self):
        """the time is over: whether it goes on because somebody is still at it. The bar empties while nobody is"""
        full = self.mode.OVERTIME if self.mode else None
        t = self.watch()
        if full is None or self.beat and t >= self.began + self.beat:
            return False
        at_it = self.mode.pressing()
        if not full:
            return at_it
        if not self.late:
            if t - self.mode.pressed > LATE:
                return False
            self.late = [full, t, t + LATEST, None]
        L = self.late
        stopped = at_it and t < L[2]
        L[0] -= 0 if L[3] else t - L[1]
        L[1] = t
        if stopped != L[3] and L[0] > 0:
            L[3] = stopped
            self.send(486, op486(L[0] / full, 1 / full, stopped), f"op486 overtime, {'stopped' if stopped else 'goes'}, left {L[0]:.1f} s")
        return L[0] > 0

    def ends_round(self):
        """the attack is over and the teams change sides"""
        a = self.mode.attacker
        whole = bool(self.limit) and self.points[a] >= self.limit
        t = self.watch() - self.began
        self.done.append((self.lasts, t, a if whole else 1 - a, list(self.points)))
        if whole:
            self.beat = t
        self.tell_rounds()
        self.place(ROUND_ENDED, self.mode.BETWEEN)

    def round_won(self, team):
        """a round worth one point is over; without a team, nobody wins it"""
        if self.stage != IN_GAME:
            return
        if team is not None:
            self.points[team] += 1
            self.tells_points()
        self.done.append((self.lasts, self.watch() - self.began, team, list(self.points)))
        self.tell_rounds()
        nobody = sum(r[2] is None for r in self.done)
        if self.limit and max(self.points) >= self.limit or self.round + 1 >= self.rounds or nobody >= self.mode.DRAWS:
            self.ends()
        else:
            self.place(ROUND_ENDED, self.mode.BETWEEN)

    def next_round(self):
        self.round += 1
        self.mode.restart()
        lasts = min(self.lasts, self.beat or self.lasts)
        self.tell_rounds(lasts)
        self.start_up(PREPARES, self.mode.AGAIN or max(self.warmup, LEAST))

    def winner(self):
        """team that wins, or None. With everything taken by both, whoever was quicker: the second, or it would not have had time"""
        a, b = self.seen()
        if self.counted:
            return None if a == b else max(self.board.J.values(), key=lambda j: j[self.counted])["team"]
        if self.board:
            return self.mode.wins()
        if a == b:
            return self.mode.attacker if self.round and self.limit and a >= self.limit else None
        return 0 if a > b else 1

    def finish(self):
        """the time is over, or a team has what it takes to win"""
        if self.mode and self.mode.ONE_LIFE:
            return self.round_won(self.mode.time_over())
        if self.round + 1 < self.rounds:
            return self.ends_round()
        self.ends()

    def ends(self):
        from server.scoreboard import stop

        w = self.winner()
        g = [] if w is None else [w]
        if self.order:
            side = self.board.side if self.board else lambda team, q: team
            e = lambda q: side(q.team, q) if q else self.mine
            wins = lambda q: side(w, q) if g else 12
            best = [j for j in (self.board.best() if self.board else sum(self.order(None), [])) if not g or j["team"] == w]
            best = max(best, key=lambda j: j["points"], default=None)  # of those who win; if nobody does, of everybody
            named = self.names() if self.names else 0
            row = lambda q: op285(wins(q), side(best["team"], q) if best else e(q), e(q), self.order(q), named)
            stop(self.send, 285, row, f"op285 summary: winner {w}, the best {best and best['title']}")
            self.show and best and self.show.choose(best["u"])
        stop(self.send, 278, lambda q: op278([self.board.side(x, q) for x in g] if self.board else g), f"op278 winner {g}")
        self.place(ENDED, 7)

    def manual(self, op, b):
        """Somebody has sent these messages by hand: keep track of them"""
        v = []
        n = i = 0
        for x in b[:-1] if op == 272 else b:
            n |= (x & 0x7F) << i
            i += 7
            if x < 0x80:
                v.append(n >> 1)
                n = i = 0
        if op == 33:
            self.points = v[:2]
        elif op == 272:
            self.stage = v[0]
            self.until = float("inf") if b[-1] or not v[1] else self.watch() + v[2] / 1000

    def turn(self):
        """Call it often: moves to the next state when the time runs out"""
        if self.stage is None or self.watch() < self.until:
            return
        if self.stage == PREPARES:
            self.start_up(IN_GAME, min(self.lasts, self.beat or self.lasts))
        elif self.stage == IN_GAME:
            self.goes_late() or self.finish()
        elif self.stage == ROUND_ENDED:
            self.next_round()
        elif self.stage == ENDED and self.show and self.show.i is not None:
            self.place(PRESENTS, SCENE)
            self.show.starts()
        elif self.stage == PRESENTS and self.alone():
            self.skip()  # the results are cards over an empty place of the map: nothing to see for somebody on their own
        elif self.stage in (ENDED, PRESENTS):
            self.show and self.show.ends()
            self.place(RESULTS, RESULTS_LAST[self.alone()])
        else:
            self.another()

    def another(self):
        """the next match: of the rotation, or this one again"""
        if not self.goes_on or not self.goes_on():
            self.begins()

    def can_skip(self):
        return self.stage in (PRESENTS, RESULTS) and self.alone()

    def skip(self):
        """whoever plays on their own does not have to wait for the next match"""
        if not self.can_skip():
            return False
        self.show and self.show.ends()
        self.another()
        return True
