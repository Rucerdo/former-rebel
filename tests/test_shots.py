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
# the M249, with more than 127 bullets left; and the SPAS-12, with pellets that go through the volumes of two at a time
LIGHT = bytes.fromhex(
    "0c4001d49c85cae4a891a2589380acefc2810cd49c85cae4a891a258c2d199aea9c3ee018ff2fefa85f6c8e66a00010a03c40101c3366a9ac3c43ffb344357bac1c49abe102ac1c4c4b15e"
    "34432ea3c1c403f180cecacfaf03d49c85cae4a891a258d4f39eb823ac9bfaffc4eebbdc8401d59eecf4c0a6c201ee98f5f2f5adbe894f6ba28f01f314a6d4018c0f008e7fd10602040002"
    "0100"
)
SHOTGUN = bytes.fromhex(
    "0c4001d49c85cae4a891a25890808caaba810cd49c85cae4a891a258869bd5aaedbff307b78cb1a2e6c6d9a26900010a060412c336583abac492f9354391fdbcc498ff0b16e2b9c4df3a35"
    "43359dbfc403e2cab2c9a2d93ed49c85cae4a891a258d4f39eb823ac9bfaffc4eebbdc8401e1c5f9ee80a7c201ee98f5f2f5adbe894f17ac5f8e56d4c701a00d00969b0191250204006401"
    "00e60d823801e6b9c478513543c942bfc4001800000100ea0d893a91b3b9c4eaec34436c9ec0c402e1c9bb89c7d1cc05e595c693b682819509d4fae79148ac9bfaffc4eebbdc840118938d"
    "018c348c1a060000080164ec0d82385ce9b9c43b8935432445bfc4001900000100f20d893822b9b9c453463543a8a0c0c402e7a19dfbeca2b004a296e1a1d6e3e3907a8891aecab8c203bf"
    "ebb183d5b683c36f19f567c832ae090a05ca540c0264f40d893a6a7cb9c419f234433756c2c401f9e3a9c9e588f30295eda693b68281950919c69501fa129c480e872209080264f60d8238"
    "e6d7b9c4e1093543e138bfc4001a00000100fa0d8a3828c4b9c4d0d9344371abbfc401a4e096a6ca920ed49c85cae4a891a2581a0000021000fc0d893af099b9c4fe72344380a0c0c4019b"
    "808297bbc103bfebb183d5b683c36f1ac93ef0059a10060000120364fe0d823879d7b9c463bd35439438bfc4001b00000100800e8a389fc3b9c44eb1354337abbfc4001b0000021000820e"
    "883a6529b9c46c533543fa25c3c4001b0000840e823815e9b9c4dd1a3643f244bfc4001c00000100860e883a9e5db9c4015436433a2ec3c4001c0000880ec33e38f3b9c4caba3543aca3bf"
    "c40196f9c4ad50ab99bd82c5eebbdc84011dac5fa3ef018ccf01b61500a53faf570214066401008c0e813af5ffb9c4d8163543132fbfc401da99da9a80a2d903a5fabf93b6828195091ee8"
    "f001985ddc131600ed010807648e0e823802eab9c4bfad34439845bfc4001f00000100920e893ab2dbb9c49f723443a7adbfc401d1e1a3d3bddd8d02fffee48fa6e4d0fade011f84b2011a"
    "9ad00218a78702feff01080864"
)
BOT = "5844454649414E540000662FF79D34FC"
A, B, DEVICE = ("5844454649414E54%016X" % (0x500000000 + n) for n in range(3))

(s,) = shots.read(b"\2" + bytes(9) + REAL)
opens = {t.spread for t in s.traces if t.hit}
assert opens == {65} and not s.aimed()  # from the hip
assert shots.Shot(AA12, None, [t._replace(spread=t.spread * 49 // 65) for t in s.traces], b"", 0).aimed()  # what it opens down the sights
L = s.bullets()
hits = [any(t.hit == BOT for t in x) for x in L]
print("pellets", len(L), "in the bot", sum(hits))
assert s.weapon == AA12 and len(L) == 12 and sum(hits) == 8 and all(1 < math.dist(s.origin, t.end) < 40 for t in s.traces[:1])
assert [(u, body + head) for u, _, body, head in G.impacts(REAL, set(), {BOT})] == [(BOT, 8)]
assert not G.impacts(REAL, set(), {A})

for m, r in ((LIGHT, [("5844454649414E5400000D7CF9538071", 1)]), (SHOTGUN, [("5844454649414E540000FACA292CA562", 2)])):
    (s,) = shots.read(m)
    bots = {u for t in s.traces for u in t.volumes}
    assert sorted((u, body + head) for u, _, body, head in G.impacts(m, set(), bots)) == r and len(s.key) == len(m) - 2
    for n in range(len(m)):
        assert not shots.read(m[:n]), n
assert max(len(t.volumes) for t in shots.read(SHOTGUN)[0].traces) > 1
shots.UNREAD.clear()

assert [shots.read(m)[0].left for m in (REAL, LIGHT, SHOTGUN)] == [4, 98, 2]  # of 8, 100 and 7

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
s = shots.Shot(weapons.M4, (0, 0, 0), [shots.Trace((1, 0, 0), 0, None, None, None, [B, DEVICE]), shots.Trace((9, 0, 0), 0, A, None, None, [])], b"x", 9)
reading, shots.read = shots.read, lambda m: [s]
seen = []
assert [u for u, *_ in G.impacts(b"", set(), {A, DEVICE}, lambda *a: seen.append(a) or True)] == [A, DEVICE] and seen == [(DEVICE, (0, 0, 0), (9, 0, 0))]
assert [u for u, *_ in G.impacts(b"", set(), {A, DEVICE}, lambda *a: False)] == [A]
shots.read = reading
print("good")
