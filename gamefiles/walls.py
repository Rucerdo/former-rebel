"""What stops a bullet on each map, read from the physics of the game: data/walls/MAP.npz

A map is made of thousands of objects: each has a place and the name of its graph, .mgraphobject. The nodes "prefab:Collision" of a
graph name a body of a physics file, .mphys, and what it stops, as a mask. A physics file has how many bodies there are, where the exact
shape of each one is, and the bodies one after another with their name and a convex shape. The shapes are Havok tag files: sections with
their size and their name, where ITEM lists every array (type, place in DATA, how many).

The result is the map cut in cubes: the ones a surface goes through are full. They are stored in blocks of 8 x 8 x 8, and only the
blocks that have something: low = corner of the map, size = blocks along each axis, where = number of each of those blocks, bits = its cubes.
"""

import collections
import concurrent.futures
import functools
import math
import os
import re
import struct

import numpy as np

import paths
from gamefiles import bv2, image, level
from gamefiles.archive import Archive
from gamefiles.nav import points
from server.navigation import NavMesh
from server.sight import BLOCK, CUBE

BULLETS = 0x240  # both bits of the masks; the first one alone is where abilities cannot be placed
SEE_THROUGH = re.compile(r"glass(?!heavy)|leaves|grass|foliage", re.I)  # names of the materials that hide nobody
SIDE, BELOW, ABOVE = 24, 6, 12  # metres kept around the zones and the spawn points
LIST = "list.json"
MOST_PROCESSES = 4
LOT = 1000  # triangles worked out at a time
FEW = 100  # triangles: with less, a body is worked out again in each place
STEPS = np.array([1, 2, 3, 4, 6, 8, 12, 16, 24, 32, 48, 64, 96, 128, 192, 256, 384, 512, 768, 1024, 2048, 4096, 8192, 16384])
UNDER = 0.25  # metres: the mesh is a little above the ground on the slopes
GAP = 0.7 * CUBE  # metres between the points that cover a surface: no cube is left without one
PIECE = 16  # metres: a triangle with a longer side is cut
SMALLEST = 0.4  # metres: what is smaller hides nobody either
NAME_TO_SHAPE = 103  # bytes from the end of the name of a body to its convex shape
# types of the arrays of a shape
CORNERS, FACES, FACE_CORNERS = 0x37F, 0x473, 0x46  # of a convex piece
MESH, LIMITS, SECTION, QUAD, SHARED, PACKED, SHARED_PLACES = 0x482, 0x484, 0x452, 0x450, 0x8A, 0x79, 0x98
SECTION_SIZE = 96
UNUSED = (0xDE, 0xAD, 0xDE, 0xAD)  # fills a section that has no triangles of its own
WAY_IN, PARENT, PLACE, TURN, SCALE = 0, 1, 2, 3, 4  # inputs of the nodes: the first is that of a collision, the others of what it hangs from
ENABLED = 2  # another one of a collision


# --- shapes
def _arrays(data, start):
    """(arrays of a tag file: [type, place, how many], where it ends)"""
    end = start + (struct.unpack_from(">I", data, start)[0] & 0x3FFFFFFF)
    p, base, found = start + 8, 0, []
    while p < end:
        size, name = struct.unpack_from(">I", data, p)[0] & 0x3FFFFFFF, data[p + 4 : p + 8]
        if name == b"INDX":
            p += 8
            continue
        if name == b"DATA":
            base = p + 8
        if name == b"ITEM":
            rows = (struct.unpack_from("<3I", data, q) for q in range(p + 8, p + size, 12))
            found = [(kind & 0xFFFFFFF, base + place, count) for kind, place, count in rows]
        p += max(size, 8)
    return found, end


