"""launcher/preload: the models asked for ahead of time are files of the game, with everything the player and the bots carry, and they fit in our library."""

import os
import re

import paths
from launcher import preload
from server import attachments, bots, cosmetics, equipment, own_modes, tables, weapons

with open(os.path.join(paths.CLIENT, "local_client.cpp"), encoding="utf-8") as f:
    code = f.read()
assert int(re.search(r"MOST_MODELS = (\d+)", code)[1]) == preload.MOST
room = int(re.search(r"char names\[(\d+)\]", code)[1])

M4 = weapons.M4
skin = next(u for u, d in cosmetics.SKINS.items() if d["model"])
person = cosmetics.person(9, 1)
outfit = next(u for u, d in cosmetics.outfits_for(person).items() if d["model"] and u not in equipment.CLOTHING[9])
attachments.store(attachments.selection() | {"skins": {cosmetics.SKINS[skin]["weapon"]: skin}, "outfits": {"9/1": outfit}})
L = preload.wanted()
print(len(L), "models")
low = [x.lower() for x in L]
assert len(set(low)) == len(low) < preload.MOST and all(x.endswith(".mgraphobject") for x in low)
assert all(32 < ord(c) < 127 or c == " " for x in L for c in x)

has = lambda name: name.lower() in low
guns, parts = tables.load("weapons"), tables.load("attachments")
assert all(has(guns[u]["model"]) for u in (*own_modes.LADDER, *weapons.BOTS, M4))
assert all(has(cosmetics.OUTFITS[u]["model"]) for faction in bots.CLOTHING.values() for u in faction)
assert has(cosmetics.SKINS[skin]["model"]) and has(cosmetics.OUTFITS[outfit]["model"])
assert all(has(parts[a]["model"]) for u in weapons.BOTS for a, _ in attachments.official(u) if parts.get(a, {}).get("model"))

path = preload.write()
with open(path, "rb") as f:
    b = f.read()
assert b.decode("ascii").splitlines() == L and b.endswith(b"\n") and b"\r" not in b and len(b) < room

# when the tables are missing the game opens all the same, and does as it always did
preload.wanted = lambda: tables.load("nothing")
assert preload.write() == ""
print("models ahead of time: right")
