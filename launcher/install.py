"""Prepares the game folder: checks, installs and restores. It only places 5 files there and keeps the original of those it replaces.
steps(folder) -> [{id, title, ok, text}]; install(folder, tell) leaves them all green.  py -m launcher.install [install [FOLDER] | restore]"""

import datetime
import filecmp
import importlib.util
import ipaddress
import os
import shutil
import subprocess
import sys
import time
import winreg

import paths
from launcher import build_client
from launcher.i18n import t

HIDDEN = 0x08000000
LAST_VERSION = "main_D6126914_"  # how version.txt begins
IMAGE_SIZE = 100e6  # the image of the game in memory is larger than this
REQUIREMENTS = dict(capstone="capstone", cryptography="cryptography", lz4="lz4", numpy="numpy", PIL="pillow", unicorn="unicorn", zstandard="zstandard")
WEB, MATCH, CLIENT = ((paths.state(x + "_cert.pem"), paths.state(x + "_key.pem")) for x in ("web", "server", "client"))
CLIENT_PASSWORD = b"1234"  # written in the game, which only opens the key of its own side with it
# our file, its place in the game folder, what is added to the name of the original
CHANGES = (
    (build_client.DLL, "upc_r2_loader64.dll", ".orig"),
    (MATCH[0], os.path.join("certs", "servercert.pem"), ".orig_xdl"),
    (MATCH[0], os.path.join("certs", "dev", "ssl_remote_cert.pem"), ".orig_dev"),
    # the game opens these two without looking whether they exist: without them it closes with code 3
    (CLIENT[0], os.path.join("certs", "clientcert.pem"), ".orig"),
    (CLIENT[1], os.path.join("certs", "clientkey.pem"), ".orig"),
)
# what is built from the player's own copy: (module, file that shows it has been done, text while it works)
TABLES_VERSION = 2  # raise it when gamefiles/ writes something different: those of the previous version are made again
TABLES_FILE = "tables_version.json"
TABLES = (
    ("gamefiles.services", "services.json", "install.reading_tables"),
    ("gamefiles.build_data", "texts.json", "install.reading_tables"),
    ("gamefiles.messages", "entry_messages.json", "install.reading_messages"),
    ("gamefiles.nav", os.path.join("nav", "himalaya.json.gz"), "install.reading_maps"),
)


class Failure(Exception):
    def __init__(self, key, **values):
        super().__init__(t(key, **values))


# --- the game folder
def is_game(folder):
    """the last version: the addresses this project uses are those of that one"""
    if not folder or not os.path.isfile(os.path.join(folder, paths.ARCHIVE_INDEX)) or not paths.program(folder):
        return False
    try:
        with open(os.path.join(folder, "version.txt")) as f:
            return f.read().startswith(LAST_VERSION)
    except (OSError, ValueError):
        return False


def _folders(folder):
    try:
        return [e.path for e in os.scandir(folder) if e.is_dir()][:200]
    except OSError:
        return []


def search(folder):
    """the folder of the game inside that one (or two levels below), or None"""
    first = _folders(folder)
    second = [y for x in first[:60] for y in _folders(x)]
    return next((os.path.normpath(x) for x in [folder, *first, *second] if is_game(x)), None)


def _installed():
    """the folders of the programs Windows knows about"""
    root = winreg.HKEY_LOCAL_MACHINE
    for place in (r"SOFTWARE\WOW6432Node\Microsoft\Windows\CurrentVersion\Uninstall", r"SOFTWARE\Microsoft\Windows\CurrentVersion\Uninstall"):
        try:
            with winreg.OpenKey(root, place) as programs:
                names = [winreg.EnumKey(programs, i) for i in range(winreg.QueryInfoKey(programs)[0])]
        except OSError:
            continue
        for name in names:
            try:
                with winreg.OpenKey(root, place + "\\" + name) as program:
                    yield str(winreg.QueryValueEx(program, "InstallLocation")[0]).strip('"')
            except OSError:
                pass


def locate():
    """where it usually is: the one already chosen, the installed programs, next to this project and the first folders of each drive"""
    known = next(filter(is_game, [paths.game(), *_installed()]), None)
    places = [os.path.join(paths.ROOT, ".."), paths.ROOT, *(f"{drive}:\\{x}" for drive in "CDEFGH" for x in ("Games", ""))]
    return os.path.normpath(known) if known else next(filter(None, map(search, places)), None)


def game_open():
    name = os.path.basename(paths.program() or "")
    r = subprocess.run(["tasklist", "/FI", "IMAGENAME eq " + name, "/NH", "/FO", "CSV"], capture_output=True, text=True, errors="replace", creationflags=HIDDEN)
    return bool(name) and name in r.stdout