def _mesh(data, arrays):
    """triangles of a shape made of them, (n, 3, 3)"""
    arrays = {kind: rest for kind, *rest in reversed(arrays)}  # the first of each type

    def array(kind, form):
        place, count = arrays.get(kind, (0, 0))
        return np.frombuffer(data, form, count, place).astype(np.int64)

    limits, (first, sections), quads = arrays[LIMITS][0], arrays[SECTION], arrays[QUAD][0]
    low, high = (np.frombuffer(data, "<f4", 3, limits + x) for x in (0x30, 0x40))
    v = array(SHARED_PLACES, "<u8")
    places = low + np.stack([v & 0x1FFFFF, v >> 21 & 0x1FFFFF, v >> 42 & 0x3FFFFF], 1) * (high - low) / (0x1FFFFF, 0x1FFFFF, 0x3FFFFF)
    shared, packed, found = array(SHARED, "<u2"), array(PACKED, "<u4"), []
    for p in range(first, first + SECTION_SIZE * sections, SECTION_SIZE):
        codec = np.frombuffer(data, "<f4", 6, p + 48)
        own_at, shared_at, quad_at, _, own, count = struct.unpack_from("<4I2B", data, p + 72)
        v = packed[own_at : own_at + own]
        vertices = np.concatenate(
            [codec[:3] + np.stack([v & 0x7FF, v >> 11 & 0x7FF, v >> 22], 1) * codec[3:], places[shared[shared_at : shared_at + 256 - own]]]
        )
        q = np.frombuffer(data, "u1", 4 * count, quads + 4 * quad_at).reshape(-1, 4)
        q = q[(q != UNUSED).any(1)]
        found += [vertices[q[:, :3]], vertices[q[q[:, 2] != q[:, 3]][:, [0, 2, 3]]]]
    return np.concatenate(found) if found else np.zeros((0, 3, 3))


def _convex(data, arrays):
    """triangles of one or several convex pieces: each has its corners and, after them, its faces"""
    found = []
    for i, (kind, place, count) in enumerate(arrays):
        if kind != CORNERS:
            continue
        corners = np.frombuffer(data, "<f4", 3 * count, place).reshape(-1, 3)
        after = {kind: rest for kind, *rest in reversed(arrays[i + 1 : i + 5])}
        if FACES not in after or FACE_CORNERS not in after:
            continue
        for first, n, _ in struct.iter_unpack("<H2B", data[after[FACES][0] :][: 4 * after[FACES][1]]):
            f = data[after[FACE_CORNERS][0] + first :][:n]
            found += [(corners[f[0]], corners[f[k]], corners[f[k + 1]]) for k in range(1, n - 1)]
    return np.array(found, dtype=float).reshape(-1, 3, 3)


def bodies(data):
    """{name: its shape} of a physics file, without reading the shapes yet"""
    count = struct.unpack_from("<I", data, 12)[0]
    exact, starts, found = struct.unpack_from(f"<{count}I", data, 16), [m.start() - 4 for m in re.finditer(b"TAG0", data)], {}
    before = i = 0
    for place in exact:
        if i >= len(starts):
            break
        name = data[before : starts[i]][:-NAME_TO_SHAPE].rsplit(b"\0", 1)[-1].rsplit(b"\xff", 1)[-1]
        i += not place  # without a place of its own, the exact shape goes right after the convex one
        start = next((p for p in starts if p >= place), None) if place else starts[i] if i < len(starts) else None
        if start is not None:
            found[name.decode("latin1")] = _arrays(data, start)[0]
        before = _arrays(data, starts[i])[1] if i < len(starts) else 0
        i += 1
    return found


def body(data, name):
    """triangles of one body"""
    arrays = bodies(data).get(name, [])
    return _mesh(data, arrays) if any(kind == MESH for kind, *_ in arrays) else _convex(data, arrays)


# --- objects
def _number(x):
    return bv2.floats(x) if isinstance(x, tuple) else x


def _placed(place, turn, scale):
    """3 x 4 matrix; turn in degrees"""
    x, y, z = np.radians(turn)
    rx = np.array([[1, 0, 0], [0, math.cos(x), -math.sin(x)], [0, math.sin(x), math.cos(x)]])
    ry = np.array([[math.cos(y), 0, math.sin(y)], [0, 1, 0], [-math.sin(y), 0, math.cos(y)]])
    rz = np.array([[math.cos(z), -math.sin(z), 0], [math.sin(z), math.cos(z), 0], [0, 0, 1]])
    return np.column_stack([ry @ rx @ rz * np.array(scale, float), np.array(place, float)])


