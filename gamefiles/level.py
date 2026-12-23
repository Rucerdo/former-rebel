"""Zones, spawn points and doors of the six maps, from the baked level of the installed game."""

import math
import re

from gamefiles import bv2

LEVEL = "battlecat/baked_maps/1246cac96373d7f60004b07352021eb0/"
# short name used everywhere: sheet of the map
MAPS = {
    "midway": "map_coneyisland_escort",
    "daytona": "map_street_race",
    "zoo": "map_nationalzoo",
    "times": "map_timessquare",
    "foundry": "map_foundry",
    "signal": "map_signal",
}
ZONE_CONTROL = 18  # PvPGameModeType Control2
ATTACK_SECTORS, DEFENCE_SECTORS = (3, 5, 7), (4, 6, 8)  # one per phase
PHASES = {"zoo": ["AB", "C", "DE"]}  # zones in play in each phase
USUAL_PHASES = ["AB", "CD", "E"]
DOORWAY = 1.6  # metres around a barrier where the door it belongs to can be
SPAWN_AREA = 120
MARKS = (b"apture", b"spawnPointType", b"spawn_barrier", b"oor", b"Interactable", b"Elevator_Gate")


def _position(node):
    rows = [bv2.floats(r) for r in node["matrix"][:3]]
    return [r[3] for r in rows], rows


def _entities(archive):
    for name in archive:
        if not name.startswith(LEVEL) or not name.endswith((".mbucket", ".mbakedlevel")):
            continue
        data = archive.read(name)
        if not any(m in data for m in MARKS):
            continue
        tag = re.search(r"\[([0-9a-f]{32})\]\.mbucket$", name)
        try:
            nodes = bv2.read(data)
        except ValueError:
            continue
        for node in nodes:
            if isinstance(node, dict) and isinstance(node.get("matrix"), list) and isinstance(node.get("uid"), tuple):
                if len(node["uid"]) == 4 and all(isinstance(r, tuple) and len(r) == 4 for r in node["matrix"][:3]):
                    yield tag and tag[1].upper(), node


def _opens(name):
    """Doors, gates and breakable panels that close a spawn room; not their frames nor the doors that never move."""
    lower = name.lower()
    if "frame" in lower or "static" in lower:
        return False
    return "door" in lower or "interact" in lower or "gate" in lower


def _zone(node):
    """Capture zone: outline, floor and height, or None when the entity is something else."""
    volume = node.get("coreVolume")
    if not isinstance(volume, dict):
        return None
    settings = [m for m in volume.get("modifiers") or [] if isinstance(m, dict) and m.get("type") == "VolumeModifier_CapturePoint"]
    label = settings and settings[0].get("myLabel")
    if not label or not 1 <= label <= 5:
        return None
    (x, y, z), rows = _position(node)
    points = [bv2.floats(p) for p in volume["vertices"]]
    outline = [[round(x + rows[0][0] * a + rows[0][2] * b, 2), round(z + rows[2][0] * a + rows[2][2] * b, 2)] for a, b in points]
    return "ABCDE"[label - 1], {"position": [round(v, 2) for v in (x, y, z)], "height": round(rows[1][1], 2), "outline": outline, "uid": bv2.uid(node["uid"])}


def build(archive, sheets):
    """sheets = {short name: {"uid": ...}}. Returns (maps with their zones and spawn points, doors)."""
    by_uid = {sheet["uid"]: m for m, sheet in sheets.items()}
    zones = {m: {**sheets[m], "phases": PHASES.get(m, USUAL_PHASES), "zones": {}} for m in MAPS}
    spawns, barriers, doors, seen = [], [], [], set()
    for tag, node in _entities(archive):
        uid, name = bv2.uid(node["uid"]), str(node.get("name", ""))
        if uid in seen:
            continue
        seen.add(uid)
        zone = _zone(node)
        if zone and tag in by_uid:
            zones[by_uid[tag]]["zones"].setdefault(*zone)
        elif "spawnPointType" in node:
            sectors = {c.get("sectorType") for c in node.get("components") or [] if isinstance(c, dict) and c.get("gameModeType") == ZONE_CONTROL}
            position, rows = _position(node)
            for side, order in (("attack", ATTACK_SECTORS), ("defence", DEFENCE_SECTORS)):
                spawns += [(side, order.index(s), position, round(math.degrees(math.atan2(rows[0][2], rows[2][2])))) for s in sectors if s in order]
        elif "spawn_barrier" in name:
            barriers.append((uid, _position(node)[0]))
        elif _opens(name):
            doors.append((uid, _position(node)[0]))
    for m in zones.values():
        m["zones"] = dict(sorted(m["zones"].items()))
        m["attack"], m["defence"] = [[], [], []], [[], [], []]

    def nearest(p):
        return min(((math.dist(z["position"], p), k) for k, m in zones.items() for z in m["zones"].values()), default=(9e9, None))

    for side, phase, p, heading in spawns:
        distance, m = nearest(p)
        if distance < 300:
            zones[m][side][phase].append([*(round(v, 2) for v in p), heading])
    gates = {m: [] for m in zones}
    for uid, p in barriers:
        m = nearest(p)[1]
        points = [s for side in ("attack", "defence") for phase in zones[m][side] for s in phase]
        if not any(math.hypot(s[0] - p[0], s[2] - p[2]) < SPAWN_AREA for s in points):
            continue
        leaves = [d for d in doors if math.hypot(d[1][0] - p[0], d[1][2] - p[2]) < DOORWAY and abs(d[1][1] - p[1]) < 3]
        for u, q in [(uid, p), *leaves]:
            entry = [u, *(round(v, 3) for v in q)]
            if entry not in gates[m]:
                gates[m].append(entry)
    return zones, gates
