"""The announcer of the kills: which line deserves each one (server/announcer.py), and downloading and playing them (companion/voice.py). Nothing goes over the network and nothing sounds."""

import array
import hashlib
import io
import os
import tempfile
import time
import wave

from companion import voice
from server.announcer import Voice

T = [100.0]
said = []
v = Voice(said.append, lambda: T[0])


def kills(*a, after=10, **k):
    T[0] += after
    said.clear()
    v.kill(*a, **k)
    assert all(x in voice.LINES for x in said), said
    return said[:]


assert kills("a", 1, head=True) == ["first_blood"]
assert kills("a", 2, head=True) == ["headshot"]
assert kills("a", 3) == [] and kills("a", 4, dist=45) == ["longshot"]
assert kills("a", 5) == ["rampage"] and kills("a", 6, melee=True, head=True) == ["humiliation"]
assert [kills("a", n, after=1) for n in range(7, 12)] == [
    ["double_kill"],
    ["triple_kill"],
    ["multi_kill"],
    ["monster_kill", "dominating"],
    ["monster_kill"],
]
v.dies("b")
assert kills("a", 1, after=1) == [] and kills("b", 2) == ["revenge"] and kills("b", 3) == []
assert kills("a", 15) == ["unstoppable"] and kills("a", 16) == [] and kills("a", 20) == ["unstoppable"]
v.zero()
v.other()
assert kills("a", 1) == []


# the lines: only what is known is kept, and the player's own ones go first
def wav(*samples, bits=16):
    o = io.BytesIO()
    with wave.open(o, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(bits // 8)
        w.setframerate(8000)
        w.writeframes(array.array("h" if bits == 16 else "B", samples).tobytes())
    return o.getvalue()


def samples(body):
    with wave.open(io.BytesIO(body)) as w:
        return list(array.array("h", w.readframes(w.getnframes())))


with tempfile.TemporaryDirectory() as folder:
    voice.FOLDER, voice.PACK = folder, os.path.join(folder, "warlord")
    assert len(voice.missing()) == len(voice.LINES) and voice.line("headshot", 50) is None
    try:
        voice.download(lambda name: b"something else")
    except voice.Failure as e:
        assert str(e) == "voice.changed"
    else:
        raise AssertionError("it was kept")
    assert not any(f for _, _, f in os.walk(folder))
    known = voice.LINES
    voice.LINES = {"headshot": ("a.wav", hashlib.sha256(b"a.wav").hexdigest())}
    voice.download(str.encode)
    assert not voice.missing()
    with open(os.path.join(voice.PACK, "CREDIT.txt"), encoding="utf-8") as f:
        assert "VoiceBosch" in f.read()
    voice.LINES = known
    name = voice.LINES["headshot"][0]
    with open(os.path.join(voice.PACK, name), "wb") as f:
        f.write(wav(1000, -1000, 32767))
    assert "headshot" not in voice.missing() and samples(voice.line("headshot", 50)) == [500, -500, 16383]
    with open(os.path.join(folder, "headshot.wav"), "wb") as f:
        f.write(wav(8, -8))
    assert samples(voice.line("headshot", 100)) == [8, -8]
    assert voice.quieter(wav(1, 2, bits=8), 10) == wav(1, 2, bits=8) and voice.quieter(b"no", 10) == b"no"
    assert voice.line("../headshot", 100) is None

    # one after another, and nothing with the volume at zero
    volume, heard = [0], []
    w = voice.Voice(lambda: volume[0], heard.append)
    w.say("headshot")
    assert not w.runs
    volume[0] = 100
    w.say("nothing")
    w.say("headshot")
    w.say("headshot")
    until = time.time() + 5
    while len(heard) < 2 and time.time() < until:
        time.sleep(0.01)
    assert heard == [wav(8, -8)] * 2
print("voice fine")