def _join(a, b):
    """what b does first and a afterwards"""
    return np.column_stack([a[:, :3] @ b[:, :3], a[:, :3] @ b[:, 3] + a[:, 3]])


NOWHERE = _placed((0, 0, 0), (0, 0, 0), (1, 1, 1))


def _numbered(nodes):
    """{number: node}: the first ones can come as a list, on its own or under an empty name"""
    listed, named = (nodes, {}) if isinstance(nodes, list) else (nodes.get("", []), nodes)
    return {k: v for k, v in [*enumerate(listed), *named.items()] if isinstance(v, dict)}


class Graph:
    """the collisions of a kind of object that stop bullets"""

    def __init__(self, data):
        root = bv2.read(data)[-1]
        self.nodes, self.into, self.usual = _numbered(root.get("nodesById") or {}), collections.defaultdict(dict), {}
        for source, pin, target, entry in root.get("connectionsById") or []:
            self.into[target][entry] = source, pin
        for node in self.nodes.values():
            if node.get("type") == "prefab:GraphObjectInputs" and node.get("defaults"):
                constants = _numbered(node["defaults"]["nodesById"])
                self.usual = {pin: constants[source].get("value") for source, _, _, pin in node["defaults"]["connectionsById"] if source in constants}
        self.solid = {}
        for number, node in self.nodes.items():
            if node.get("type") == "prefab:Collision" and _mask(node) & BULLETS == BULLETS and not SEE_THROUGH.search(node["meshName"]):
                self.solid[number] = node["physFilename"].lower(), node["meshName"]

    def value(self, own, number, entry):
        """what arrives at that input, as far as it can be known without running the graph; None if not"""
        source, pin = self.into[number].get(entry, (None, 0))
        node = self.nodes.get(source, {})
        kind = node.get("type")
        if kind == "prefab:GraphObjectInputs":
            return own.get(pin, self.usual.get(pin))
        if kind == "native:Constant":
            return node.get("value")
        if kind == "native:Not":
            x = self.value(own, source, 1)
            return None if x is None else not x
        if kind in ("native:And", "native:Or"):
            both = [self.value(own, source, k) for k in (1, 2)]
            stops = kind == "native:Or"
            return stops if any(x is not None and bool(x) == stops for x in both) else None if None in both else not stops
        return None

    def place(self, own, number, entry=WAY_IN, depth=0):
        """where the thing that input hangs from is, inside the object"""
        source = self.into[number].get(entry, (None, 0))[0]
        kind = self.nodes.get(source, {}).get("type")
        if depth > 20 or kind not in ("prefab:Locator", "prefab:MeshNormal", "native:ArrayCreate"):
            return NOWHERE
        if kind == "native:ArrayCreate":
            return self.place(own, source, PARENT, depth + 1)
        values = []
        for entry, usual in ((PLACE, (0, 0, 0)), (TURN, (0, 0, 0)), (SCALE, (1, 1, 1))):
            x = _number(self.value(own, source, entry))
            values.append(x if isinstance(x, list) and len(x) == 3 else usual)
        return _join(self.place(own, source, PARENT, depth + 1), _placed(*values))

    def collisions(self, own):
        """(file, body, place inside the object) of those that are there"""
        for number, (file, name) in self.solid.items():
            wired = ENABLED in self.into[number]
            if not wired or self.value(own, number, ENABLED):
                yield file, name, self.place(own, number)


def _mask(node):
    mask = node.get("collisionMask")
    return mask[0] if isinstance(mask, tuple) else mask or 0


def objects(archive, m, doors):
    """those of a map, except the doors, which open: the files of its world say in their name whose they are"""
    found = {}
    for name in archive:
        if not name.startswith(level.folder(m["world"])) or not name.endswith(f"[{m['uid'].lower()}].mbucket"):
            continue
        try:
            nodes = bv2.read(archive.read(name))
        except ValueError:
            continue
        for node in nodes:
            if isinstance(node, dict) and node.get("type") == "Prop" and node.get("resource") and isinstance(node.get("matrix"), list):
                if not node.get("disableCollision") and "spawn_barrier" not in node["resource"].lower() and bv2.uid(node["uid"]) not in doors:
                    found.setdefault(node["uid"], node)
    return found.values()


