"""Zones, spawn points and doors of every map, from the baked levels of the installed game."""

import collections
import math
import re

from gamefiles import bv2

BAKED = "battlecat/baked_maps/"
# The game keeps its maps in three worlds, and loads one when it joins a match. World: {short name used everywhere: sheet of the map}
WORLDS = {
    "1246CAC96373D7F60004B07352021EB0": {
        "midway": "map_coneyisland_escort",
        "daytona": "map_street_race",
        "zoo": "map_nationalzoo",
        "times": "map_timessquare",
        "foundry": "map_foundry",
        "signal": "map_signal",
        "jorvik": "map103",
    },
    "3668D4135E956C9F00031B698F4DFE2F": {
        "arena": "map_arena",
        "attica": "map301",
        "dumbo": "map_brooklyn",
        "echelon": "map302",
        "emporium": "map_broadway",
        "liberty": "map_libertyisland",
        "mayday": "map_mayday",
        "nudleplex": "map_nudle",
        "pueblito": "map_washington_memorial",
        "showtime": "map_broadcast_center",
        "clubhouse": "map303",
        "rockefeller": "map_rockefeller",
        "waterfront": "map_waterfront",
        "airspace": "map_aerospace",
        "mykonos": "map104",
        "barrio": "map108",
    },
    "71D852A85FB2F6030004321A380434F7": {
        "westend": "map_westend",
        "forest": "map304",
        "killstar": "map308",
        "razia": "map307",
        "skellcity": "map105",
        "carlyle": "map106",
        "skellcomplex": "map_bunker",
        "esperanza": "map305",
        "himalaya": "map212",
    },
}
MAPS = {short: sheet for maps in WORLDS.values() for short, sheet in maps.items()}
DOMINATION, OCCUPY, ZONE_CONTROL = 3, 5, 18  # PvPGameModeType
ELIMINATION, ESCORT, FLAGS, TILT, BOMB = 1, 9, 30, 37, 41
START_SECTORS = (1, 2)  # where each team starts; the following ones are the places to return to
ATTACK_SECTORS, DEFENCE_SECTORS = (3, 5, 7), (4, 6, 8)  # one per phase of Zone Control
OCCUPY_SCRIPT, CONTROL_SCRIPT = "scr_pvp_hdp.mscript", "scr_pvp_ctrl2.mscript"
ESCORT_SCRIPT, STOP_SCRIPT, TILT_SCRIPT = "scr_pvp_esc.mscript", "scr_pvp_esc_checkpoint.mscript", "scr_pvp_mightypotato.mscript"
BOMB_SCRIPT, FLAGS_SCRIPT, ELIMINATION_SCRIPT = "scr_pvp_gm_017.mscript", "scr_pvp_gm_006.mscript", "scr_pvp_tdm.mscript"
SCRIPTS = (OCCUPY_SCRIPT, CONTROL_SCRIPT, ESCORT_SCRIPT, STOP_SCRIPT, TILT_SCRIPT, BOMB_SCRIPT, FLAGS_SCRIPT, ELIMINATION_SCRIPT)
ESCORT_PATH, ESCORT_VEHICLE, STOP_VOLUME, STOP_EXTRA, TILT_PATH = 209, 220, 101, 106, 103  # inputs of the scripts with a vehicle
BOMB_SITES, BOMB_DETONATOR, FLAG_BASES, FLAG_SECTORS, TROPHY = (101, 102), 106, (176, 177), (172, 173), 154
VEHICLE = "4EF8D9875D647B1D0004FF8472DD9EDA"  # the one of the scripts that do not say it
SECTORS = ["", "InitialSectorTeamA", "InitialSectorTeamB", *("Sector" + chr(k) for k in range(65, 91))]  # their names, by number
PATH_STEP = 1.0  # metres between two points of a path
OCCUPY_ZONES, CONTROL_PHASES = 171, (204, 205, 206)  # inputs of those scripts that list their zones, in order
DOORWAY = 1.6  # metres around a barrier where the door it belongs to can be
SPAWN_AREA = 120
FAR = 300  # metres from the zones of a map from where a point is not of that map
CURVE_PARTS = 24  # straight pieces that stand for each piece of a curve
LOWEST_ZONE = 1.8  # metres; some have no height of their own
MARKS = (b"coreVolume", b"spawnPointType", b"spawn_barrier", b"oor", b"Interactable", b"Elevator_Gate", b"scr_pvp_", b"Dummy", b"SplinePath")


