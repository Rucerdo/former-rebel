"""Starts on the client any skill script of the game (data/scripts.json: name -> UID) at a point of the map.
It draws the original explosions, fire and dust: op26 (script and execution) + long op40 with the position.
The ..._impact scripts also ask the server for an object (node RequestSpawnSkillObject): it is answered with op43, list 13 (objeto()). With another object in
WeaponItemTypeUID the game draws its model: that is how weapons fall to the ground. op37 ends the script and removes the object without exploding it."""

import math
import random
import struct
import time

from server import skills, tables
from server.scoreboard import stop, uid_bytes, varint, zz

EXPLOSION = "player_sig_grenadelauncher_explosion"
ROCKET = "skill_player_rocketlauncher_explosion"
DUST = "detonate_grenade"
CLOUD = "un_wall_explosion"
FIRE = "player_skill_clustergrenade_bomblet"
MARK = "skill_player_skill011_pulsed_entity"  # red diamond over its owner, visible through walls
KIND = b"SkillScriptDeployInfoDataType"
NULL = "#" + "0" * 32

# script -> (number of the definition of the object, node that asks for it)
# and the health that the object has, if it can be broken
OBJECTS = {
    "player_weapon_gadget_frag_impact": (0x935338A2, 7699),
    "player_weapon_gadget_sticky_impact": (0x935338A2, 8881),
    "player_weapon_gadget_emp_impact": (0x935338A2, 7770),
    "player_weapon_gadget_flashbang_impact": (0x935338A2, 8248),
    "player_weapon_gadget_smoke_impact": (0x895F06FA, 7887),
    "player_weapon_gadget_proximity_mine_impact": (0xB0DED603, 10007),
    "skill_ultimate_tankshield_deploy": (0x1247A0A2, 575, 1500),
    "skill_player_skill016_deploy": (0x5CF20668, 47252, 1),
    "skill_ultimate_ultra006_deploy": (0x342E14C0, 14267, 500),
}  # plasma bubble (follows its owner), electrified wire and beacon of the swarm
WEAPON = "player_weapon_gadget_flashbang_impact"  # the only one that shows the model without a warning icon


def op401(i):
    """erases an ability object (the opposite of op43, same header and list)"""
    return b"\3" + varint(1 << 13) + b"\1" + varint(i) + b"\0"


def source_of(p, obj=None, yaw=0.0, fuse=0, timed_out=False):
    c, n = math.cos(yaw), math.sin(yaw)
    m = "{ %.6g 0 %.6g %.6g, 0 1 0 %.6g, %.6g 0 %.6g %.6g, 0 0 0 1, }" % (c, n, p[0], p[1], -n, c, p[2])
    return (
        "{ BodyPartUID = %s, HitEntity = %s, HitEntityTransform = %s, HitSurfaceNormal = 0 1 0, ThrowId = 1, TimeLeftMS = %d, TrajectoryDirectionOnEnd = 0 0 1, Transform = %s, "
        'Type = "Ballistic", WeaponItemTypeUID = %s, myDeploymentTimestamp = l0, myFireEventIndex = 0, myInitialOrientation = 0 0 0, myOvercooked = false, myTimedOut = %s, }'
        % (NULL, NULL, m, fuse, m, "#" + obj if obj else NULL, str(timed_out).lower())
    ).encode()


def op40(owner, script, execution, p, obj=None, yaw=0.0, fuse=0, root_dir=0, timed_out=False):
    """root = index of the script that launches it (root and parent): without it some come out halfway"""
    t = source_of(p, obj, yaw, fuse, timed_out)
    return (
        varint(owner)
        + varint(script)
        + varint(root_dir)
        + varint(execution)
        + varint(root_dir)
        + b"\1"
        + varint(len(KIND))
        + KIND
        + varint(len(t))
        + t
        + b"\1\0\0\0\0"
    )


def new_name():
    """a UID that nobody has"""
    return f"93BCD0A6{random.getrandbits(32):08X}{random.getrandbits(47) | 1 << 46:016X}"


class Run:
    """a script under way: who = index of its owner; i = that of this execution; asks = that of the script with the nodes that wait (itself, or the one it runs)"""

    def __init__(self, title, who, i, asks, name=None):
        """name = the UID of this execution, as it is written"""
        self.title, self.who, self.i, self.asks, self.name = title, who, i, asks, name


class Object:
    """what a script leaves on the map. The game of whoever has the script creates it first and says what it has called it (op367): it has to be given back with that same name, or there are two.
    source, node = execution and node that ask for it; body(player, place of its name in the table) = the op43"""

    def __init__(self, source, node, body):
        self.source, self.node, self.body = source, node, body
        self.due = time.time() + 0.3  # whoever has not given it a name by then sees it with ours
        self.name = None  # ours: (place in the table, UID)
        self.names = {}  # those that the games of the players gave it: player -> (place in the table, UID)

    def place(self, q):
        return self.names.get(q and q.u, self.name)


