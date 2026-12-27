"""launcher/install: the certificates are made and work, every file the game opens without looking is placed, and uninstalling leaves the folder as it was."""

import os
import ssl
import tempfile

import paths
from launcher import install

# the game closes when one of these is missing
OPENED_BLINDLY = {"certs/servercert.pem", "certs/clientcert.pem", "certs/clientkey.pem"}
assert OPENED_BLINDLY <= {place.replace(os.sep, "/") for _, place, _ in install.CHANGES}


def contents(folder):
    found = {}
    for place, _, names in os.walk(folder):
        for name in names:
            with open(os.path.join(place, name), "rb") as f:
                found[os.path.relpath(os.path.join(place, name), folder)] = f.read()
    return found


with tempfile.TemporaryDirectory() as made, tempfile.TemporaryDirectory() as game:
    here = lambda f: os.path.join(made, os.path.basename(f))
    install.CHANGES = tuple((here(ours), place, suffix) for ours, place, suffix in install.CHANGES)
    install.WEB, install.MATCH, install.CLIENT = (tuple(map(here, pair)) for pair in (install.WEB, install.MATCH, install.CLIENT))
    install.game_open = lambda: False
    paths.load_json, load = lambda *a: dict(domains=["example.com"], web="web.example.com"), paths.load_json
    install.make_certificates()
    paths.load_json = load
    assert install.certificates_ok()
    # the same check the game does: the certificate and the key, opened with its password, go together
    ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT).load_cert_chain(*install.CLIENT, password="1234")
    with open(install.CLIENT[1]) as f:
        assert "ENCRYPTED" in f.readline()

    with open(here("upc_r2_loader64.dll"), "wb") as f:
        f.write(b"ours")
    os.makedirs(os.path.join(game, "certs", "dev"))
    for place in ("upc_r2_loader64.dll", os.path.join("certs", "dev", "ssl_remote_cert.pem")):
        with open(os.path.join(game, place), "wb") as f:
            f.write(b"original")
    before = contents(game)
    install.place_files(game)
    install.place_files(game)  # twice: the originals are not lost
    assert install.files_placed(game)
    assert install.restore(game) == 2
    after = contents(game)
    assert {k: after[k] for k in before} == before
    assert not {k for k in after.keys() - before.keys() if ".orig" not in k}, after.keys()

# a copy of the game without some of its files, or with one cut short: the game draws things without textures and does not say why
from gamefiles import archive

with tempfile.TemporaryDirectory() as folder:
    archive.SIZES, archive._folder = os.path.join(folder, "packages.json"), lambda: folder
    assert archive.incomplete() == [] and install.lacking() == ""  # nothing noted down yet
    paths.save_json(archive.SIZES, {1: 10, 20: 5, 300: 7})
    for name, size in (("sdf-A-0001.sdfdata", 10), ("sdf-B-0020.sdfdata", 4), ("something.txt", 9)):
        with open(os.path.join(folder, name), "wb") as f:
            f.write(bytes(size))
    assert archive.incomplete() == [20, 300]
    assert "0020, 0300" in install.lacking()
    archive._folder = lambda: os.path.join(folder, "nowhere")
    assert install.lacking() == ""
