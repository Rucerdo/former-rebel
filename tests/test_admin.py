"""Running the server (server/admin.py) with two sessions and no game: key, status, notices, team change, bots, map, rotation, kick, ban and close."""

import json
import os
import socket
import tempfile
import time

os.environ.update(
    FR_RIVALS="2",
    FR_ALLIES="2",
    FR_BOTS_DELAY="0",
    FR_PREPARES="1",
    FR_MODE="domination",
    FR_MAP="midway",
    FR_RESPAWN="1",
    FR_BOT_ABILITIES="0",
    FR_RIVAL_AIM="0",
    FR_ADMIN_PORT="21030",
)
from server import room
from tests.pretend_player import R, log, put_in

from server import admin, modes

T = tempfile.mkdtemp()
admin.TOKEN = os.path.join(T, "secret")
admin.BANNED = os.path.join(T, "banned.json")
saved = modes.store
modes.store = lambda *a: None
admin.open_it(log)
c = socket.create_connection(("127.0.0.1", 21030))
c.sendall(b'{"secret": "wrong"}\n')
assert c.recv(99) == b""  # no answer without the key
c = socket.create_connection(("127.0.0.1", 21030))
c.sendall(b'POST / HTTP/1.1\r\n\r\n{"make":"close"}\n')
c.settimeout(3)
try:
    assert c.recv(99) == b""  # nor to a web page
except ConnectionResetError:
    pass
C = admin.Client()
e = C("status")
assert (
    e["ok"]
    and e["players"] == []
    and e["mode"] == "domination"
    and "error" in C("expel", u="x")
    and "error" in C("nothing")
    and "error" in C("adjust", rivals=99, allies=0, level=1)
)
a, pa, ta = put_in("Ann", "1.1.1.1", dict(faction=2, loadout=0))
b, pb, tb = put_in("Bert", "2.2.2.2", dict(faction=8, loadout=3))
S = room._S
A, B = S.H
time.sleep(1)
told = []
pa.send_to = lambda **d: told.append(("a", d))
pb.send_to = lambda **d: told.append(("b", d))
e = C("status")
print(json.dumps(e, ensure_ascii=False)[:400])
assert [(j["title"], j["team"], j["ip"], j["inside"]) for j in e["players"]] == [("Ann", 0, "1.1.1.1", True), ("Bert", 1, "2.2.2.2", True)] and len(
    e["bots"]
) == 3
assert (
    C("warn", text=" hello\n everyone ")["a"] == 2
    and C("warn", text="just you", u=B.u)["a"] == 1
    and "error" in C("warn", text=" ")
    and [(q, d["notice"]) for q, d in told if "notice" in d] == [("a", "hello everyone"), ("b", "hello everyone"), ("b", "just you")]
)


def bots():
    return [sum(x.team == e for x in S.rv.L) for e in (0, 1)]


def until(what, lasts=5):
    """waits for it: with the computer busy, loading a map takes longer"""
    end = time.time() + lasts
    while not what() and time.time() < end:
        time.sleep(0.05)
    return what()


def walks(*L):
    for _ in range(50):
        [q.order() for q in L]
        time.sleep(0.01)


x = len(a.M)
assert bots() == [2, 1] and C("team", u=B.u, team=0)["ok"]
walks(a, b)
time.sleep(0.3)
assert B.team == 0 and B.lives() and bots() == [1, 2] and S.scoreboard.J[B.u]["team"] == 0 and any(o == 32 and b"Bert" in m for o, m in a.M[x:])
print("team change fine", bots())
assert C("adjust", rivals=4, allies=1, level=3)["ok"] and bots() == [0, 4] and __import__("server.bots").bots.LEVEL == 3
x = len(b.M)
assert (
    C("mode", mode="occupy", arena="zoo")["ok"]
    and S.arena == "zoo"
    and any(o == 267 for o, _ in S and b.M[x:] or [(267, 0)])
    and "error" in C("mode", mode="x", arena="zoo")
)
assert until(lambda: any(o == 267 for o, _ in b.M[x:]))
print("map change fine")
assert C("rotate", rows=[["occupy", "zoo"], ["domination", "foundry"], ["odd", "zoo"], 5])["rotation"] == [["occupy", "zoo"], ["domination", "foundry"]]
with S.k:
    S.pvp.stage = S.phase = 17
    S.pvp.until = 0
assert until(lambda: (S.mode, S.arena) == ("domination", "foundry") and S.pvp.stage == 10)
print("rotation fine")
time.sleep(1.2)
q = C("status")["remains"]
assert C("extend", minutes=5)["ok"] and 290 < C("status")["remains"] - q <= 300 and C("match_state")["ok"] and S.pvp.stage == 10
assert C("expel", u=B.u, text="annoying")["ok"]
tb.join(3)
assert not tb.is_alive() and ("b", dict(refused="expelled", text="annoying")) in told and [j["title"] for j in C("status")["players"]] == ["Ann"]
assert C("ban", u=A.u)["ok"]
ta.join(3)
assert (
    not ta.is_alive()
    and admin.bans() == {"1.1.1.1": "Ann"}
    and C("status")["players"] == []
    and C("pardon", ip="1.1.1.1")["ok"]
    and admin.bans() == {}
    and "error" in C("pardon", ip="1.1.1.1")
)
F = [r for r in R if "FAILURE" in r]
assert not F, F[:2]
print("admin fine", flush=True)
os._exit(0)