class ScriptRunner:
    """n() = current size of the UID table"""

    def __init__(self, send, n, owner, h=None):
        """h = player they belong to (room.py): they see themselves with the owner index and the others with theirs"""
        self.h = h
        self.send, self.n, self.owner, self.seen, self.objects = send, n, owner, {}, []
        self.G = tables.load("scripts")

    def owner_of(self, d, q):
        return self.h.i if self.h and q and q is not self.h and d == self.owner else d

    def object_uid(self, title, p, fuse, obj=None, yaw=0.0, owner=None, stuck=False, now=False):
        """script that leaves something on the map. stuck = moves with the owner (parent in the position field). fuse = seconds until it explodes; now = it does as soon as it touches something. Returns what end() needs"""
        u = self.G.get(title)
        if not u:
            return None
        d = owner or self.owner
        execution = uid_bytes(new_name())
        s, k = self.put(u, execution)
        stop(
            self.send,
            40,
            lambda q: op40(self.owner_of(d, q), s, k, p, obj, yaw, int(fuse * 1000), timed_out=now),
            f"op40 script {title} at {[round(v, 1) for v in p]}",
        )
        return d, k, self.leaves(title, execution, k, d, p, yaw, stuck)

    # --- objects
    def leaves(self, title, source, run, d, p, yaw=0.0, stuck=False):
        """that script asks for its object"""
        n, node, *health = OBJECTS[title]

        def body(q, k):
            w = self.owner_of(d, q)
            b = b"\3" + varint(1 << 13) + b"\1" + varint(k) + (b"\x0f" if health else b"\7") + varint(n) + varint(w) + varint(run) + zz(node) + bytes(4)
            b += b"\1" + bytes(12) + zz(-1) + varint(w) if stuck else b"\0" + struct.pack("<6f", *p, 0, yaw, 0)
            return b + (struct.pack("<f", *health) if health else b"")

        o = Object(source, node, body)
        self.objects = [*self.objects[-199:], o]
        return o

    def asked(self, q, source, node, uid):
        """op367: the game of that player has created the object of that script with that name. Returns whether it is one of these"""
        o = next((o for o in self.objects if o.source == source and o.node == node), None)
        if o and not o.place(q):
            k = self.put(uid)[0]
            o.names[q and q.u] = (k, uid)
            stop(self.send, 43, lambda x: o.body(x, k) if x is q else None, f"op43 object {k}, with the name that its game gave it")
        return bool(o)

    def takes_away(self, o):
        """the object goes away"""
        if o in self.objects:
            self.objects.remove(o)
            stop(self.send, 401, lambda q: op401(o.place(q)[0]) if o.place(q) else None, "op401 removes the object")

    def hit(self, o, d, by):
        """somebody hits it: the script that keeps it hears it and shows it. by = (index of the weapon, where)"""
        b = lambda q: varint(1) + varint(self.owner_of(self.owner, q)) + varint(o.place(q)[0]) + varint(by[0]) + struct.pack("<3f", *by[1])
        stop(self.send, 149, lambda q: b(q) + b"\1" + zz(0) + zz(0) + struct.pack("<f", d) if o.place(q) else None, None)

    def hurt(self, o, health):
        """what it has left"""
        b = lambda k: b"\3" + varint(1 << 13) + b"\1" + varint(k) + b"\x08" + struct.pack("<f", health) + b"\0"
        stop(self.send, 43, lambda q: b(o.place(q)[0]) if o.place(q) else None, f"op43 the object has {health} left")

    def put(self, *U):
        """UIDs (32 digits, or as they are written) in the table: their indices. The ones that never change, only once"""
        L, o = [], []
        i = self.n()
        for u in U:
            if u not in self.seen:
                L.append(uid_bytes(u) if isinstance(u, str) else u)
                self.seen[u] = i + len(L) - 1
            o.append(self.seen[u])
        if L:
            self.send(26, b"\0" + varint(len(L)) + b"".join(L), "op26 what the abilities name")
        return o

    def run(self, title, parent, kind, text, owner=None, has_child=False):
        """starts a script by name. parent = uid of the script of the ability in the hand (None = it has none); kind, text = its only argument"""
        u = self.G.get(title)
        if not u:
            return None
        execution = uid_bytes(new_name())
        s, p, i, c = self.put(u, parent or u, execution, skills.child(execution) if has_child else execution)
        r = Run(title, owner or self.owner, i, c, execution)
        root = p if parent else 0
        rest = b"\1" + skills.text(kind) + skills.text(text) + b"\0\0\0\0\0"
        self.tell(40, r, lambda w: varint(w) + varint(s) + varint(root) + varint(i) + varint(root) + rest, f"op40 script {title}")
        return r

    def alone(self, title):
        """a script without arguments that only its owner sees"""
        s, i = self.put(self.G[title], new_name())
        r = Run(title, self.owner, i, i)
        stop(self.send, 40, lambda q: varint(self.owner) + varint(s) + b"\0" + varint(i) + bytes(7) if q is self.h else None, f"op40 script {title}")
        return r

    def goes_on(self, title, start):
        """a script that the game of its owner has already started: everybody else starts it now, and it keeps going there. start = skills.read_start"""
        s, p, i, q = self.put(*start[:4])
        r = Run(title, self.owner, i, i, start[2])
        self.tell(40, r, lambda w: varint(w) + varint(s) + varint(p) + varint(i) + varint(q) + start[4], f"op40 confirms script {title}")
        return r

    def tell(self, op, r, body, text=None):
        """something about that script: body(index of its owner, as each player sees them)"""
        stop(self.send, op, lambda q: body(self.owner_of(r.who, q)), text)

    # --- the devices
    def as_seen(self, i, q):
        """character i for that player: oneself is always the same number"""
        return self.owner if q and q.i == i else i

    def about(self, op, body, whose, own=None, text=None):
        """something about a device of whose. own = only for its owner (True) or for everybody else (False)"""
        for_them = lambda q: own is None or own == (self.owner_of(whose, q) == self.owner)
        stop(self.send, op, lambda q: body if for_them(q) else None, text)

    def on_device(self, title, i, values, whose, name=None, own=None):
        """starts a script whose character is the device i. values = [(kind, text)]. Returns its place in the table"""
        s, k = self.put(self.G[title], name or skills.child(uid_bytes(new_name())))
        b = varint(i) + varint(s) + b"\0" + varint(k) + b"\0" + varint(len(values)) + b"".join(skills.text(x) + skills.text(v) for x, v in values) + bytes(5)
        self.about(40, b, whose, own, f"op40 script {title} on the device {i}")
        return k

    def off_device(self, i, k, whose, own=None):
        self.about(37, b"\2" + varint(i) + varint(k) + b"\0", whose, own, f"op37 end of a script of the device {i}")

    def go(self, r, nodes, *values):
        for x in nodes:
            self.tell(42, r, lambda w, x=x: skills.op42(w, r.asks, x, *values), f"op42 go on with {x} of {r.title}")

    def linked(self, r, node, device):
        self.tell(39, r, lambda w: skills.op39(w, r.asks, node, device), f"op39 device of {r.title}")

    def variables(self, r, values):
        self.tell(38, r, lambda w: skills.op38(w, r.i, values), f"op38 variables of {r.title}")

    def pulse(self, r, node, n):
        self.tell(361, r, lambda w: skills.op361(w, r.i, node, n), f"op361 pulse of {r.title}")

    def stops(self, r):
        for i in dict.fromkeys((r.asks, r.i)):
            self.tell(37, r, lambda w, i=i: b"\2" + varint(w) + varint(i) + b"\0", f"op37 end of {r.title}")

    def object_of(self, r, title, p, yaw=0.0):
        """the object that a script under way asks for"""
        return self.leaves(title, r.name if r.asks == r.i else skills.child(r.name), r.asks, r.who, p, yaw)

    def answers(self, h, nodes):
        """what a script of object_uid waits for"""
        h and self.go(Run("impact", h[0], h[1], h[1]), nodes)

    def tells(self, h, values):
        """and its variables"""
        h and self.variables(Run("impact", h[0], h[1], h[1]), values)

    def ended(self, h):
        """ends the script: the object goes away without exploding"""
        if h:
            stop(self.send, 37, lambda q: b"\2" + varint(self.owner_of(h[0], q)) + varint(h[1]) + b"\0", "op37 end of script")
        if h and len(h) > 2:
            self.takes_away(h[2])

    def turn(self):
        t = time.time()
        for o in self.objects:
            if o.name is None and o.due <= t:
                u = uid_bytes(new_name())
                o.name = self.put(u)[0], u
                stop(self.send, 43, lambda q, o=o: None if (q and q.u) in o.names else o.body(q, o.name[0]), "op43 ability object")

    def __call__(self, title, p, owner=None, obj=None, root_dir=None, hidden=None):
        """owner = index of another agent: the fire is painted on its owner, not on the point. obj = object (weapon that falls). hidden = the player who does not see it"""
        u = self.G.get(title)
        if not u:
            return
        e = f"93BCD0A6{random.getrandbits(32):08X}{random.getrandbits(47) | 1 << 46:016X}"
        i = self.n()
        L = []
        for x in (title, root_dir):
            if x and x not in self.seen:
                self.seen[x] = i + len(L)
                L.append(self.G[x])
        L.append(e)
        self.send(26, b"\0" + varint(len(L)) + b"".join(map(uid_bytes, L)), "op26 script")
        d = owner or self.owner
        only = title == MARK and self.h
        j = i + len(L) - 1  # the marks, only for the team of whoever sets them
        stop(
            self.send,
            40,
            lambda q: (
                None
                if only and q and q.team != self.h.team or hidden and q and q.u == hidden
                else op40(self.owner_of(d, q), self.seen[title], j, p, obj, root_dir=self.seen.get(root_dir, 0))
            ),
            f"op40 script {title} at {[round(v, 1) for v in p]}",
        )
        return Run(title, d, j, j)
