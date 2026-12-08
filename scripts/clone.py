"""Prepare the Telegram APK with a distinct ID for side-by-side installation."""

import hashlib
import re
import sys
import zlib
from pathlib import Path
from struct import pack_into, unpack_from
from zipfile import ZipFile

from check import PARALLEL_PACKAGE, TELEGRAM_PACKAGE

ORIGINAL = TELEGRAM_PACKAGE.encode()
PARALLEL = PARALLEL_PACKAGE.encode()
ORIGINAL_UTF16 = TELEGRAM_PACKAGE.encode("utf-16le")
PARALLEL_UTF16 = PARALLEL_PACKAGE.encode("utf-16le")


def patch_dex(data):
    # Preserve DEX string offsets. Rewrite ID and authority literals, keeping
    # descriptors and qualified Java class names in the Telegram namespace.
    if not re.match(rb"dex\n0[0-9]{2}\x00", data):
        raise ValueError("Unexpected DEX header")
    data = bytearray(data)
    count, strings_offset = unpack_from("<II", data, 56)
    def string_at(index):
        offset = unpack_from("<I", data, strings_offset + 4 * index)[0]
        while data[offset] & 0x80:
            offset += 1
        offset += 1
        return offset, bytes(data[offset:data.index(0, offset)])

    changed = []
    for index in range(count):
        offset, literal = string_at(index)
        if literal == ORIGINAL or re.fullmatch(re.escape(ORIGINAL) + rb"\.[a-z][a-z0-9_.-]*", literal):
            data[offset:offset + len(ORIGINAL)] = PARALLEL
            changed.append(index)

    if changed:
        # DEX string IDs are sorted. Refuse a future APK if the new ID would
        # require reordering indices used throughout its bytecode and metadata.
        for index in changed:
            _, value = string_at(index)
            if ((index and string_at(index - 1)[1] >= value)
                    or (index + 1 < count and string_at(index + 1)[1] <= value)):
                raise ValueError(f"Package change would reorder DEX strings at index {index}")
        data[12:32] = hashlib.sha1(data[32:]).digest()
        pack_into("<I", data, 8, zlib.adler32(data[12:]))
    return data, len(changed)


def clone(source, output):
    if len(ORIGINAL) != len(PARALLEL):
        raise ValueError("Clone IDs must have the same encoded length")
    renamed = 0
    with ZipFile(source) as apk, ZipFile(output, "w") as clone_apk:
        manifest = apk.read("AndroidManifest.xml")
        if ORIGINAL not in manifest and ORIGINAL_UTF16 not in manifest:
            raise ValueError("Original package absent from Android manifest")
        for entry in apk.infolist():
            name = entry.filename
            if re.fullmatch(r"META-INF/(?:MANIFEST\.MF|[^/]+\.(?:SF|RSA|DSA|EC))", name, re.I):
                continue
            data = apk.read(entry)
            if name in {"AndroidManifest.xml", "resources.arsc"}:
                data = data.replace(ORIGINAL, PARALLEL).replace(ORIGINAL_UTF16, PARALLEL_UTF16)
            elif re.fullmatch(r"classes\d*\.dex", name):
                data, changes = patch_dex(data)
                renamed += changes
            clone_apk.writestr(entry, data)
    if not renamed:
        raise ValueError("No matching Telegram package literals found in DEX")
    print(f"Renamed {renamed} DEX literals for {PARALLEL_PACKAGE}.")


if __name__ == "__main__":
    clone(Path(sys.argv[1]), Path(sys.argv[2]))
