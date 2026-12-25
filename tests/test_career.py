"""The level and the statistics: what the server says when a match ends (server/career.py) and how the computer of the player adds it up (companion/career.py)."""

import json
import os

import paths

os.environ.update(FR_RIVALS="0", FR_ALLIES="0", FR_PREPARES="1", FR_MODE="deathmatch", FR_MAP="midway")
from companion import career
from server.career import Careers
from server.match_state import ENDED, IN_GAME

# --- on the computer of the player
career.FILE = paths.state("career_test.json")
if os.path.exists(career.FILE):
    os.remove(career.FILE)
assert career.level(0) == (1, 0, 1000) and career.level(999)[0] == 1 and career.level(1000) == (2, 0, 1250) and career.level(2300) == (3, 50, 1500)
assert career.level(10**7)[2] == career.LAST
assert career.summary()["level"] == 1 and career.add(dict(finished=False, kills=0)) is None and not os.path.exists(career.FILE)
RIFLE = "F34855CA591AED8000012FFFE0DAEE06"
match = dict(points=900, kills=8, deaths=4, assists=2, zones=0, heads=3, blows=1, abilities=1, streak=4, weapons={RIFLE: 6}, seconds=480)
assert career.add(match | dict(mode="tilt", map="midway", finished=True, won=True)) == (1650, 2, True)
assert career.add(match | dict(mode="tilt", map="midway", finished=True, won=False, streak=2)) == (1150, 3, True)
assert career.add(match | dict(mode="bomb", map="zoo", finished=False, won=True)) == (900, 3, False)
c = career.summary()
assert (c["matches"], c["finished"], c["won"], c["lost"], c["xp"]) == (3, 2, 1, 1, 3700) and c["weapons"] == [(RIFLE, 18)]
assert c["total"]["kills"] == 24 and c["total"]["streak"] == 4 and c["latest"][0]["mode"] == "bomb" and c["latest"][0]["won"] is None
json.dumps(c)

# somebody else's server may say anything
odd = dict(
    points=10**12,
    kills=-5,
    deaths="7",
    heads=True,
    weapons={"../x": 3, RIFLE: 10**9, "A" * 99: 1, 5: 5},
    seconds=1e9,
    mode=["a"],
    map="<b>",
    finished=1,
    won="yes",
)
d = career.clean(odd)
assert d["points"] == career.MOST["points"] and d["kills"] == d["deaths"] == d["heads"] == d["seconds"] == 0 and d["weapons"] == {RIFLE: career.MOST["kills"]}
assert d["mode"] == d["map"] == "" and d["finished"] is False and d["won"] is None and career.clean(dict(weapons=7))["weapons"] == {}
for k in range(40):
    career.add(match | dict(finished=True, won=None, mode="tilt", map="zoo"))
assert len(career.read()["latest"]) == career.LATEST
os.remove(career.FILE)

# --- in the server: kill by kill
now = [100]
x = Careers(lambda: now[0])
for u in "ab":
    x.begins(u)
for k in range(3):
    x.kill("a", "b", RIFLE, head=k == 0)
x.kill("b", "a", RIFLE)
x.kill("a", "b", RIFLE, ability=True)
x.kill("a", "b", RIFLE, melee=True)
x.kill("a", "a", RIFLE)
x.kill("nobody", "a", RIFLE)
now[0] = 160
sheet = dict(points=500, kills=5, deaths=2, assists=0, zones=1, team=0)
r = x.of_match("a", sheet, "tilt", "zoo", True, True)
assert (r["heads"], r["blows"], r["abilities"], r["streak"], r["weapons"], r["seconds"], r["kills"], r["won"]) == (1, 1, 1, 3, {RIFLE: 3}, 60, 5, True), r
assert x.of_match("a", sheet, "tilt", "zoo", True) is None  # it is said once

# --- in a real session: at the end, each one is told theirs; whoever leaves before the end, too
import time

from server import room
from tests.pretend_player import put_in


def until(f):
    t = time.time()
    while not f():
        assert time.time() - t < 12, "it does not happen"
        time.sleep(0.03)


a, pa, ta = put_in("Ann", "1.1.1.1", dict(faction=2, loadout=0))
b, pb, tb = put_in("Bert", "2.2.2.2", dict(faction=8, loadout=0))
S = room._S
A, B = S.H
told = {"Ann": [], "Bert": []}
for h in (A, B):
    h.pu.send_to = lambda n=h.title, **k: "career" in k and told[n].append(k["career"])
until(lambda: S.pvp.stage == IN_GAME)
with S.k:
    S.scoreboard.kill(A.u, B.u, RIFLE, True)
    S.scoreboard.add_up(A.u, kills=1, points=100)
    S.scoreboard.add_up(B.u, deaths=1)
    S.pvp.points = [1, 0]
    S.pvp.ends()
until(lambda: told["Bert"])
(x,), (y,) = told["Ann"], told["Bert"]
assert S.phase == ENDED and x["finished"] and x["won"] is True and x["kills"] == x["heads"] == 1 and x["weapons"] == {RIFLE: 1} and x["map"] == S.arena, x
assert y["won"] is False and y["deaths"] == 1 and y["kills"] == 0
with S.k:
    S.leaves(A)  # it had already been told
    assert len(told["Ann"]) == 1
    S.pvp.begins()
until(lambda: S.pvp.stage == IN_GAME)
with S.k:
    S.scoreboard.add_up(B.u, deaths=1)
    S.leaves(B)
assert told["Bert"][1]["finished"] is False and told["Bert"][1]["won"] is None and told["Bert"][1]["deaths"] == 1, told["Bert"]
print("good")