def limits(around):
    """opposite corners of the part of the map that is kept"""
    return np.min(around, 0) - (SIDE, BELOW, SIDE), np.max(around, 0) + (SIDE, ABOVE, SIDE)


def cover(t, gap):
    """points all over those triangles, that far apart at most"""
    edge = np.linalg.norm(np.roll(t, -1, 1) - t, axis=2)
    turn = (edge.argmin(1)[:, None] + np.arange(3)) % 3  # the shortest side goes first
    a, b, c = np.take_along_axis(t, turn[:, :, None], 1).transpose(1, 0, 2)
    # rows from the shortest side to the opposite corner; only some numbers of them, to work out many triangles together
    across, along = (STEPS[np.searchsorted(STEPS, np.ceil(x / gap))] for x in (edge.min(1), edge.max(1)))
    single = along == 1
    found = [t[single].mean(1)]
    kinds = across * STEPS[-1] * 2 + along
    for kind in np.unique(kinds[~single]):
        same = kinds == kind
        n, rows = kind // (STEPS[-1] * 2), kind % (STEPS[-1] * 2)
        s, r = (x.ravel() / k for x, k in zip(np.mgrid[: n + 1, : rows + 1], (n, rows)))
        found.append((np.stack([(1 - r) * (1 - s), (1 - r) * s, r], 1).astype(np.float32) @ np.stack([a[same], b[same], c[same]], 1)).reshape(-1, 3))
    return np.concatenate(found)


def inside(t, high):
    """what there is of those triangles between 0 and that corner, in pieces that are not huge"""
    found = []
    while len(t):
        t = t[(t.max(1) >= 0).all(1) & (t.min(1) <= high).all(1)]
        huge = np.linalg.norm(np.roll(t, -1, 1) - t, axis=2).max(1) > PIECE
        found.append(t[~huge])
        a, b, c = t[huge].transpose(1, 0, 2)
        x, y, z = (a + b) / 2, (b + c) / 2, (c + a) / 2
        t = np.concatenate([np.stack(four, 1) for four in ((a, x, z), (x, b, y), (z, y, c), (x, y, z))])
    return np.concatenate(found) if found else t


def little_by_little(t, high):
    """points all over those triangles, in several lots"""
    t = inside(t, high)
    for k in range(0, len(t), LOT):
        yield cover(t[k : k + LOT], GAP)


def thin(p, gap):
    """one point in each place is enough"""
    cell = np.floor((p - p.min(0)) / gap).astype(np.int64)
    across = cell.max(0) + 1
    return p[np.unique((cell[:, 0] * across[1] + cell[:, 1]) * across[2] + cell[:, 2], return_index=True)[1]]


class Shapes:
    """bodies of the physics files; those with many triangles, as points, because the same one is in many places"""

    def __init__(self, archive, high):
        self.archive, self.high, self.read, self.points, self.times = archive, high, {}, {}, collections.Counter()

    def __call__(self, file, name, place):
        """(what gives lots of points of that body in that place, or None if it is too small to hide anybody; its limits)"""
        if (file, name) not in self.read:
            t = (body(self.archive.read(file), name) if file in self.archive else np.zeros((0, 3, 3))).astype(np.float32)
            self.read[file, name] = (t, t.min((0, 1)), t.max((0, 1))) if len(t) else (t, 0, 0)
        t, a, b = self.read[file, name]
        if not len(t):
            return None, 0, 0
        turn, move = place[:, :3].astype(np.float32), place[:, 3].astype(np.float32)
        middle, reach = turn @ (a + b) / 2 + move, np.abs(turn) @ (b - a) / 2
        if 2 * reach.max() < SMALLEST:
            return None, 0, 0

        def points():
            self.times[file, name] += 1
            if len(t) < FEW or self.times[file, name] == 1 or reach.max() > PIECE:
                return little_by_little(t @ turn.T + move, self.high)
            scale = np.linalg.norm(turn, axis=0).max()
            step = 2.0 ** math.ceil(math.log2(scale) - 0.01)  # the sizes that are almost the same share their points
            if (file, name, step) not in self.points:
                self.points[file, name, step] = thin(cover(t, GAP / step), GAP / step)
            return [self.points[file, name, step] @ turn.T + move]

        return points, middle - reach, middle + reach


