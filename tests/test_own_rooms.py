"""Gun Game and Infected in a room with two players, without the game: what each one's game is told of weapons and sides."""

import os
import time

os.environ.update(
    FR_RIVALS="2",
    FR_ALLIES="2",
    FR_BOTS_DELAY="0",
    FR_PREPARES="1",
    FR_RESPAWN="1",
    FR_BOT_ABILITIES="0",
    FR_RIVAL_AIM="0",
    FR_MODE="gungame",
    FR_MAP="attica",
)
from companion.helper import OWN_MODES
from server import weapons, equipment
from server import game_server as G
from server import modes, own_modes, room, tables
from server.match_state import ENDED, IN_GAME
from server.own_modes import EMPTY, LADDER
from server.proxy import rd_varint
from server.scoreboard import uid_bytes
from tests.pretend_player import fires, misread, put_in, sides, wait

assert set(OWN_MODES) == {k for k, m in modes.MODES.items() if m[2].RULES}
own_modes.CHOSEN = 1e9  # here the test chooses who is infected


def enters():
    a, b = (put_in(name, ip, dict(faction=f, loadout=0)) for name, ip, f in (("Ann", "1.1.1.1", 2), ("Bert", "2.2.2.2", 8)))
    S = room._S
    wait(lambda: len(S.H) == 2 and S.pvp.stage == IN_GAME and all(x.u for x in S.rv.L))
    for _, p, _ in (a, b):
        p.orders.append("equip")  # what their launcher asks for on entering
    return S, a, b, *S.H


def given(c, u, since=0, kept=False):
    """whether that game has been told that its own player has that weapon in the hand, or kept for later. Its number, or None"""
    table = []
    for n, (o, m) in enumerate(list(c.M)):
        if o == 26:
            table += equipment.uid_table(m)
        elif o == 153:
            x, p = [], 0
            for _ in range(4):
                v, p = rd_varint(m, p)
                x.append(v)
            # operation, who, number, model; then eleven bytes, the category, a zero and the place
            apart = x[0] >> 1 == 8 and m[p + 13] >> 1 == equipment.SPARE
            if n >= since and x[1] == G.AGENT and not m[p + 11] and apart == kept and table[x[3]] == u:
                return x[2]


def back(c, h):
    """they press the key until they respawn, and walk"""

    def tries():
        c.send_to(b"\x9b\1")
        for _ in range(8):
            c.order()
            time.sleep(0.01)
        return h.lives()

    wait(tries)


# Gun Game: they enter with the first one, and a kill brings the next
S, (a, pa, _), (b, pb, _), A, B = enters()
assert S.zones.RULES == "gungame" and len({A.team, B.team, *(x.team for x in S.rv.L)}) == 5
wait(lambda: given(a, LADDER[0]) and given(b, LADDER[0]))
heard = {"Ann": [], "Bert": []}
A.voice.say, B.voice.say = heard["Ann"].append, heard["Bert"].append
assert not given(a, LADDER[1]) and given(a, LADDER[0]) and not given(a, LADDER[0], kept=True)
wait(lambda: given(a, LADDER[1], kept=True))  # the next one goes ahead, so that it is there at once
n = len(a.M)
with S.k:
    S.rv.yours(S.rv.L[0].u, 500, LADDER[0], who=A)
wait(lambda: given(a, LADDER[1]))
assert given(a, LADDER[1]) == given(a, LADDER[1], kept=True), "it is the one that was already there"
wait(lambda: given(a, LADDER[2], n, True))
assert S.zones.level(A.u) == 1 and not given(b, LADDER[1])
n = len(b.M)
with S.k:
    S.rv.yours(B.u, 500, LADDER[1], who=A)
back(b, B)
wait(lambda: given(b, LADDER[0], n))  # whoever falls comes back with theirs
assert heard["Ann"][:2] == ["first_blood", "double_kill"] and not heard["Bert"], heard
assert S.zones.level(A.u) == 2 and S.pvp.seen(A)[0] == 2 and S.pvp.seen(B) == [0, 2]
# the pistols do not go ahead: the game would put them away again in the hand, and without bullets
pistol = next(i for i, u in enumerate(LADDER) if weapons.sheet(u)["group"] == "Pistol")
with S.k:
    S.pvp.board.add_up(A.u, level=pistol - 1 - 2)
    A.rearms()
