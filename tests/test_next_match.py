"""When a match ends and the next one begins, each bot comes out once, a moment after its body of before has gone. An argument: only that mode."""

import sys

from server.match_state import IN_GAME
from server.proxy import rd_varint
from tests.bot_match import T, match, run, step

for mode, arena in (("domination", "midway"), ("freeforall", "attica"), ("gungame", "attica"), ("infected", "attica"), ("elimination", "attica")):
    if sys.argv[1:] and mode not in sys.argv[1:]:
        continue
    s, p, z, g, board = match(mode, 3, 2, arena)
    run(p, z, g, 4)
    assert all(b.placed for b in g.L) and p.stage == IN_GAME, mode
    comes, gone = {b.i: [] for b in g.L}, {}
    for b in g.L:
        b.create = lambda *a, b=b, f=b.create: (comes[b.i].append(T[0]), f(*a))
    p.warmup = 3
    p.ends()
    end = T[0] + 60
    while p.stage != 10 and T[0] < end:
        step(p, z, g, 0.1)
    begins = T[0]
    for b in g.L:
        comes[b.i] = [t for t in comes[b.i] if t >= begins]
    x = len(s.L)
    while T[0] < begins + 4:
        step(p, z, g)
        for op, m, _ in s.L[x:]:
            if op == 79:
                gone[rd_varint(m, 1)[0]] = T[0]
        x = len(s.L)
    print(mode, [[round(t - begins, 2) for t in L] for L in comes.values()])
    assert all(len(L) == 1 and L[0] >= begins + 0.5 for L in comes.values()) and all(b.placed for b in g.L), mode
    assert all(comes[i][0] - t >= 0.4 for i, t in gone.items()), (mode, gone)
print("good")