def folder(world):
    return f"{BAKED}{world.lower()}/"


def _position(node):
    rows = [bv2.floats(r) for r in node["matrix"][:3]]
    return [r[3] for r in rows], rows


def _entities(archive, world):
    """(uid of the layer it belongs to, entity)"""
    for name in archive:
        if not name.startswith(folder(world)) or not name.endswith((".mbucket", ".mbakedlevel")):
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
    if any(x in lower for x in ("frame", "static", "fake")):
        return False
    return "door" in lower or "interact" in lower or "gate" in lower


def _letter(node):
    """A-E when it is a capture zone with its letter"""
    volume = node.get("coreVolume")
    modifiers = volume.get("modifiers") if isinstance(volume, dict) else None
    label = next((m.get("myLabel") for m in modifiers or [] if isinstance(m, dict) and m.get("type") == "VolumeModifier_CapturePoint"), None)
    return "ABCDE"[label - 1] if label and 1 <= label <= 5 else None


def _zone(node):
    """Outline, floor and height of a volume"""
    (x, y, z), rows = _position(node)
    volume = node["coreVolume"]
    points, height = volume.get("vertices"), bv2.floats(volume["scale"])[1]
    if points:
        points = [bv2.floats(p) for p in points]
    else:  # a box: one metre wide before its scale, with its position in the middle
        points = [(-0.5, -0.5), (0.5, -0.5), (0.5, 0.5), (-0.5, 0.5)]
        y -= height / 2
    outline = [[round(x + rows[0][0] * a + rows[0][2] * b, 2), round(z + rows[2][0] * a + rows[2][2] * b, 2)] for a, b in points]
    return {"position": [round(v, 2) for v in (x, y, z)], "height": round(max(height, LOWEST_ZONE), 2), "outline": outline, "uid": bv2.uid(node["uid"])}


def _path(node):
    """points of a curve, a step apart at most, and its length"""
    origin, rows = _position(node)
    place = lambda p: [origin[k] + sum(rows[k][j] * p[j] for j in range(3)) for k in range(3)]
    points = node["curve"]["curve"]["controlpoints"]
    fine = []
    for a, b in zip(points, points[1:]):
        p, q = bv2.floats(a["position"]), bv2.floats(b["position"])
        out, into = bv2.floats(a["tangentout"]), bv2.floats(b["tangentin"])
        c, d = [x + y for x, y in zip(p, out)], [x + y for x, y in zip(q, into)]
        for k in range(CURVE_PARTS):
            t = k / CURVE_PARTS
            u = 1 - t
            fine.append(place([u**3 * p[j] + 3 * u * u * t * c[j] + 3 * u * t * t * d[j] + t**3 * q[j] for j in range(3)]))
    fine.append(place(bv2.floats(points[-1]["position"])))
    path, since = [fine[0]], 0.0
    for a, b in zip(fine, fine[1:]):
        since += math.dist(a, b)
        if since >= PATH_STEP or b is fine[-1]:
            path.append(b)
            since = 0.0
    return [[round(v, 3) for v in p] for p in path]


def along(path, p):
    """metres of the path at its point nearest to p"""
    best, done = (math.inf, 0.0), 0.0
    for a, b in zip(path, path[1:]):
        long = math.dist(a, b)
        t = max(0, min(1, sum((b[k] - a[k]) * (p[k] - a[k]) for k in range(3)) / (long * long or 1)))
        best = min(best, (math.dist([a[k] + (b[k] - a[k]) * t for k in range(3)], p), done + long * t))
        done += long
    return best[1]


