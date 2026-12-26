"""Walls: a room made here is turned into cubes and stops sight, shots, blasts and what is thrown; and on the real maps it fits with where one walks."""

import math
import os
import random
import sys
import tempfile
import types

import numpy as np

import paths
from gamefiles import walls
from server import effects, sight, tables
from server.navigation import NavMesh, solid

random.seed(2)

# --- a wall 2 m high and 6 m wide at x = 5, over a floor
low, size = np.array([-0.05, -1.05, -0.05]), np.array([80, 40, 80])
rectangle = lambda a, b, c, d: [(a, b, c), (a, c, d)]
floor = rectangle((0, 0, 0), (12, 0, 0), (12, 0, 12), (0, 0, 12))
wall = rectangle((5, 0, 3), (5, 2, 3), (5, 2, 9), (5, 0, 9))
dots = walls.cover(np.array(floor + wall, float) - low, walls.GAP)
c = np.floor(dots / walls.CUBE).astype(np.int64)
full = np.unique((c[:, 0] * size[1] + c[:, 1]) * size[2] + c[:, 2])
where, bits = walls.blocks(full, size)
assert np.unpackbits(bits).sum() == len(full)
for t in floor, wall:  # no holes: every place of the surface is in a full cube
    t = np.array(t, float)
    w = np.random.default_rng(1).dirichlet((1, 1, 1), 4000)
    p = np.floor((np.einsum("wc,tcx->twx", w, t).reshape(-1, 3) - low) / walls.CUBE).astype(np.int64)
    assert np.isin((p[:, 0] * size[1] + p[:, 1]) * size[2] + p[:, 2], full).mean() > 0.999, "holes"

data = paths.data
with tempfile.TemporaryDirectory() as folder:
    paths.data = lambda *parts: os.path.join(folder, parts[-1])
    np.savez_compressed(paths.data("walls", "room.npz"), low=low, size=size // walls.BLOCK, where=where.astype(np.int32), bits=bits)
    W = sight.load("room")
    assert sight.load("another") is None
paths.data = data

assert not W.clear((2, 1.5, 6), (8, 1.5, 6))  # through it
assert W.clear((2, 2.6, 6), (8, 2.6, 6)) and W.clear((2, 1.5, 1), (8, 1.5, 1))  # over it and beside it
assert W.clear((2, 1.5, 6), (4.9, 1.5, 6))  # up to it
assert W.clear((50, 1, 50), (60, 1, 50))  # there is nothing outside the map
assert W.hits((4, 1, 6), (5.1, 1, 6)) == [0] and W.hits((3, 0.5, 6), (3, -0.1, 6)) == [1] and W.hits((2, 1, 6), (3, 1.5, 6)) == []


def room(walls_):
    """a mesh of one floor, with those walls or without"""
    m = object.__new__(NavMesh)
    m.V, m.T = [(0, 0, 0), (12, 0, 0), (12, 0, 12), (0, 0, 12)], [[0, 1, 2, -1, -1, 1], [0, 2, 3, 0, -1, -1]]
    m.E, m.J, m.traps = {}, {}, set()
    m.G = {(x, z): [0, 1] for x in range(3) for z in range(3)}
    m.walls = walls_
    return m


assert room(None).shows((2, 0, 6), (8, 0, 6)) and not room(W).shows((2, 0, 6), (8, 0, 6)) and room(W).shows((2, 0, 1), (8, 0, 1))
assert room(None).reaches((3, 0, 6), (6, 0, 6)) and not room(W).reaches((3, 0, 6), (6, 0, 6))
m = room(W)
m.finds_solid()
assert m.through and m.free((2, 0, 1), (8, 0, 1)) and not m.free((2, 0, 6), (8, 0, 6)) and m.free((2, 0, 6), (4, 0, 6))
assert m.free((5, 0, 6), (8, 0, 6)) and m.free((2, 0, 6), (4.7, 0, 6)) and not m.free((2, 0, 6), (4.7, 0, 6), 0.35)  # to leave it, and with room for the body
assert room(None).free((2, 0, 6), (8, 0, 6))
assert room(W).shows((2, 1.2, 6), (8, 1.2, 6))  # both on top of something: over the wall

# what is thrown at the wall comes back, and what is thrown over it passes
for speed, passes in (((9, 2, 0), False), ((7, 8, 0), True)):
    thing = types.SimpleNamespace(what="frag", pos=[2, 1.5, 6], v=list(speed), stop=False, far=0)
    those = types.SimpleNamespace(rv=types.SimpleNamespace(nav=room(W)), me=types.SimpleNamespace(pos=lambda: (2, 0, 6)))
    those.bounce = types.MethodType(effects.Effects.bounce, those)
    for _ in range(80):
        effects.Effects.step(those, thing, 0.05)
    assert thing.stop and (thing.pos[0] > 5) == passes and -0.1 < thing.pos[1] < 0.4, (speed, thing.pos)

# --- the real ones
if not os.path.exists(paths.data("walls", walls.LIST)):
    sys.exit("The walls of the maps are missing: press Install")
for name in tables.maps():
    N, W = NavMesh(name), sight.load(name)
    middle = lambda i: [sum(N.V[k][axis] for k in N.T[i][:3]) / 3 for axis in range(3)]
    first, last = W.low + 1, W.low + W.across * sight.BLOCK * sight.CUBE - 1
    inside = [i for i in range(len(N.T)) if i not in N.traps and (np.array(middle(i)) > first).all() and (np.array(middle(i)) < last).all()]
    raised = lambda p, h: [p[0], p[1] + h, p[2]]
    free = ground = steps = 0
    some = random.sample(inside, min(400, len(inside)))
    for i in some:
        p = middle(i)
        ground += not W.clear(raised(p, 1.2), raised(p, -1.2))
        for j, _, _ in N.steps(i, False):
            q = middle(j)
            if 0.9 < math.dist(p, q) < 12:
                steps += 1
                free += W.clear(raised(p, 1.2), raised(q, 1.2))
    assert ground > 0.97 * len(some), (name, "there is no ground", ground / len(some))
    assert free > 0.88 * steps, (name, "there are walls where people walk", free / steps)
    N.walls = W
    N.finds_solid()
    L = [q for q in (N.random_point(middle(i), 6) for i in some[:100]) if q]
    assert solid(W, np.array(L)).sum() <= 1, (name, "they go inside a wall")  # one right on the side of a cube can fall on either
    if len(sys.argv) > 1:
        print(name, round(ground / len(some), 3), round(free / steps, 3))
print("ok")
