"""The shots of the player: one bullet counts once however many times the game repeats it, and every pellet of a shotgun counts."""

import math

from server import game_server as G
from server import shots, weapons
from tests.pretend_player import HEAD, fires

AA12, SPAS = "6ACD23B05EDFE6F40003319DA6FC7575", "69456636644C4637000FCDFED5554D86"
# a real shot of the AA-12: twelve pellets, some to the body of a bot and the others past it, to the walls
REAL = bytes.fromhex(
    "0c4001d49c85cae4a891a2589280aca889ff0bd49c85cae4a891a258f5eaf1b7dab3cc01f4cdfff685f6c8e66a00010a050810c33622aec2c42cfa3443bcd0bec488bb0d2aeac2c4a6b634"
    "438dc8bec403fce9f4bcffc519d49c85cae4a891a258d4f39eb823ac9bfaffc4eebbdc840196f9c4ad50ab99bd82c5eebbdc8401c98671cabe02d2b101ce1600bce2029b1f020400820101"
    "00e40ac33ef9e9c2c457ae3443ecc7bec400ca8671bcb90284b001921600bce2029b1f02040182010100ea0ac33e8efbc2c4628e34435fc6bec401eefea4dffda6c201ee98f5f2f5adbe89"
    "4fcb8671b8c803aee401e41100d0b202c56a02060282010100f00ac33e82fbc2c494933443dbc7bec400cc8671acd203c8de019e1200d0b202c56a02060382010100f60ac33e04fec2c46b"
    "9d344372c7bec401aeeeeec5eca6c201ee98f5f2f5adbe894fcd867183f503c6e201e412009a8602f21102080482010100fc0a823827afc2c4ecf83443a9d0bec400ce00000100800b893a"
    "13f3c3c4526d3343ccb8bec402d3d3b6e09bdc8d02defee48fa6e4d0fade01f0f5fff6c2379edab583d5b683c36fcec5060088f1010afec403feff010c058201820b823826afc2c446f934"
    "43a3d0bec400cf00000100860b893acf0ec4c479c2334373aebec402bae2e3cafcf18c028ca4ea8fc6dce697bc01d4fae79148ac9bfaffc4eebbdc8401cfeb95034bd4c4010e8080020010"
    "068201880bc33e37f3c2c44fc13443b6c6bec400d08671d0d5029ad201c815008ab902e00b020407820101008e0bc33ed1e8c2c466ba34430ec6bec400d186718aa902eab001f81600de71"
    "a04902040882010100940bc33e94fdc2c45a84344375c2bec401d59eecf4c0a6c201ee98f5f2f5adbe894fd28671c3fe03ccf701f61000da8503c334021209820101009c0b823824afc2c4"
    "72f8344398d0bec400d300000100a00b893a1792c3c40c753343f7b0bec401f99eefc5ddc203bfebb183d5b683c36fd3d01928ecf7010a93f002feff01140a8201a20b823827afc2c48ef8"
    "3443a4d0bec400d400000100a60b893a7195c3c4e18a33436ebbbec400d48819a001b6f2010a0000100b8201"
)
BOT = "5844454649414E540000662FF79D34FC"
A, B, DEVICE = ("5844454649414E54%016X" % (0x500000000 + n) for n in range(3))

(s,) = shots.read(b"\2" + bytes(9) + REAL)
L = s.bullets()
hits = [any(t.hit == BOT for t in x) for x in L]
print("pellets", len(L), "in the bot", sum(hits))
assert s.weapon == AA12 and len(L) == 12 and sum(hits) == 8 and all(1 < math.dist(s.origin, t.end) < 40 for t in s.traces[:1])
assert [(u, body + head) for u, _, body, head in G.impacts(REAL, set(), {BOT})] == [(BOT, 8)]
assert not G.impacts(REAL, set(), {A})

# the game repeats the shot until the acknowledgement, with more and more behind it
counted = set()
for w in (AA12, SPAS, weapons.M4):
    for k in range(3):
        m = b"\2" + bytes(9) + fires(w, k, [((4, 5, 6), A, False)])
        r = [G.impacts(m + more, counted, {A}) for more in (b"", b"\x46\x8d\x11\1", b"\x46\x8d\x11\1" + bytes(20))]
        assert [[(u, body, head) for u, _, body, head in x] for x in r] == [[(A, 1, 0)], [], []], r

# one shot to two people, with a pellet in a head and another in the wall
m = fires(SPAS, 7, [((4, 5, 6), A, False), ((4, 5, 7), None, False), ((4, 6, 6), B, True), ((4, 5, 6), A, True), ((4, 5, 6), A, False)])
assert sorted((u, body, head) for u, _, body, head in G.impacts(m, set(), {A, B})) == [(A, 2, 1), (B, 0, 1)]
assert shots.read(m)[0].traces[2].area == HEAD or shots.read(m)[0].traces[2].material == HEAD

# two shots in the same message, and one cut short
m = fires(weapons.M4, 1, [((4, 5, 6), A, False)]) + fires(weapons.M4, 2, [((4, 5, 6), B, False)])
assert [u for u, *_ in G.impacts(m, set(), {A, B})] == [A, B]
for n in range(len(REAL)):
    assert not shots.read(REAL[:n]), n

# close to a device the game only says that the bullet goes through its volume: the server works out whether it touches it
s = shots.Shot(weapons.M4, (0, 0, 0), [shots.Trace((1, 0, 0), 0, None, None, None, DEVICE), shots.Trace((9, 0, 0), 0, A, None, None, None)], b"x")
reading, shots.read = shots.read, lambda m: [s]
seen = []
assert [u for u, *_ in G.impacts(b"", set(), {A, DEVICE}, lambda *a: seen.append(a) or True)] == [A, DEVICE] and seen == [(DEVICE, (0, 0, 0), (9, 0, 0))]
assert [u for u, *_ in G.impacts(b"", set(), {A, DEVICE}, lambda *a: False)] == [A]
shots.read = reading
print("good")
