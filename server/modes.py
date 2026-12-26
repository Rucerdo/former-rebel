"""Modes and maps that can be played. Zones (outline and height) and spawn points: original ones of the game (data/maps.json).
The chosen mode is saved in state/mode.json; FR_MODE and FR_MAP win over it. Live change: order "mode MODE MAP"."""

import json
import os
import random

import paths
from server import tables
from server.capture import NOBODY, Capture
from server.flags import Flags
from server.kill_modes import Deathmatch, FreeForAll, HotShot
from server.match_state import IN_GAME, op487, varint, zz
from server.own_modes import LADDER, GunGame, Infected
from server.rounds import Bomb, Elimination
from server.vehicle import Escort, Tilt
from server.zone_control import Control

FILE = paths.state("mode.json")
MAPS = tables.maps()


class Domination(Capture):
    """Three zones at once. The linear maps did not have it: their zones A, C and E are used (own adaptation)"""

    def charge(self):
        for n, k in enumerate(self.arena["domination"]):
            self.place(**self.arena["zones"][k], letter=n + 1)
        super().charge()  # and the ones placed by hand


class Occupy(Capture):
    """A zone that moves every 60 s; it belongs at once to whoever is inside, alone, and gives 1 point per second. It opens 10 s after the start, and the
    next one shows, still closed, 10 s before its turn. The clock of the match stops while somebody holds it"""

    TAKES = 1
    MOVES = 60
    CLOSED = 10

    def charge(self):
        self.roles()
        self.order = list(self.arena["occupy"])
        if self.arena["phases"]:  # a linear map: it did not have this mode, nor an order
            random.shuffle(self.order)
        self.n = 0
        self.changes_at = None  # the clock starts with the match
        self.shows(0)

    def shows(self, n):
        self.place(**self.arena["zones"][self.order[n % len(self.order)]], letter=4, locked=True)

    def new_one(self, pos):
        pass

    def store(self):
        pass

    def restart(self):
        self.take_off()
        self.n = 0
        self.changes_at = None
        self.shows(0)

    def counts(self, seconds):
        self.changes_at = self.watch() + seconds
        self.send(487, op487(seconds), f"op487 the zone changes in {seconds} s")

    def repeats(self):
        super().repeats()
        if self.changes_at:
            self.send(487, op487(max(0, self.changes_at - self.watch())), None)

    def turn(self):
        if self.Z and self.pvp.stage == IN_GAME:
            if self.changes_at is None:
                self.counts(self.CLOSED)
            remains = self.changes_at - self.watch()
            now = self.Z[0]
            if now["locked"]:
                if remains <= 0:
                    self.opens(now)
            elif remains <= 0:
                self.remove(now)
                self.n += 1
                self.opens(self.Z[0])
            elif remains <= self.CLOSED and len(self.Z) == 1:
                self.shows(self.n + 1)
        super().turn()
        if self.Z and self.pvp.stage == IN_GAME:
            self.pvp.hold(self.Z[0]["owner"] != NOBODY and not self.Z[0].get("contest"))

    def opens(self, z):
        z["locked"] = False
        self.send_to(z)
        self.counts(self.MOVES)

    def zone(self, z, team, n, dt):
        if not z["locked"]:
            owner = team if n else NOBODY
            if owner != z["owner"]:
                z.update(self.fresh() | dict(owner=owner, holder=owner, prog=float(n > 0)))

    def scores(self, z):
        return not z.get("contest")


# name: (text, UID of the mode, class, limit, minutes)
MODES = {
    "domination": ("Domination", "32D246155A84B74C000081A5896DB545", Domination, 750, 10),
    "occupy": ("Occupy", "32D246155B16ED5F0000E1F253397A48", Occupy, 250, 5),
    "zonecontrol": ("Zone Control", "4EF8D9875F2891120002D553BFFEDF15", Control, 500, 3),
    "deathmatch": ("Team Deathmatch", "4EF8D9875D1CDE0F00032C3AEB9794A9", Deathmatch, 100, 10),
    "freeforall": ("Free For All", "4EF8D9875D1CDE0F00032C3AEB9794A9", FreeForAll, 30, 10),  # for the game, it is a Team Deathmatch
    "gungame": ("Gun Game", "4EF8D9875D1CDE0F00032C3AEB9794A9", GunGame, len(LADDER), 10),  # these two are of this project (own_modes.py)
    "infected": ("Infected", "4EF8D9875D1CDE0F00032C3AEB9794A9", Infected, 12, 4),
    "hotshot": ("Hot Shot", "7720D958630506B0000A4A30569EEE87", HotShot, 125, 10),
    "elimination": ("Team Elimination", "D78CAF685A53A145000011F85E72783F", Elimination, 4, 1.5),
    "bomb": ("Bomb!", "7720D9586455AB3200030345C139D9C6", Bomb, 6, 2),
    "flags": ("Capture the Flag", "CE92A1AE61DC68140002BBCEB697A029", Flags, 4, 10),
    "escort": ("Escort", "4EF8D9875D5DC71E000EAB761BC7B13A", Escort, 1000, 5),
    "tilt": ("Tilt", "3AC9E538636C2ACB0004D63BE1A978A9", Tilt, 100, 10),
}


