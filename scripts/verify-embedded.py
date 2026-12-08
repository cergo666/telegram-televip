"""Check that the wrapper contains the intended Telegram and TeleVip files."""

from hashlib import file_digest
from pathlib import Path
from zipfile import ZipFile

with ZipFile("build/telegram-televip.apk") as apk:
    for asset, path in {
        "assets/lspatch/origin.apk": "Telegram.apk",
        "assets/lspatch/modules/com.magiii.televipnext.apk": "TeleVip.apk",
    }.items():
        with apk.open(asset) as embedded, Path("build", path).open("rb") as source:
            if file_digest(embedded, "sha256").digest() != file_digest(source, "sha256").digest():
                raise SystemExit(f"Unexpected {asset}")
    print("Verified both embedded APKs.")