class _World:
    """What there is in one world, sorted by what it is for"""

    def __init__(self, archive, world):
        self.volumes, self.scripts, self.points, self.paths = {}, [], {}, {}
        self.spawns, self.barriers, self.doors, self.stages = [], [], [], collections.defaultdict(list)
        seen = set()
        for tag, node in _entities(archive, world):
            uid, name = bv2.uid(node["uid"]), str(node.get("name", ""))
            if uid in seen:
                continue
            seen.add(uid)
            script = str(node.get("resource") or "").lower().rsplit("/", 1)[-1]
            if script in SCRIPTS:
                self.scripts.append((tag, script, node.get("scriptInput") or {}))
            elif node.get("type") == "SplinePath":
                self.paths[uid] = node
            elif node.get("type") == "Dummy":
                position, rows = _position(node)
                self.points[uid] = [*(round(v, 2) for v in position), round(math.degrees(math.atan2(rows[0][2], rows[2][2])))]
                name.endswith("/MvpPosition") and self.stages[tag].append(self.points[uid])
            elif isinstance(node.get("coreVolume"), dict):
                self.volumes[uid] = tag, node
            elif "spawnPointType" in node:
                position, rows = _position(node)
                sectors = {(c.get("gameModeType"), c.get("sectorType")) for c in node.get("components") or [] if isinstance(c, dict)}
                heading = round(math.degrees(math.atan2(rows[0][2], rows[2][2])))
                self.spawns.append((tag, sectors, position, [*(round(v, 2) for v in position), heading]))
            elif "spawn_barrier" in name.lower() or "spawn_barrier" in script:
                self.barriers.append((uid, _position(node)[0]))
            elif _opens(name):
                self.doors.append((uid, _position(node)[0]))

    def listed(self, script, field):
        """uids of the objects a script lists in one of its inputs, on their own or with a label"""
        found = [u.get("UID") if isinstance(u, dict) else u for u in script.get(field) or []]
        return [bv2.uid(u) for u in found if isinstance(u, tuple) and len(u) == 4]

    def letters(self, tag):
        """{uid: letter} of the capture zones of a map"""
        return {uid: _letter(node) for uid, (t, node) in self.volumes.items() if t == tag and _letter(node)}


def _objects(world, tag):
    """what each of the other modes has on that map: paths, sites, bases"""
    scripts = {name: inputs for t, name, inputs in world.scripts if t == tag}
    centre = lambda uid: [round(v, 2) for v in _position(world.volumes[uid][1])[0]]
    first = lambda name, field: next(iter(world.listed(scripts[name], field)), None)
    m = {}
    if ESCORT_SCRIPT in scripts:
        spline = first(ESCORT_SCRIPT, ESCORT_PATH)
        path, stops = _path(world.paths[spline]), []
        for t, name, inputs in world.scripts:
            if (t, name) != (tag, STOP_SCRIPT):
                continue
            uid = world.listed(inputs, STOP_VOLUME)[0]
            volume = world.volumes[uid][1]
            how = next(x for x in volume["coreVolume"]["modifiers"] if x.get("type") == "VolumeModifier_GameModeCheckpoint")
            waits, last = bv2.floats([how.get("waitingTime", 0)])[0], bool(how.get("isLastCheckpoint"))
            stops.append(
                dict(
                    uid=uid,
                    at=round(along(path, _position(volume)[0]), 1),
                    waits=waits,
                    extra=inputs.get(STOP_EXTRA, 0),
                    last=last,
                )
            )
        m["escort"] = dict(spline=spline, vehicle=first(ESCORT_SCRIPT, ESCORT_VEHICLE) or VEHICLE, path=path, stops=sorted(stops, key=lambda s: s["at"]))
    if TILT_SCRIPT in scripts and "escort" in m:
        spline = first(TILT_SCRIPT, TILT_PATH)
        m["tilt"] = dict(spline=spline, vehicle=m["escort"]["vehicle"], path=_path(world.paths[spline]))
    if BOMB_SCRIPT in scripts:
        m["bomb"] = dict(sites=[world.points[first(BOMB_SCRIPT, k)] for k in BOMB_SITES], detonator=world.points[first(BOMB_SCRIPT, BOMB_DETONATOR)][:3])
    if FLAGS_SCRIPT in scripts:
        names = [scripts[FLAGS_SCRIPT][k]["data"] for k in FLAG_SECTORS]
        m["flags"] = dict(bases=[centre(first(FLAGS_SCRIPT, k)) for k in FLAG_BASES], sectors=[[SECTORS.index(n) for n in L] for L in names])
    if ELIMINATION_SCRIPT in scripts:
        m["elimination"] = dict(trophy=centre(first(ELIMINATION_SCRIPT, TROPHY)))
    return m


