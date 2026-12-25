"""What stops bullets on a map, and so what hides people: the full cubes of data/walls/MAP.npz, built by gamefiles/walls.py.
A line is looked at every half cube; the ends are not, because the one who shoots and the one who is hit can be against a wall."""

import math

import numpy as np

import paths

CUBE = 0.2  # metres
BLOCK = 8  # cubes along each side of a block
ENDS = 0.45  # metres of each end that are not looked at


class Walls:
    def __init__(self, arena):
        with np.load(paths.data("walls", arena + ".npz")) as f:
            self.low, self.across, where, bits = f["low"], f["size"].astype(np.int64), f["where"], f["bits"]
        self.block = np.zeros(int(self.across.prod()), np.int32)  # number of the block in bits; 0 is an empty one
        self.block[where] = np.arange(1, len(where) + 1)
        self.bits = np.concatenate([np.zeros((1, bits.shape[1]), np.uint8), bits])

    def full(self, points):
        """whether there is something in each of those places, (n, 3)"""
        c = np.floor((points - self.low) / CUBE).astype(np.int64)
        on_map = ((c >= 0) & (c < self.across * BLOCK)).all(1)
        c, found = c[on_map], np.zeros(len(c), np.uint8)
        b, r = c // BLOCK, c % BLOCK
        row = self.block[(b[:, 0] * self.across[1] + b[:, 1]) * self.across[2] + b[:, 2]]
        i = (r[:, 0] * BLOCK + r[:, 1]) * BLOCK + r[:, 2]
        found[on_map] = self.bits[row, i >> 3] >> (i & 7) & 1
        return found

    def hits(self, a, b):
        """axes in which a small thing that goes from a to b hits something: [] if none"""

        def blocked(to):
            k = np.linspace(0, 1, int(math.dist(a, to) / (CUBE / 2)) + 2)[1:, None]
            return self.full(np.array(a) * (1 - k) + np.array(to) * k).any()

        if self.full(np.array([a])).any() or not blocked(b):  # one that starts inside something has to be able to leave
            return []
        return [k for k in range(3) if blocked([b[j] if j == k else a[j] for j in range(3)])] or [0, 1, 2]

    def clear(self, a, b):
        """nothing between those two points"""
        d = math.dist(a, b)
        if d <= 2 * ENDS:
            return True
        k = np.linspace(ENDS / d, 1 - ENDS / d, int((d - 2 * ENDS) / (CUBE / 2)) + 2)[:, None]
        return not self.full(np.array(a) * (1 - k) + np.array(b) * k).any()


def load(arena):
    """the walls of that map, or None if they have not been built"""
    try:
        return Walls(arena)
    except (OSError, KeyError, ValueError):
        return None
