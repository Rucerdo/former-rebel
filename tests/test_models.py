"""The place of each piece of a weapon: whole negative numbers come as such (the P90 has a bullet turned -90 degrees and could not be seen),
and a model that was saved unreadable is assembled again."""

import os
import struct

import numpy as np

import paths
from gamefiles import art
from launcher import assets

decimal = lambda x: struct.unpack("<I", struct.pack("<f", x))[0]
m = art.Assembly.__new__(art.Assembly)
m.H = {}
m.N = {1: dict(type="prefab:Mesh"), 2: dict(value=(decimal(0.5), 0, 3)), 3: dict(value=(0, 0xFFFFFFA6, 0)), 4: dict(value=(1, 0xFFFFFFFF, decimal(-0.25)))}
m.E = {1: {2: (2, 1), 3: (3, 1), 4: (4, 1)}}
assert m.value(1, 2) == (0.5, 0, 3) and m.value(1, 3) == (0, -90, 0) and m.value(1, 4) == (1, -1, -0.25)
M = m.matrix(1)
assert np.isfinite(M).all() and M[3, :3].tolist() == [0.5, 0, 3]
assert np.allclose(M[1, :3], (0, -1, 0)) and np.allclose(np.abs(M[0, :3]), (0, 0, 1))

gltf = paths.state("piece.gltf")
assert assets._broken(gltf)
for text, bad in (('{"min":[NaN,0,0]}', True), ('{"min":[0.1,0,0]}', False)):
    with open(gltf, "w") as f:
        f.write(text)
    assert assets._broken(gltf) == bad
os.remove(gltf)
print("good")