# --- components of Python
def missing():
    return [package for module, package in REQUIREMENTS.items() if importlib.util.find_spec(module) is None]


def install_components(tell):
    wanted = missing()
    if not wanted:
        return
    tell(t("install.components", names=", ".join(wanted)))
    with open(os.path.join(paths.ROOT, "requirements.txt")) as f:
        tested = [line.strip() for line in f if line.split("==")[0] in wanted]  # with the version this project was tested with
    command = [sys.executable.replace("pythonw", "python"), "-m", "pip", "install", "--disable-pip-version-check", "--only-binary=:all:", *tested]
    r = subprocess.run(command, capture_output=True, text=True, errors="replace", creationflags=HIDDEN)
    importlib.invalidate_caches()
    if missing():
        raise Failure("install.components_failed", why=(r.stderr.strip().split("\n") or [""])[-1][:200])


# --- certificates
def valid_pair(certificate, key, password=None):
    """the certificate goes with that key and has not expired"""
    from cryptography import x509
    from cryptography.hazmat.primitives import serialization

    try:
        with open(certificate, "rb") as f:
            c = x509.load_pem_x509_certificate(f.read())
        with open(key, "rb") as f:
            k = serialization.load_pem_private_key(f.read(), password)
    except (OSError, ValueError, TypeError):
        return False
    soon = datetime.datetime.now(datetime.timezone.utc) + datetime.timedelta(days=2)
    return c.public_key() == k.public_key() and c.not_valid_after_utc > soon


def certificates_ok():
    return valid_pair(*WEB) and valid_pair(*MATCH) and valid_pair(*CLIENT, CLIENT_PASSWORD)


def make_certificates():
    """three pairs for this computer, signed by themselves: the keys never leave it. The one of the web services has to wait until the game has been read"""
    from cryptography import x509
    from cryptography.hazmat.primitives import hashes, serialization
    from cryptography.hazmat.primitives.asymmetric import ec, rsa
    from cryptography.x509.oid import NameOID

    names = lambda *all_: [x509.DNSName(x) for x in all_]
    # the game asks for its services by these names; they lead to this computer only inside the game
    services = paths.load_json(paths.data("services.json"))
    web = services and names(*("*." + domain for domain in services["domains"]), services["web"])
    match = [*names("localhost"), x509.IPAddress(ipaddress.ip_address("127.0.0.1"))]
    now = datetime.datetime.now(datetime.timezone.utc)
    for pair, title, alternatives, new_key, password in (
        (WEB, "Former Rebel local web", web, lambda: rsa.generate_private_key(65537, 2048), None),
        (MATCH, "Former Rebel local match", match, lambda: ec.generate_private_key(ec.SECP256R1()), None),
        (CLIENT, "Former Rebel local game", names("localhost"), lambda: ec.generate_private_key(ec.SECP256R1()), CLIENT_PASSWORD),
    ):
        if not alternatives or valid_pair(*pair, password):
            continue
        key, name = new_key(), x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, title)])
        certificate = (
            x509.CertificateBuilder()
            .subject_name(name)
            .issuer_name(name)
            .public_key(key.public_key())
            .serial_number(x509.random_serial_number())
            .not_valid_before(now - datetime.timedelta(days=1))
            .not_valid_after(now + datetime.timedelta(days=3650))
            .add_extension(x509.SubjectAlternativeName(alternatives), False)
            .sign(key, hashes.SHA256())
        )
        with open(pair[1], "wb") as f:
            if password:
                form, lock = serialization.PrivateFormat.PKCS8, serialization.BestAvailableEncryption(password)
            else:
                form, lock = serialization.PrivateFormat.TraditionalOpenSSL, serialization.NoEncryption()
            f.write(key.private_bytes(serialization.Encoding.PEM, form, lock))
        with open(pair[0], "wb") as f:
            f.write(certificate.public_bytes(serialization.Encoding.PEM))


# --- the files in the game folder
def _same(a, b):
    try:
        return filecmp.cmp(a, b, False)
    except OSError:
        return False


def files_placed(folder):
    return all(_same(ours, os.path.join(folder, place)) for ours, place, _ in CHANGES)


def place_files(folder):
    if game_open():
        raise Failure("install.game_open")
    for ours, place, suffix in CHANGES:
        target = os.path.join(folder, place)
        if _same(ours, target):
            continue
        try:
            os.makedirs(os.path.dirname(target), exist_ok=True)
            if os.path.exists(target) and not os.path.exists(target + suffix):
                shutil.copy2(target, target + suffix)
            shutil.copyfile(ours, target)
        except PermissionError:
            raise Failure("install.no_permission")


