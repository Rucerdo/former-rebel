"""Pictures, fonts and 3D weapons for the windows. They are taken from the installed game (gamefiles/art.py) and kept in assets/, on this computer only.
None of it is distributed: everybody takes it from their own copy."""

import functools
import hashlib
import json
import os
import re
import threading
from concurrent.futures import ProcessPoolExecutor

import paths
from launcher.i18n import t

VERSION = 1  # raise it when what is saved changes
LONGEST = 4096
# kind of attachment -> socket in the model of the weapon
SOCKETS = dict(
    UI_Optic="Optics",
    UI_Muzzle="Muzzle",
    UI_Barrel="Barrel",
    UI_Underbarrel="Underbarrel",
    UI_Magazine="Magazine",
    UI_TriggerGrip="TriggerGrip",
    UI_Buttstock="ButtStock",
)
FONTS = {f"borda-{x}.otf" for x in ("bold", "medium", "regular")} | {"eurostilenextpro-semibold.otf"}


def _wanted(name):
    if name.endswith((".dds", ".mmb", ".mgraphobject")):
        return any(x in name for x in ("/ui/", "/weapon", "/preview", "effect_textures", "sd_gn", "generic"))
    return name.rsplit("/", 1)[-1] in FONTS


# --- in the processes that assemble weapons
@functools.lru_cache(1)
def _pictures():
    from gamefiles import art

    return art.Pictures(_wanted)


def _assemble(parts, folder, name):
    from gamefiles import art

    paths.save_json(os.path.join(folder, name + ".json"), art.assembly(_pictures(), parts, folder, name))


class Assets:
    def __init__(self):
        self.lock = threading.RLock()
        self.pictures = None
        self.problem = ""
        self.tried = threading.Event()
        self.workers = None
        self.working = {}

    def open(self):
        """reads the index of the game (a few seconds)"""
        from gamefiles import art

        with self.lock:
            try:
                self.pictures, self.problem = art.Pictures(_wanted), ""
            except Exception as e:
                self.pictures, self.problem = None, f"{type(e).__name__}: {e}"
            self.tried.set()

    def close(self):
        with self.lock:
            self.pictures = None
            self.tried.clear()
            if self.workers:
                self.workers.shutdown(False, cancel_futures=True)
                self.workers = None

    def _ready(self):
        self.tried.wait(60)
        if not self.pictures:
            raise OSError(t("error.cannot_read_game", why=self.problem or "…"))
        return self.pictures

    def has(self, name):
        return bool(self.pictures) and name in self.pictures

    def image(self, name, longest=0):
        """path of the picture already converted, or None if the game does not have it"""
        name = name.lower()
        short = re.sub(r"[^a-z0-9_]", "_", name.rsplit("/", 1)[-1][:-4])[:70]
        f = os.path.join(paths.ASSETS, "img", f"{short}_{hashlib.sha1(name.encode()).hexdigest()[:8]}_{longest}.webp")
        if os.path.exists(f):
            return f
        pictures = self._ready()  # outside the lock: open() needs it
        if name not in pictures:
            return None
        with self.lock:
            image = pictures.image(name, longest or None).convert("RGBA")
        if longest and max(image.size) > longest:
            image.thumbnail((longest, longest))
        if image.getextrema()[3][0] == 255:
            image = image.convert("RGB")
        os.makedirs(os.path.dirname(f), exist_ok=True)
        temporary = f"{f}.{threading.get_ident()}"
        image.save(temporary, "WEBP", quality=90, method=3)
        os.replace(temporary, f)
        return f

    def font(self, name):
        if name not in FONTS:
            return None
        f = os.path.join(paths.ASSETS, "fonts", name)
        if not os.path.exists(f):
            pictures = self._ready()
            source = next((x for x in pictures if x.endswith("/" + name)), None)
            if not source:
                return None
            os.makedirs(os.path.dirname(f), exist_ok=True)
            with self.lock, open(f, "wb") as h:
                h.write(pictures.read(source))
        return f

    def serve(self, route, query):
        """what the page asks for: /img?n=NAME&l=LONGEST SIDE and /font/NAME"""
        if route == "/img":
            longest = query.get("l", "")
            return self.image(query.get("n", ""), min(LONGEST, int(longest)) if longest.isdigit() else 0)
        return self.font(route.removeprefix("/font/")) if route.startswith("/font/") else None

    def weapon(self, uid, fitted=(), skin=None):
        """assembled weapon with those attachments and that skin: {gltf, key, sockets, paint}"""
        from server import attachments, cosmetics, tables

        W, A = tables.load("weapons"), tables.load("attachments")
        look = cosmetics.SKINS.get(skin)
        look = look if look and look["weapon"] == uid else None
        parts = [((look and look["model"]) or W[uid]["model"], None)]
        for m in fitted:
            model, socket = (A.get(m) or {}).get("model"), SOCKETS.get((attachments.ATTACHMENTS.get(m) or {}).get("kind"))
            if model and socket:
                parts.append((model, socket))
        short = re.sub(r"[^a-z0-9]", "", tables.text(W[uid]["title"]).lower())
        key = f"{short}_{hashlib.sha1(json.dumps([VERSION, parts]).encode()).hexdigest()[:10]}"
        folder = os.path.join(paths.ASSETS, "weapons")
        file = os.path.join(folder, key + ".json")
        if not os.path.exists(file):
            self._ready()  # if it cannot be read, say so
            with self.lock:
                if not self.workers:  # assembling a weapon takes a second or two: apart, so as not to stop the pictures
                    self.workers = ProcessPoolExecutor(3)
                work = self.working.get(key) or self.working.setdefault(key, self.workers.submit(_assemble, parts, folder, key))
            try:
                work.result(90)
            finally:
                self.working.pop(key, None)
        paint = look["paint"] if look and not look["model"] else None
        return dict(gltf=f"/assets/weapons/{key}.gltf", key=key + ("_" + skin[-8:] if paint else ""), sockets=paths.load_json(file), paint=paint)
