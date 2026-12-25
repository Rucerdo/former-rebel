"""The random map of the launcher: it stays chosen, each match draws another one of the mode, and choosing a map ends it."""

import paths
from launcher import player, session
from server import modes

modes.FILE = paths.state("mode.json")
api = player.Api.__new__(player.Api)
choose, played = api.do_map, []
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
print("good")
