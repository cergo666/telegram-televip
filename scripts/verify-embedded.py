"""Verify the stored inputs in the signed LSPatch wrapper."""

import sys
from hashlib import file_digest, sha256
from pathlib import Path
from zipfile import ZipFile

from wrapped_apk import original_chunks

output = Path(sys.argv[1])
with ZipFile(output) as apk:
    with apk.open("assets/lspatch/modules/com.magiii.televipnext.apk") as embedded, \
            Path("build/TeleVip.apk").open("rb") as module:
        if file_digest(embedded, "sha256").digest() != file_digest(module, "sha256").digest():
            raise SystemExit("Unexpected TeleVip APK")

digest = sha256()
for chunk in original_chunks(output):
    digest.update(chunk)
with Path(sys.argv[2]).open("rb") as source:
    if digest.digest() != file_digest(source, "sha256").digest():
        raise SystemExit("Unexpected original Telegram APK")
print("Verified both embedded APKs.")