def _map(world, tag):
    """zones, phases and scripts of one map. The three-zone maps bring five more zones for Occupy: 1 to 5"""
    letters = world.letters(tag)
    zones = {letter: _zone(world.volumes[uid][1]) for uid, letter in letters.items()}
    scripts = {name: inputs for t, name, inputs in world.scripts if t == tag}
    m = {"zones": dict(sorted(zones.items()))}
    if CONTROL_SCRIPT in scripts:
        found = ["".join(sorted(letters[u] for u in world.listed(scripts[CONTROL_SCRIPT], field))) for field in CONTROL_PHASES]
        return m | {"phases": found, "domination": "ACE", "occupy": "ABCDE"}
    places = [u for u in world.listed(scripts[OCCUPY_SCRIPT], OCCUPY_ZONES) if u in world.volumes]
    m["zones"] |= {str(n): _zone(world.volumes[u][1]) for n, u in enumerate(places, 1)}
    return m | {"phases": [], "domination": "ABC", "occupy": "".join(map(str, range(1, len(places) + 1)))}


def _build_world(archive, uid, sheets):
    """maps and doors of one world"""
    world = _World(archive, uid)
    by_layer = {sheets[m]["uid"]: m for m in WORLDS[uid]}
    maps = {m: {**sheets[m], "world": uid, **_map(world, sheets[m]["uid"]), **_objects(world, sheets[m]["uid"])} for m in WORLDS[uid]}
    for m, found in maps.items():  # where the best player of the match is shown at the end
        found["stages"] = sorted(world.stages[sheets[m]["uid"]])
    centres = [(z["position"], m) for m, found in maps.items() for z in found["zones"].values()]

    def owner(tag, p):
        if tag in by_layer:
            return by_layer[tag]
        distance, m = min((math.dist(centre, p), m) for centre, m in centres)
        return m if distance < FAR else None

    spawns = collections.defaultdict(list)
    for tag, sectors, position, spot in world.spawns:
        m = owner(tag, position)
        for kind, sector in sectors if m else ():
            spawns[m, kind, sector].append(spot)
    for m, found in maps.items():
        sectors = lambda kind, numbers: [spawns[m, kind, s] for s in numbers]
        if "escort" in found:
            found["escort"] |= dict(attack=sectors(ESCORT, ATTACK_SECTORS), defence=sectors(ESCORT, DEFENCE_SECTORS))
        if "tilt" in found:
            found["tilt"]["sectors"] = [L for L in sectors(TILT, range(3, 30)) if L]
        if "bomb" in found:
            found["bomb"]["starts"] = sectors(BOMB, START_SECTORS)
        if "elimination" in found:
            found["elimination"]["starts"] = sectors(ELIMINATION, START_SECTORS)
        if "flags" in found:
            mine = found["flags"].pop("sectors")
            found["flags"] |= dict(
                starts=sectors(FLAGS, START_SECTORS), returns=[sum(sectors(FLAGS, [s for s in L if s not in START_SECTORS]), []) for L in mine]
            )
        if found["phases"]:
            found["attack"] = [spawns[m, ZONE_CONTROL, s] for s in ATTACK_SECTORS]
            found["defence"] = [spawns[m, ZONE_CONTROL, s] for s in DEFENCE_SECTORS]
            found["returns"] = {}
            continue
        found["attack"], found["defence"] = ([spawns[m, DOMINATION, s]] for s in START_SECTORS)
        found["returns"] = {}
        for mode, kind in (("domination", DOMINATION), ("occupy", OCCUPY)):
            points = [p for (a, k, s), listed in spawns.items() if (a, k) == (m, kind) and s and s not in START_SECTORS for p in listed]
            found["returns"][mode] = sorted(map(list, set(map(tuple, points))))
    gates = {m: [] for m in maps}
    for barrier, p in world.barriers:
        m = min((math.dist(centre, p), m) for centre, m in centres)[1]
        points = [s for side in ("attack", "defence") for phase in maps[m][side] for s in phase]
        if not any(math.hypot(s[0] - p[0], s[2] - p[2]) < SPAWN_AREA for s in points):
            continue
        leaves = [d for d in world.doors if math.hypot(d[1][0] - p[0], d[1][2] - p[2]) < DOORWAY and abs(d[1][1] - p[1]) < 3]
        for u, q in [(barrier, p), *leaves]:
            entry = [u, *(round(v, 3) for v in q)]
            if entry not in gates[m]:
                gates[m].append(entry)
    return maps, gates


def build(archive, sheets):
    """sheets = {short name: {"uid": ...}}. Returns (maps with their zones and spawn points, doors)."""
    maps, doors = {}, {}
    for world in WORLDS:
        found, gates = _build_world(archive, world, sheets)
        maps |= found
        doors |= gates
    return maps, doors
