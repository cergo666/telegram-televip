"""Read the Telegram APK stored inside an LSPatch wrapper."""

from pathlib import Path
from struct import unpack
from zipfile import ZIP_STORED, ZipFile


def original_chunks(wrapper):
    asset = "assets/lspatch/origin.apk"
    wrapper = Path(wrapper)
    with ZipFile(wrapper) as apk, wrapper.open("rb") as raw:
        entry = apk.getinfo(asset)
        size = entry.file_size
        if entry.compress_type != ZIP_STORED or entry.compress_size != size:
            raise ValueError(f"Unexpected compression for {asset}")

        # The wrapper links to entries in this nested ZIP. Read just its stored payload.
        raw.seek(entry.header_offset)
        header = raw.read(30)
        if header[:4] != b"PK\x03\x04":
            raise ValueError(f"Invalid local header for {asset}")
        name_size, extra_size = unpack("<HH", header[26:30])
        if raw.read(name_size) != asset.encode():
            raise ValueError(f"Unexpected local entry name for {asset}")
        raw.seek(extra_size, 1)
        if raw.tell() + size > wrapper.stat().st_size:
            raise ValueError(f"Truncated {asset}")

        while size:
            chunk = raw.read(min(size, 1024 * 1024))
            if not chunk:
                raise ValueError(f"Truncated {asset}")
            size -= len(chunk)
            yield chunk
