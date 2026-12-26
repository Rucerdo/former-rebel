"""The random map of the launcher: it stays chosen, each match draws another one of the mode, and choosing a map ends it.
And from one match to the next, without joining again: all of them come up before any comes back."""

import types

import paths
from launcher import player, session
from server import admin, modes

modes.FILE = paths.state("mode.json")
api = player.Api.__new__(player.Api)
choose, played, told = api.do_map, [], []
api.session = types.SimpleNamespace(tells_random=told.append)
for k in range(8):
    api.do_settings(dict(random_map=True))
    choose(dict(mode="escort" if k == 4 else modes.chosen()[0]))
    assert session.settings()["random_map"]
    before = modes.chosen()
    after = api.draw_map()
    assert after == modes.chosen() and after[0] == before[0] and after[1] != before[1] and modes.fits(*after)
    played.append(after[1])
assert len(set(played)) > 2
choose(dict(map="midway", mode="domination"))
assert not session.settings()["random_map"] and api.draw_map() == ("domination", "midway")
assert told[-1] is False and told[0] is True

mode, arena, L = "freeforall", "attica", []
assert admin.next_match(mode, arena) is None  # without asking for it, the same one again
admin.SURPRISES = True
for _ in range(40):
    m, after = admin.next_match(mode, arena)
    assert m == mode and after != arena and modes.fits(mode, after) and modes.same_world(after, arena)
    arena = after
    L.append(after)
near = {a for a in modes.MAPS if modes.fits(mode, a) and modes.same_world(a, arena)}
assert len(near) == 16 and set(["attica", *L[:15]]) == near and set(L[16:30]) <= near, L
admin.ROTATION[:] = [["domination", "midway"], ["domination", "zoo"]]
assert admin.next_match("domination", "midway") == ("domination", "zoo")  # that of a server goes first
print("good")
