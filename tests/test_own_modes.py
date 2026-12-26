"""server/own_modes.py without the game: Gun Game and Infected played by bots on a real map, and what each rule does, one by one."""

from server import modes, weapons
from server.match_state import ENDED, IN_GAME
from server.own_modes import CHOSEN, EMPTY, LADDER, TOUCH
from tests.bot_match import T, match, run
from tests.bot_match import valid as reads

FINISHED = 15, ENDED
bodies = lambda s: reads(s, (17, 32, 33, 34, 35, 153, 278, 285))

for name in modes.MAPS:
    assert modes.fits("gungame", name) == modes.fits("infected", name) == modes.fits("freeforall", name), name
assert len(set(LADDER)) == len(LADDER) == modes.MODES["gungame"][3] and EMPTY not in LADDER
for u in (*LADDER, EMPTY):
    assert weapons.sheet(u), u

# Gun Game: everybody carries the weapon of their level, and whoever goes through all of them wins
s, p, z, g, board = match("gungame", 3, 3)
assert len({b.team for b in g.L}) == 6
p.limit = 5
seen = set()


def carries():
    for b in g.L:
        if b.alive() and p.stage == IN_GAME:
            seen.add(b.weapon)
            assert b.weapon == z.arms(b.u), (b.title, z.level(b.u), weapons.title(b.weapon))


run(p, z, g, 600, carries)
levels = sorted((j["level"] for j in board.J.values()), reverse=True)
assert p.stage in FINISHED and levels[0] == 5 and seen == set(LADDER[:5]), (levels, len(seen))
assert p.winner() == max(board.J.values(), key=lambda j: j["level"])["team"] and p.seen() == levels[:2]
bodies(s)
print("gun game", levels)

# one by one: with the weapon before it does not count, with an ability neither, and melee takes one away
s, p, z, g, board = match("gungame", 1, 1)
run(p, z, g, 2, until=lambda: len(board.J) == 2)
a, b = (x.u for x in g.L)
z.killed(a, b, LADDER[0])
assert z.level(a) == 1 and z.arms(a) == LADDER[1]
z.killed(a, b, LADDER[0])
z.killed(a, b, None)
z.killed(a, a, LADDER[1])
assert z.level(a) == 1
z.killed(b, a, None, True)
assert (z.level(a), z.level(b)) == (0, 1)
z.killed(b, a, None, True)
assert (z.level(a), z.level(b)) == (0, 2)  # there is nothing below the first

# Infected: one is chosen, whoever falls changes sides, and it ends when nobody is left or with the time
ends = {}
for hurts in (1, 0):  # with bullets that do nothing, the infected win; if they cannot touch, the survivors
    s, p, z, g, board = match("infected", 3, 3)
    told = []
    z.signs = lambda u, what: told.append((u, what))
    z.hurts = lambda who, team, d: 1 if z.claws(who, team) else d * hurts
    assert not z.sides()[1] and p.kills is False
    p.lasts = 240 if hurts else 40
    was = set()

    def each():
        alive, infected = z.sides()
        assert was <= set(infected) or p.stage != IN_GAME  # nobody goes back
        was.update(infected if p.stage == IN_GAME else ())
        for b in g.L:
            if b.alive() and b.claws:
                assert b.weapon == EMPTY and b.team == 1
        if T[0] < p.began + CHOSEN:
            assert not infected

    run(p, z, g, 300, each)
    assert p.stage in FINISHED, p.stage
    ends[hurts] = p.winner()
    assert [w for _, w in told].count("chosen") == 1
    if hurts:
        # the one who falls last does not get to change: it is over
        assert p.points == [0, 6] and [w for _, w in told].count("infected") == 4 and "last" in [w for _, w in told], (p.points, told)
    bodies(s)
    print("infected:", "infected win" if p.winner() else "survivors win", p.points)
assert ends == {1: 1, 0: 0}

# the few stand more than the many
s, p, z, g, board = match("infected", 3, 3)
run(p, z, g, 4, until=lambda: len(board.J) == 6)
J, L = board.J, [b.u for b in g.L]
J[L[0]]["team"] = 1
assert z.hurts(L[0], 1, 40) == 20 and z.hurts(L[1], 0, 40) == 40 and z.hurts(L[0], 1, 0) == 0
for u in L[:3]:
    J[u]["team"] = 1
assert z.hurts(L[0], 1, 40) == 40 and TOUCH * 2 == 100
print("own modes fine")