def restore(folder):
    """the originals go back; how many. Those that did not exist before are removed"""
    if game_open():
        raise Failure("install.game_open")
    back = 0
    for ours, place, suffix in CHANGES:
        target = os.path.join(folder, place)
        if os.path.exists(target + suffix):
            shutil.copyfile(target + suffix, target)
            back += 1
        elif _same(ours, target):
            os.remove(target)
    return back


# --- what is read from the player's own copy
def read_image(folder, tell, most=240):
    """opens the game once: the DLL writes the program as it is in memory. It is closed as soon as that file is complete"""
    source = os.path.join(folder, "unpacked_module.bin")
    size = lambda: os.path.getsize(source) if os.path.exists(source) else -1
    if size() < IMAGE_SIZE:
        if game_open():
            raise Failure("install.game_open")
        tell(t("install.reading_program"))
        command = [paths.program(folder), "-sdfonly", "-uplay_launcher", "-startgame"]
        game, start, before = subprocess.Popen(command, cwd=folder, env=os.environ | {"FR_DUMP": "1"}), time.time(), -1
        try:
            while True:
                time.sleep(1.5)
                now = size()
                if now > IMAGE_SIZE and now == before:
                    break
                before = now
                if game.poll() is not None and now < IMAGE_SIZE:
                    raise Failure("install.closed_early")
                if time.time() - start > most:
                    raise Failure("install.too_slow")
        finally:
            subprocess.run(["taskkill", "/PID", str(game.pid), "/T", "/F"], capture_output=True, creationflags=HIDDEN)
            time.sleep(1.5)
    os.makedirs(paths.DATA, exist_ok=True)
    shutil.move(source, paths.IMAGE)


def tables_ok():
    return paths.load_json(paths.data(TABLES_FILE), 1) == TABLES_VERSION and all(os.path.exists(paths.data(file)) for _, file, _ in TABLES)


def build_tables(tell):
    if paths.load_json(paths.data(TABLES_FILE), 1) != TABLES_VERSION:
        for _, file, _ in TABLES:
            if os.path.exists(paths.data(file)):
                os.remove(paths.data(file))
        paths.save_json(paths.data(TABLES_FILE), TABLES_VERSION)
    for module, file, text in TABLES:
        if os.path.exists(paths.data(file)):
            continue
        tell(t(text))
        command = [sys.executable.replace("pythonw", "python"), "-m", module]
        r = subprocess.run(command, cwd=paths.ROOT, capture_output=True, text=True, errors="replace", creationflags=HIDDEN)
        if r.returncode or not os.path.exists(paths.data(file)):
            raise Failure("install.reading_failed", why=(r.stderr.strip().split("\n") or [""])[-1][:200])


# --- all together
def steps(folder=None):
    folder = folder or paths.game()
    found, wanted, dll, read = is_game(folder), missing(), build_client.up_to_date(), os.path.exists(paths.IMAGE) and tables_ok()
    certificates = not wanted and certificates_ok()
    placed = found and dll and certificates and files_placed(folder)
    version = "%d.%d" % sys.version_info[:2]

    def step(name, ok, done, pending):
        return dict(id=name, title=t(f"step.{name}"), ok=bool(ok), text=done if ok else pending)

    return [
        step("game", found, folder, t("step.game.pending")),
        step("components", not wanted, t("step.components.done", version=version, n=len(REQUIREMENTS)), t("step.components.pending", names=", ".join(wanted))),
        step("client", dll, t("step.client.done"), t("step.client.pending")),
        step("certificates", certificates, t("step.certificates.done"), t("step.certificates.pending")),
        step("files", placed, t("step.files.done"), t("step.files.pending")),
        step("reading", read, t("step.reading.done"), t("step.reading.pending")),
    ]


def ready(listed=None):
    return all(x["ok"] for x in (listed or steps()))


def install(folder, tell=lambda text: None):
    folder = search(folder)
    if not folder:
        raise Failure("install.not_the_game")
    paths.set_game(folder)
    install_components(tell)
    if not (valid_pair(*MATCH) and valid_pair(*CLIENT, CLIENT_PASSWORD)):
        tell(t("install.certificates"))
        make_certificates()
    try:
        build_client.build(tell)
    except RuntimeError as e:
        raise Failure(str(e))
    if not files_placed(folder):
        tell(t("install.copying"))
        place_files(folder)
    if not os.path.exists(paths.IMAGE):
        read_image(folder, tell)
    build_tables(tell)
    make_certificates()
    tell(t("install.done"))
    return folder


if __name__ == "__main__":
    if "install" in sys.argv:
        print(install(sys.argv[-1] if os.path.isdir(sys.argv[-1]) else locate() or paths.game(), print))
    if "restore" in sys.argv:
        print(t("install.restored", n=restore(paths.game())))
    for x in steps():
        print("OK" if x["ok"] else "--", x["title"], "·", x["text"])
