"""The level and the statistics of the player. They are only kept here, in state/career.json: the server says what each one did in a match (server/career.py)
and forgets it. They open nothing, because everything is open from the start."""

import time

import paths

FILE = paths.state("career.json")
MOST = dict(
    kills=500, deaths=500, assists=500, zones=300, points=50000, heads=500, blows=500, abilities=500, streak=500
)  # more than that in a match is a mistake
LONGEST = 2 * 3600
FINISHED, WON = 250, 500  # experience besides the points of the match
FIRST, STEP, LAST = 1000, 250, 10000  # what the first level takes, how much more each one, and up to where
LATEST = 20


def _whole(v, most):
    return min(max(v, 0), most) if isinstance(v, int) and not isinstance(v, bool) else 0


def _word(v):
    return v if isinstance(v, str) and len(v) <= 40 and v.isalnum() else ""


def clean(r):
    """what a server says of a match: it may be somebody else's, so only what makes sense gets through"""
    d = {k: _whole(r.get(k), most) for k, most in MOST.items()}
    d["seconds"] = _whole(r.get("seconds"), LONGEST)
    d["finished"] = r.get("finished") is True
    d["won"] = r["won"] if d["finished"] and isinstance(r.get("won"), bool) else None
    d["mode"], d["map"] = _word(r.get("mode")), _word(r.get("map"))
    guns = r.get("weapons") if isinstance(r.get("weapons"), dict) else {}
    d["weapons"] = {_word(u): _whole(n, MOST["kills"]) for u, n in list(guns.items())[:60] if _word(u) and _whole(n, 1)}
    return d


def experience(d):
    return d["points"] + FINISHED * d["finished"] + WON * (d["won"] is True)


def level(xp):
    """(level, what there is of it, what it takes)"""
    n, takes = 1, FIRST
    while xp >= takes and n < 10000:
        xp -= takes
        n += 1
        takes = min(takes + STEP, LAST)
    return n, xp, takes


def read():
    d = paths.load_json(FILE, {})
    return (
        d
        if isinstance(d, dict) and isinstance(d.get("total"), dict)
        else dict(xp=0, matches=0, finished=0, won=0, lost=0, total={}, weapons={}, modes={}, latest=[])
    )


def add(r):
    """keeps that match. -> (experience of it, level, whether it is a new one), or None if nothing was done in it"""
    d = clean(r)
    if not (d["finished"] or d["points"] or d["kills"] or d["deaths"]):
        return None
    c, more = read(), experience(d)
    before = level(c["xp"])[0]
    c["xp"] += more
    c["matches"] += 1
    c["finished"] += d["finished"]
    c["won"] += d["won"] is True
    c["lost"] += d["won"] is False
    total = c["total"]
    for k in (*MOST, "seconds"):
        total[k] = max(total.get(k, 0), d[k]) if k == "streak" else total.get(k, 0) + d[k]
    c["best_kills"], c["best_points"] = max(c.get("best_kills", 0), d["kills"]), max(c.get("best_points", 0), d["points"])
    for u, n in d["weapons"].items():
        c["weapons"][u] = c["weapons"].get(u, 0) + n
    m = c["modes"].setdefault(d["mode"], dict(matches=0, won=0))
    m["matches"] += 1
    m["won"] += d["won"] is True
    row = {k: d[k] for k in ("mode", "map", "finished", "won", "kills", "deaths", "assists", "points")}
    c["latest"] = [row | dict(xp=more, at=round(time.time())), *c["latest"]][:LATEST]
    paths.save_json(FILE, c)
    after = level(c["xp"])[0]
    return more, after, after > before


def summary():
    """what the launcher shows"""
    c = read()
    n, done, takes = level(c["xp"])
    favourites = sorted(c["weapons"].items(), key=lambda x: -x[1])[:5]
    return dict(level=n, done=done, takes=takes, **{k: c[k] for k in ("xp", "matches", "finished", "won", "lost", "total", "latest")}, weapons=favourites)