def fits(mode, arena):
    """whether that mode can be played on that map"""
    return mode in MODES and arena in MAPS and mode in MAPS[arena]["modes"]


def closest(mode, arena):
    """that map, or the first one where the mode can be played"""
    return arena if fits(mode, arena) else next(a for a in MAPS if fits(mode, a))


def surprise(mode, arena):
    """another map of that mode, at random; the same one if there is no other"""
    return random.choice([a for a in MAPS if fits(mode, a) and a != arena] or [arena])


def same_world(a, b):
    """the game only loads another world when it joins a match"""
    return MAPS[a]["world"] == MAPS[b]["world"]


def rules(mode):
    """the ones that make it necessary to join again"""
    return MODES[mode][2].RULES


def chosen():
    """(mode, map) to start with"""
    try:
        with open(FILE) as f:
            v = json.load(f)
    except (OSError, ValueError):
        v = {}
    m, p = os.environ.get("FR_MODE") or v.get("mode"), os.environ.get("FR_MAP") or v.get("arena")
    m = m if m in MODES else "domination"
    return m, closest(m, p if p in MAPS else "midway")


def store(mode, arena):
    with open(FILE, "w") as f:
        json.dump(dict(mode=mode, arena=arena), f)


def create(mode, arena, send, uid_table, pvp, where, **k):
    """Prepares the match (limit and duration) and returns the zones of the mode"""
    _, _, group, limit, minutes = MODES[mode]
    pvp.limit = int(os.environ.get("FR_LIMIT", limit))
    pvp.lasts = 60 * float(os.environ.get("FR_MINUTES", minutes))
    pvp.kills = group.KILLS
    pvp.counted = group.COUNTS if group.ALONE else None
    z = group(send, uid_table, pvp, where, **k)
    pvp.mode, pvp.rounds = z, group.ROUNDS
    z.arena = MAPS[arena]
    z.returns = z.arena["returns"].get("domination" if issubclass(group, Deathmatch) else mode, [])
    return z


def uids(mode, arena):
    return [MODES[mode][1], MAPS[arena]["uid"]]


def uid_bytes(u):
    return varint(int(u[16:], 16)) + varint(int(u[:16], 16))


def op335(arena):
    """Active layer of the navigation mesh: [key, variant]. Without it the game does not load the mesh and climbing is impossible (the ledges come from there)"""
    key, variant = MAPS[arena]["mesh"]
    return b"\1" + varint(key) + varint(variant)


def change_table(b, mode, arena):
    """Puts world, mode and map in the op26 table generated with Domination and Times Square"""
    first = MAPS["times"]
    for a, n in zip((first["world"], MODES["domination"][1], first["uid"]), (MAPS[arena]["world"], *uids(mode, arena))):
        assert b.count(uid_bytes(a)) == 1
        b = b.replace(uid_bytes(a), uid_bytes(n))
    return b


def op26_mode(mode, arena):
    return b"\0\2" + b"".join(map(uid_bytes, uids(mode, arena)))


ICON = {
    "domination": 2015809202,
    "occupy": 2171751626,
    "zonecontrol": 3327647141,
    "deathmatch": -654991376,
    "freeforall": -654991376,
    "gungame": -654991376,
    "infected": -654991376,
    "hotshot": 1892785747,
    "elimination": -951374393,
    "bomb": 1654344807,
    "flags": -933799571,
    "escort": 889114635,
    "tilt": 889114635,
}  # identifiers in the icon sheet of the game
KIND = {
    "domination": 3,
    "occupy": 5,
    "zonecontrol": 18,
    "deathmatch": 0,
    "freeforall": 0,
    "gungame": 0,
    "infected": 0,
    "hotshot": 36,
    "elimination": 1,
    "bomb": 41,
    "flags": 30,
    "escort": 9,
    "tilt": 37,
}  # PvPGameModeType: picks the scoreboard of each mode (46 = one without its own)


def icon(mode, b):
    """puts in an op267 the kind of mode (third value), the points to win (byte 35: the arcs of the scoreboard) and the icon between the scores (the two empty texts at the end). Both indices of b take one byte"""
    t = f'mySpriteId = {ICON[mode]}, mySpritesheet = F"battlecat/ui/spritesheets/bc_ui_gamemode.spritesheet"'.encode()
    t = varint(len(t)) + t
    i = b.rindex(b"\0\0\2\0\0")
    assert i == 37
    return b[:2] + zz(KIND[mode]) + b[3:35] + zz(int(os.environ.get("FR_LIMIT", MODES[mode][3]))) + b[36:37] + t + t + b[39:]


def op267(i, b, mode):
    """mode, map and the map again (the drawing of the radar comes from it): positions i and i+1 of the table; b = the op267 of entry_messages.json"""
    b = icon(mode, b)
    return varint(i) + varint(i + 1) + b[2:16] + varint(i + 1) + b[17:]
