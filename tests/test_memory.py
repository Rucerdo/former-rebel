"""gamefiles/memory and launcher/install: only the known version is read, the game is closed whatever happens, and nothing of the program is left on disk."""

import os
import re
import struct
import subprocess
import sys
import tempfile

import paths
from gamefiles import archive, image, memory
from launcher import install


def header(date=memory.DATE, size=memory.SIZE):
    head = bytearray(memory.PAGE)
    head[:2] = b"MZ"
    struct.pack_into("<I", head, 60, 0x80)
    struct.pack_into("<I", head, 0x88, date)
    struct.pack_into("<I", head, 0xD0, size)
    return bytes(head)


class Program:
    """an open program, without opening any"""

    base = 0x7FF600000000

    def __init__(self, head, sign=memory.SIGN[1], empty=()):
        self.head, self.sign, self.empty, self.asked = head, sign, empty, []

    def read(self, at, size):
        self.asked.append((at, size))
        if at == memory.SIGN[0]:
            return self.sign
        if at in self.empty:
            return bytes(size)
        return (self.head if at == 0 else struct.pack("<Q", at) * (size // 8 + 1))[:size]


ranges = memory.ranges()
assert all(at % memory.PAGE == 0 and at + size <= memory.SIZE for at, size in ranges)
assert all(a + n < b for (a, n), (b, _) in zip(ranges, ranges[1:])), "in order, apart"
assert sum(size for _, size in ranges) < 1.5e6

# the parts travel to the other processes as they are
read = memory.take(Program(header()))
again = image.Image.unpack(read.pack())
assert (again.base, again.parts) == (read.base, read.parts)
at, size = ranges[5]
assert again.read(at + 8, 16) == read.parts[at][8:24] and again.u64(at) == at
for outside in (at + size - 4, memory.SIZE - 8):
    try:
        again.read(outside, 8)
        raise AssertionError("it was not read")
    except LookupError:
        pass

# another version: not one byte beyond its header
for head in (header(date=1), header(size=0x1000), b"MZ" + bytes(4094), bytes(4096)):
    other = Program(head)
    try:
        memory.take(other)
        raise AssertionError("another program was accepted")
    except memory.OtherProgram:
        assert other.asked == [(0, memory.PAGE)]
packed = Program(header(), sign=bytes(5))
assert memory.take(packed) is None and len(packed.asked) == 2, "it has not unpacked itself yet"
for at in memory.FILLED:
    assert memory.take(Program(header(), empty=(at,))) is None, "it has not filled that in yet"

# read_program: the "game" is a program that only waits
waits = [sys.executable, "-c", "import time; time.sleep(60)"]
with tempfile.TemporaryDirectory() as folder:
    game = os.path.join(folder, "game.exe")
    open_, opened = subprocess.Popen, []

    def popen(command, **options):
        if command[0] != game:
            return open_(command, **options)
        with open(os.path.join(folder, "local_client.log"), "w") as f:
            f.write("network hooks")
        opened.append(open_(waits))
        return opened[-1]

    def attempt(head, process, readable=lambda: True, most=4):
        """-> (what it returns or the reason of the failure, whether a game was opened and is closed)"""
        with open(game, "wb") as f:
            f.write(head)
        opened.clear()
        memory.Process, archive.readable = process, readable
        try:
            result = install.read_program(folder, lambda text: None, most)
        except Exception as e:
            result = e
        return result, [p.poll() is not None for p in opened]

    install.subprocess.Popen, install.game_open = popen, lambda: False
    before = os.environ.pop(image.FILE, None)
    broken = lambda opened: 1 / 0
    assert attempt(header(), lambda opened: Program(header())) == (read.pack(), [True])
    result, closed = attempt(header(date=1), broken)
    assert isinstance(result, install.Failure) and closed == [], "another version is not even opened"
    for process, readable in ((lambda opened: Program(header(date=1)), None), (lambda opened: Program(header()), lambda: False)):
        result, closed = attempt(header(), process, readable)
        assert isinstance(result, install.Failure) and closed == [True], result
    result, closed = attempt(header(), broken)
    assert isinstance(result, ZeroDivisionError) and closed == [True], "closed also when something unexpected fails"
    assert sorted(os.listdir(folder)) == ["game.exe", "local_client.log"]
    install.subprocess.Popen = open_
    if before:
        os.environ[image.FILE] = before

    # what version 0.1.0 left
    install.OLD_COPIES = tuple(os.path.join(folder, x) for x in ("module.bin", "index.bin"))
    for name in ("module.bin", install.OLD_COPY_IN_GAME):
        with open(os.path.join(folder, name), "wb") as f:
            f.write(b"old")
    install.remove_old_copies(folder)
    install.remove_old_copies(folder)
    assert sorted(os.listdir(folder)) == ["game.exe", "local_client.log"]

# with only those parts the messages come out the same as with the whole program
if os.environ.get(image.FILE) and os.path.exists(paths.data("entry_messages.json")):
    from gamefiles import messages

    whole = image.current()
    image.use(image.Image(whole.base, {at: whole.read(at, size) for at, size in ranges}))
    parts = [list(x) for x in messages.build()]
    image.use(whole)
    assert parts == [list(x) for x in messages.build()]

# every size of picture the pages ask for is prepared
if os.path.exists(paths.data("skins.json")):
    from launcher import prepare

    sizes = {n for name in ("MAP", "BACKDROP", "EMBLEM", "PERSON", "OUTFIT", "ABILITY", "PIECE", "BADGE", "CHEVRON", "DRAWING") for n in getattr(prepare, name)}
    for page in ("common.js", "host.js", "player.js"):
        with open(os.path.join(paths.ROOT, "launcher", "web", page), encoding="utf-8") as f:
            asked = {int(n) for n in re.findall(r"\b(?:photo|url)\((?:[^(),]|\([^()]*\))+, (\d+)", f.read())}
        assert asked and asked <= sizes, (page, asked - sizes)
