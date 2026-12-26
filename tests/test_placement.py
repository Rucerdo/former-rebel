import struct

from server.game_server import op75, op452
from server.placement import Arrival, Placement

t = [0]
c = Placement(lambda: t[0])
S = (-1431.0, 7.42, 733.6, 13, 0.5)


def en(s, *p):
    t[0] = s
    return c.look(p)


assert not en(0, *S[:3])
c.places(S)
assert not en(1.1, -1431, 7.4, 733.6) and not en(3, -1431, 7.1, 733.6)
assert en(14, -1431, 1.14, 733.6) and not en(14.1, -1431, 1.1, 733.6) and en(14.6, -1431, 1.1, 733.6)  # sunk: up, without repeating it too much
assert not en(15, -1431, 7.4, 733.6) and c.active
assert not en(17, -1428.3, 7.98, 748.7) and not c.active  # walks
assert not en(19, -1395, 7, 765) and not en(20, -1431, 0, 733.6)  # far away, or further down: never again
c.places(S)
assert not en(20.5, -1300, 9, 800) and en(21.2, -1300, 9, 800) and not en(21.3, -1431, 7.4, 733.6) and c.active  # new match: not there yet
t[0] = 90
assert not c.look((-1431, 0, 733.6)) and not c.active  # limit

# the first appearance is finished once: they load the place and then arrive, without waiting for the match to begin
t[0] = 0
a = Arrival(lambda: t[0])
assert a.turn(True, None) is None and a.turn(False, S) == a.LOADS and a.turn(False, S) is None
t[0] = 3
assert a.turn(False, S) == a.LANDS and a.turn(False, S) is None and a.turn(True, S) is None
t[0] = 30
assert a.turn(False, S) is None and a.turn(True, S) == a.LANDS and a.turn(True, S) is None  # the game has not finished it: once more with the match on
t[0] = 90
assert a.turn(True, S) is None and not a.says(1) and a.says(2) and not a.says(2) and a.turn(True, S) is None
a = Arrival(lambda: t[0])
assert a.turn(True, S) == a.LOADS and a.turn(True, S) is None  # comes in late: the place first
t[0] = 93
assert a.turn(True, S) == a.LANDS
t[0] = 120
assert a.turn(True, S) is None
assert op75(2, S, 0.5) == bytes([2, 4, 3, 0, 0, 0]) + struct.pack("<4f", *S[:3], 0.5) and op452(S) == b"\xff\xff\xff\xff\x0f" + struct.pack("<3f", *S[:3])
print("placement fine")