wait(lambda: given(a, LADDER[pistol - 1]))
time.sleep(2.5)
assert not given(a, LADDER[pistol], kept=True)
# down the sights, the new weapon is out of sight while it finds its place
script = uid_bytes(tables.load("scripts")[G.HIDES])
hides = lambda: [n for n, (o, m) in enumerate(list(a.M)) if o == 26 and script in m]
G.AIMING = 60  # however slow this computer is
assert not hides()
prey = next(x for x in S.rv.L if x.team != A.team)
wait(prey.alive)
a.send_to(b"\2" + bytes(9) + fires(LADDER[pistol - 1], 1, [(prey.pos, prey.u, False)], opens=1))
wait(lambda: prey.health < 100)
with S.k:
    S.rv.yours(prey.u, 500, LADDER[pistol - 1], who=A)
wait(lambda: given(a, LADDER[pistol]))
wait(lambda: len(hides()) == 1 and any(o == 37 for o, _ in a.M[hides()[0] :]))
for c in (a, b):
    bad, n, _ = misread(c)
    assert not bad and n > 30, bad[:4]
told = []
pa.send_to = pb.send_to = lambda **d: "refused" in d and told.append(d["refused"])
with S.k:
    S.change("infected", "attica")
wait(lambda: not S.living and len(told) == 2)
assert told == ["world"] * 2 and not S.failures, S.failures
print("gun game fine")

# Infected: all of them on one side, until somebody changes
S, (a, pa, _), (b, pb, _), A, B = enters()
signs = []
pa.send_to = lambda **d: "sign" in d and signs.append(("Ann", d["sign"]))
pb.send_to = lambda **d: "sign" in d and signs.append(("Bert", d["sign"]))
assert S.zones.RULES == "infected" and {A.team, B.team, *(x.team for x in S.rv.L)} == {0}
assert all(t == 0 for c in (a, b) for t in sides(c).values()), sides(a)
pb.pos = (-1490.0, 2.0, -460.0)  # out of reach of each other
n = len(b.M)
with S.k:
    S.zones.converts(B.u, 1, True)
wait(lambda: given(b, EMPTY, n))
time.sleep(0.3)
La, Lb = sides(a), sides(b)
assert La[G.AGENT] == 0 and La[B.i] == 1 and all(La[x.i] == 0 for x in S.rv.L), La
assert Lb[G.AGENT] == 0 and Lb[A.i] == 1 and all(Lb[x.i] == 1 for x in S.rv.L), Lb  # for their own game they never change
assert any(o == 79 for o, m in b.M[n:]) and any(o == 32 and A.title.encode() in m for o, m in b.M[n:])  # and they see the others as rivals
back(a, A)
back(b, B)
assert B.u in S.rv.targets(A.team) and A.u in S.rv.targets(B.team)

# their bullets do nothing, their touch and their hands do; and whoever falls joins them
health = A.health
with S.k:
    S.rv.yours(A.u, 40, EMPTY, who=B)
    assert A.health == health
    S.zones.strikes(B.u, A.u, own_modes.TOUCH)
    assert A.health == health - own_modes.TOUCH
n = len(a.M)
with S.k:
    S.rv.yours(A.u, 100, EMPTY, who=B, melee=True)
assert not A.lives()
back(a, A)
wait(lambda: A.team == 1 and given(a, EMPTY, n))
time.sleep(0.3)
La, Lb = sides(a), sides(b)
assert La[G.AGENT] == 0 and La[B.i] == 0 and all(La[x.i] == 1 for x in S.rv.L), La
assert Lb[A.i] == 0, Lb
assert ("Ann", "infected") in signs, signs

# nobody left: the infected win, which for both of them is their own team
with S.k:
    for x in S.rv.L:
        S.zones.converts(x.u, 1)
wait(lambda: S.pvp.stage == ENDED)
time.sleep(0.2)
for c in (a, b):
    assert [m for o, m in c.M if o == 278][-1][:2] == b"\1" + G.zz(0)
    bad, n, _ = misread(c)
    assert not bad and n > 30, bad[:4]
assert not S.failures, S.failures
print("infected fine")
