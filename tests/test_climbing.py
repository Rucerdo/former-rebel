"""op335 (active layer of the navigation mesh) of each map, read by the game's own code in the emulator."""

import struct

from gamefiles.emulator import Emulator
from server import modes

assert set(modes.CHUNKS) == set(modes.MAPS)
e = Emulator()
for m, v in modes.CHUNKS.items():
    r = e.parse(335, modes.op335(m))
    assert r[1:] == (True, 1, 0), (m, r)
    k, x = struct.unpack("<QH", e.read(e.read_u64(r[0] + 0x10), 10))
    assert (k, x) == (1, v), (m, k, x)
print("op335 fine on", len(modes.CHUNKS), "maps")