def fill(full, dots):
    """full = one yes or no per cube; dots = points, from the corner of the map"""
    c = np.floor(dots / CUBE).astype(np.int32)
    c = c[((c >= 0) & (c < full.shape)).all(1)]
    full[c[:, 0], c[:, 1], c[:, 2]] = True


def cubes(props, shapes, low, full):
    """fills the cubes something goes through"""
    archive, graphs = shapes.archive, {}
    for node in props:
        name = node["resource"].lower()
        if name not in archive:
            continue
        if name not in graphs:
            graphs[name] = Graph(archive.read(name))
        rows = np.array([bv2.floats(r) for r in node["matrix"][:3]], float)
        rows[:, 3] -= low
        for file, body_name, place in graphs[name].collisions(node.get("graphInput") or {}):
            dots, a, b = shapes(file, body_name, _join(rows, place))
            if not dots or (b < 0).any() or (a > shapes.high).any():
                continue
            for lot in dots():
                fill(full, lot)


def blocks(full, size):
    """(numbers of the blocks with something, their cubes as bits)"""
    x, y, z = full // (size[1] * size[2]), full // size[2] % size[1], full % size[2]
    across = size // BLOCK
    block = (x // BLOCK * across[1] + y // BLOCK) * across[2] + z // BLOCK
    where, row = np.unique(block, return_inverse=True)
    bits = np.zeros((len(where), BLOCK**3), bool)
    bits[row, (x % BLOCK * BLOCK + y % BLOCK) * BLOCK + z % BLOCK] = True
    return where, np.packbits(bits, 1, "little")


def ground(name, low, full):
    """fills those under where one walks: the hills are not objects"""
    mesh = NavMesh(name)
    corners = np.array(mesh.V)[np.array([t[:3] for t in mesh.T])] - low - (0, UNDER, 0)
    for lot in little_by_little(corners.astype(np.float32), np.array(full.shape) * CUBE):
        fill(full, lot)


def build_map(name, m, doors, folder):
    """in a process of its own. Returns what it has to tell"""
    archive = _archive()
    low, high = limits(points(m))
    size = np.ceil((high - low) / CUBE / BLOCK).astype(np.int64) * BLOCK
    full = np.zeros(size, bool)
    cubes(objects(archive, m, doors), Shapes(archive, size * CUBE), low, full)  # nothing is kept for the next map: it would be a lot of memory
    ground(name, low, full)
    where, bits = blocks(np.flatnonzero(full), size)
    np.savez_compressed(os.path.join(folder, name + ".npz"), low=low, size=size // BLOCK, where=where.astype(np.int32), bits=bits)
    return f"walls {name}: {len(where)} blocks"


@functools.lru_cache(1)
def _archive():
    return Archive(lambda name: name.endswith((".mgraphobject", ".mphys", ".mbucket")))


def build(maps, tell=functools.partial(print, flush=True)):
    folder, doors = paths.data("walls"), paths.load_json(paths.data("doors.json"), {})
    os.makedirs(folder, exist_ok=True)
    several = max(1, min(MOST_PROCESSES, (os.cpu_count() or 2) // 2))
    with concurrent.futures.ProcessPoolExecutor(several, initializer=image.use, initargs=(image.current(),)) as pool:
        works = [pool.submit(build_map, name, m, {d[0] for d in doors.get(name, ())}, folder) for name, m in maps.items()]
        for n, work in enumerate(concurrent.futures.as_completed(works), 1):
            tell(work.result())
            tell(f"{100 * n // len(works)}%")
    paths.save_json(os.path.join(folder, LIST), sorted(maps))  # the last thing: with it, all of them are there


if __name__ == "__main__":
    image.receive()
    build(paths.load_json(paths.data("maps.json")))
