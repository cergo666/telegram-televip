#!/usr/bin/env python3
"""Compare Telegram Web and the latest stable TeleVip Next release."""

import json
import os
import re
import subprocess
from pathlib import Path

TELEGRAM_URL = "https://telegram.org/dl/android/apk"
TELEGRAM_PACKAGE = "org.telegram.messenger.web"
TELEGRAM_CERT = "49c1522548ebacd46ce322b6fd47f6092bb745d0f88082145caf35e14dcc38e1"
MODULE_REPO = "doandat943/TeleVip-Next-LSPosed"


def run(*args):
    return subprocess.check_output(args, text=True).strip()


def latest(repo, *, allow_missing=False):
    result = subprocess.run(
        ["gh", "api", f"repos/{repo}/releases/latest"],
        capture_output=True, text=True,
    )
    if result.returncode:
        if allow_missing and "HTTP 404" in result.stderr:
            return None
        raise RuntimeError(result.stderr.strip())
    return json.loads(result.stdout)


def published_build(repo):
    release = latest(repo, allow_missing=True)
    if release is None:
        return None

    for name in ("telegram-televip.apk", "build-info.json"):
        if not any(asset["name"] == name for asset in release["assets"]):
            raise RuntimeError(f"Latest release is missing {name}")

    data = json.loads(run(
        "gh", "release", "download", release["tag_name"], "--repo", repo,
        "--pattern", "build-info.json", "--output", "-",
    ))
    if release["tag_name"] != f"build-{data['version_code']}":
        raise RuntimeError("Published tag and versionCode differ")
    return data


def write_output(needed):
    if output := os.environ.get("GITHUB_OUTPUT"):
        with open(output, "a") as stream:
            print(f"needed={str(needed).lower()}", file=stream)


def main():
    directory = Path("build")
    directory.mkdir(exist_ok=True)
    (directory / "build-info.json").unlink(missing_ok=True)
    repo = os.environ.get("GITHUB_REPOSITORY", "cergo666/telegram-televip")
    previous = published_build(repo)
    module = latest(MODULE_REPO)
    module_tag = module["tag_name"]
    if not re.fullmatch(r"v?[0-9]+(?:\.[0-9]+)+", module_tag):
        raise RuntimeError(f"Unexpected TeleVip tag: {module_tag!r}")

    curl = ("curl", "--silent", "--show-error", "--fail", "--location",
            "--retry", "3", "--max-time", "180", "--write-out", "%header{etag}")
    try:
        etag = run(*curl, "--head", "--output", os.devnull, TELEGRAM_URL)
    except subprocess.CalledProcessError:
        print("Telegram HEAD failed. Checking the APK directly.")
        etag = ""
    if (previous and etag and etag == previous["telegram_etag"]
            and module_tag == previous["module_tag"]):
        print(f"Unchanged CDN ETag and TeleVip {module_tag}.")
        write_output(False)
        return

    apk = directory / "Telegram.apk"
    etag = run(*curl, "--output", str(apk), TELEGRAM_URL)
    tools = Path(os.environ["ANDROID_HOME"]) / "build-tools/36.0.0"
    certificates = run(str(tools / "apksigner"), "verify", "--print-certs", str(apk))
    signers = re.findall(r"^Signer #[0-9]+ certificate SHA-256 digest: (\w+)$",
                         certificates, re.MULTILINE)
    if signers != [TELEGRAM_CERT]:
        raise RuntimeError("Unexpected Telegram signing certificate")

    package_line = run(str(tools / "aapt"), "dump", "badging", str(apk)).splitlines()[0]
    package = dict(re.findall(r"(\w+)='([^']*)'", package_line))
    if (package["name"] != TELEGRAM_PACKAGE
            or not re.fullmatch(r"[0-9]+(?:\.[0-9]+)+", package["versionName"])):
        raise RuntimeError(f"Unexpected Telegram APK: {package_line}")

    telegram_version = package["versionName"]
    telegram_code = int(package["versionCode"])
    if previous and (telegram_version, telegram_code, module_tag) == (
            previous["telegram_version"], previous["telegram_code"], previous["module_tag"]):
        print("Telegram manifest and TeleVip release are unchanged.")
        write_output(False)
        return

    version_code = max(telegram_code, previous["version_code"] if previous else 0) + 1
    data = {
        "telegram_version": telegram_version,
        "telegram_code": telegram_code,
        "telegram_etag": etag,
        "module_tag": module_tag,
        "version_code": version_code,
    }
    (directory / "build-info.json").write_text(json.dumps(data, indent=2) + "\n")
    print(f"Building Telegram {telegram_version} ({telegram_code}) + TeleVip {module_tag}"
          f" as build-{version_code}.")
    write_output(True)


if __name__ == "__main__":
    main()
