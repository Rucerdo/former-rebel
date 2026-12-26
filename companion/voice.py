"""The announcer of the kills: "Double kill", "Headshot"... The server says which line, and it sounds on this computer, over the game and without touching it.
Nothing sounds until the player asks for it in the launcher, which downloads the lines from the page of their author. Whoever has their own puts them in
state/sounds, as .wav files with the names of LINES: they go before the others."""

import array
import collections
import hashlib
import http.client
import io
import os
import threading
import time
import urllib.request
import wave
from concurrent import futures

import paths

FOLDER = paths.state("sounds")
PACK = os.path.join(FOLDER, "warlord")
CREDIT = "WARLORD, VoiceBosch (CC BY-SA 4.0)"
ABOUT = """WARLORD - Video Game Announcer, by VoiceBosch
https://opengameart.org/content/warlord-video-game-announcer
Licence: CC BY-SA 4.0, https://creativecommons.org/licenses/by-sa/4.0/
These files are as their author published them. Whoever shares them has to keep this credit and this licence.
"""
SOURCE = "https://opengameart.org/sites/default/files/"
LARGEST = 2 << 20
# what happens: the line of the author's pack and its SHA-256
LINES = {
    "first_blood": ("08._first_blood.wav", "cfaf6773b0eba0acc4b938a51643356642c858da4dc17ea5fecca7f439519208"),
    "headshot": ("09._headshot.wav", "09208ebb796b45789d786850c540a42e8441c2f4709a8658aa8ea2a36c141b58"),
    "longshot": ("16._precision_kill.wav", "4325ad8ef6b6ec049a5835df9d3f9f4775b95b6b397de7d5250c0886c58c2075"),
    "humiliation": ("13._elimination.wav", "f4a0e8af0ec489f969323b02e15a963ca5bced70a2a6a9527b6e43694981f052"),
    "revenge": ("27._revenge_kill.wav", "074022ee0249dbc82daf6ce331f42f777e67f1065136edbde2dbaf4f2a9bf8a8"),
    "double_kill": ("03._double_kill.wav", "fb7980a0f9fd30cba28b9a9eccb4b29bd0c24bff3a0fbe046669afa65d237364"),
    "triple_kill": ("04._triple_kill.wav", "c5711c079b2509bccc4b3689bcd18812054219c7d16fcea4ffc86a32670e3164"),
    "multi_kill": ("24._annihilation.wav", "1cb72e2baa5448552a2803c1bfc0f912889f3680cbc623204109b527904b60de"),
    "monster_kill": ("26._eradication.wav", "d2704147169c52347882a4b6c0f3d29773259e068f27235365b0a18ae16364e3"),
    "rampage": ("02._rampage.wav", "1b573716d55af90f387a8f005553e8f6b37f7b4e639fbefca0064f314b2a9493"),
    "dominating": ("05._dominating.wav", "e363af384e62c1bedf589d748f0d121f31b7d8dad8f8b2128a203c65a070a85f"),
    "unstoppable": ("06._unstoppable.wav", "f17096eceabc41d429d1f3d879872cb87619f776e8585ac60834b0407d11d00c"),
    "last_one": ("15._last_man_standing.wav", "916101c51666d77137164b04b454004cae5273388864b6634872775c770a731e"),
}
LATE = 3  # seconds after which a line that is waiting is no longer worth saying


class Failure(Exception):
    """its text is the name of the one that the window shows"""


def _read(path):
    try:
        with open(path, "rb") as f:
            return f.read()
    except OSError:
        return None


def missing():
    """the lines of the pack that are not here yet"""
    return [k for k, (name, _) in LINES.items() if not os.path.isfile(os.path.join(PACK, name))]


def _get(name):
    request = urllib.request.Request(SOURCE + name, headers={"User-Agent": "former-rebel"})
    try:
        with urllib.request.urlopen(request, timeout=20) as r:
            return r.read(LARGEST + 1)
    except (OSError, ValueError, http.client.HTTPException) as e:
        raise Failure("voice.no_answer") from e


def download(get=_get):
    """the ones that are missing. Each one is kept only if it is exactly the one this project knows"""

    def one(k):
        name, digest = LINES[k]
        body = get(name)
        if hashlib.sha256(body).hexdigest() != digest:
            raise Failure("voice.changed")
        path = os.path.join(PACK, name)
        with open(path + ".new", "wb") as f:
            f.write(body)
        os.replace(path + ".new", path)

    os.makedirs(PACK, exist_ok=True)
    with futures.ThreadPoolExecutor(3) as pool:
        list(pool.map(one, missing()))
    with open(os.path.join(PACK, "CREDIT.txt"), "w", encoding="utf-8") as f:  # it goes wherever they go
        f.write(ABOUT)


def quieter(body, volume):
    """the same .wav with its samples at that volume (0 to 100). What is not of 16 bits stays as it is"""
    try:
        with wave.open(io.BytesIO(body)) as w:
            about, samples = w.getparams(), array.array("h")
            if about.sampwidth != 2 or volume >= 100:
                return body
            samples.frombytes(w.readframes(about.nframes))
    except (wave.Error, EOFError, ValueError):
        return body
    out = io.BytesIO()
    with wave.open(out, "wb") as w:
        w.setparams(about)
        w.writeframes(array.array("h", (x * volume // 100 for x in samples)).tobytes())
    return out.getvalue()


def line(name, volume):
    """the .wav of that line, or None. The player's own one goes first"""
    if name not in LINES:
        return None
    body = _read(os.path.join(FOLDER, name + ".wav")) or _read(os.path.join(PACK, LINES[name][0]))
    return body and quieter(body, volume)


def _sound(body):
    import winsound

    winsound.PlaySound(body, winsound.SND_MEMORY | winsound.SND_NODEFAULT)  # waits until it ends


class Voice:
    """one line after another, without anybody waiting for them. volume() is asked each time: it can change during the match"""

    def __init__(self, volume, sound=_sound, watch=time.time):
        self.volume, self.sound, self.watch = volume, sound, watch
        self.L = collections.deque(maxlen=2)
        self.k = threading.Condition()
        self.runs = False

    def say(self, name):
        if name not in LINES or not self.volume():
            return
        with self.k:
            self.L.append((self.watch(), name))
            if not self.runs:
                self.runs = True
                threading.Thread(target=self._run, daemon=True).start()
            self.k.notify()

    def _run(self):
        while True:
            with self.k:
                while not self.L:
                    self.k.wait()
                t, name = self.L.popleft()
            volume = self.volume()
            body = volume and self.watch() - t < LATE and line(name, volume)
            if body:
                try:
                    self.sound(body)
                except RuntimeError:
                    pass  # no speakers, or a file that is not a .wav
