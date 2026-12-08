"""Verify the stored inputs in the signed LSPatch wrapper."""

from hashlib import file_digest, sha256
from pathlib import Path
from struct import unpack
from zipfile import ZIP_STORED, ZipFile

output = Path("build/telegram-televip.apk")
with ZipFile(output) as apk, output.open("rb") as raw:
    with apk.open("assets/lspatch/modules/com.magiii.televipnext.apk") as embedded, \
            Path("build/TeleVip.apk").open("rb") as module:
        if file_digest(embedded, "sha256").digest() != file_digest(module, "sha256").digest():
            raise SystemExit("Unexpected TeleVip APK")

    asset = "assets/lspatch/origin.apk"
    source = Path("build/Telegram.apk")
    entry = apk.getinfo(asset)
    size = source.stat().st_size
    if entry.compress_type != ZIP_STORED or entry.compress_size != size or entry.file_size != size:
        raise SystemExit(f"Unexpected size or compression for {asset}")

    # LSPatch links entries from the nested original APK to save space.
    # Read the expected stored payload directly rather than extracting the ZIP.
    raw.seek(entry.header_offset)
    header = raw.read(30)
    if header[:4] != b"PK\x03\x04":
        raise SystemExit(f"Invalid local header for {asset}")
    name_size, extra_size = unpack("<HH", header[26:30])
    if raw.read(name_size) != asset.encode():
        raise SystemExit(f"Unexpected local entry name for {asset}")
    raw.seek(extra_size, 1)
    if raw.tell() + size > output.stat().st_size:
        raise SystemExit(f"Truncated {asset}")

    digest = sha256()
    remaining = size
    while remaining:
        chunk = raw.read(min(remaining, 1024 * 1024))
        if not chunk:
            raise SystemExit(f"Truncated {asset}")
        digest.update(chunk)
        remaining -= len(chunk)
    with source.open("rb") as stream:
        if digest.digest() != file_digest(stream, "sha256").digest():
            raise SystemExit(f"Unexpected payload for {asset}")
    print("Verified both embedded APKs.")
