"""The game module as captured on this computer by the installer: offset in the file == address relative to the module base."""

import functools
import struct

import paths


def base():
    """Address the module had when it was captured. It changes on every computer."""
    with open(paths.IMAGE, "rb") as f:
        head = f.read(4096)
    return struct.unpack_from("<Q", head, struct.unpack_from("<I", head, 60)[0] + 48)[0]


def u64(address):
    with open(paths.IMAGE, "rb") as f:
        f.seek(address)
        return struct.unpack("<Q", f.read(8))[0]


@functools.lru_cache(1)
def archive_key():
    """(key, iv) of the archive blocks, worked out from the captured module. Never stored nor printed."""
    mask = u64(0x2EB7E22 + 0x3A8FC8E)
    key = ((0x2EB7E32, 0x485F65E), (0x2EB7E40, 0x485F658), (0x2EB7E4E, 0x485F652), (0x2EB7E5C, 0x485F64C))
    iv = ((0x2EB7EB0, 0x485F5C8), (0x2EB7EBE, 0x485F5C2))

    def join(pairs):
        return b"".join(struct.pack("<Q", mask ^ u64(a + d)) for a, d in pairs)

    return join(key)[:24], join(iv)
