#!/usr/bin/env python3
"""Compare Telegram Web and the latest stable TeleVip Next release."""

import base64
import json
import os
import re
import subprocess
from pathlib import Path
from tempfile import TemporaryDirectory

from wrapped_apk import original_chunks

TELEGRAM_URL = "https://telegram.org/dl/android/apk"
TELEGRAM_PACKAGE = "org.telegram.messenger.web"
PARALLEL_PACKAGE = "org.telegram.messenger.tvp"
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

    names = {asset["name"] for asset in release["assets"]}
    if "build-info.json" not in names:
        raise RuntimeError("Latest release is missing build-info.json")
    data = json.loads(run(
        "gh", "release", "download", release["tag_name"], "--repo", repo,
        "--pattern", "build-info.json", "--output", "-",
    ))
    if release["tag_name"] != f"build-{data['version_code']}":
        raise RuntimeError("Published tag and versionCode differ")
    expected_apks = set(data.get("apks", {}).values())
    if not any(name.endswith(".apk") for name in names) or expected_apks - names:
        raise RuntimeError("Latest release is missing a declared APK")
    return data


def highest_published_build_code(repo):
    tags = run("gh", "api", "--paginate", f"repos/{repo}/releases?per_page=100",
               "--jq", ".[] | select(.draft == false) | .tag_name")
    return max((int(match[1]) for tag in tags.splitlines()
                if (match := re.fullmatch(r"build-([0-9]+)", tag))), default=0)


def max_tested_web_version(tag):
    root = "app/src/main/java/com/magiii/televipnext"
    for relative in ("telegram/clients/ClientManager.java", "Clients/ClientManager.java"):
        result = subprocess.run(
            ["gh", "api", f"repos/{MODULE_REPO}/contents/{root}/{relative}",
             "--method", "GET", "-f", f"ref={tag}"],
            capture_output=True, text=True,
        )
        if result.returncode == 0:
            source = base64.b64decode(json.loads(result.stdout)["content"]).decode()
            break
        if "HTTP 404" not in result.stderr:
            raise RuntimeError(result.stderr.strip())
    else:
        raise RuntimeError(f"No supported-client registry found for TeleVip {tag}")
    match = re.search(r'TelegramWeb\("org\.telegram\.messenger\.web"[^\n]*,\s*"([0-9.]+)"\)', source)
    return match[1] if match else None


def version_tuple(version):
    return tuple(int(part) for part in version.split("."))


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
    client_changed = os.environ.get("REBUILD_CLIENT") == "true"
    overwrite = os.environ.get("OVERWRITE_CURRENT") == "true"
    if overwrite:
        if client_changed or not previous or TELEGRAM_PACKAGE not in previous.get("apks", {}):
            raise RuntimeError("Overwrite requires the current published build and is exclusive with rebuild_client")
        module_tag = previous["module_tag"]
    else:
        module_tag = latest(MODULE_REPO)["tag_name"]
    first_parallel = bool(previous and PARALLEL_PACKAGE not in previous.get("apks", {}))
    if not re.fullmatch(r"v?[0-9]+(?:\.[0-9]+)+", module_tag):
        raise RuntimeError(f"Unexpected TeleVip tag: {module_tag!r}")

    if previous and not overwrite and os.environ.get("PREVIEW_BUILD") != "true":
        previous_tag = previous["module_tag"]
        major_upgrade = version_tuple(module_tag.lstrip("v"))[0] > version_tuple(previous_tag.lstrip("v"))[0]
        held_for_testing = module_tag == os.environ.get("PREVIEW_ONLY_MODULE_TAG") and module_tag != previous_tag
        if major_upgrade or held_for_testing:
            print(f"TeleVip {module_tag} requires a manually approved prerelease before stable publication.")
            write_output(False)
            return

    curl = ("curl", "--silent", "--show-error", "--fail", "--location",
            "--retry", "3", "--max-time", "180", "--write-out", "%header{etag}")
    try:
        etag = previous["telegram_etag"] if overwrite else run(
            *curl, "--head", "--output", os.devnull, TELEGRAM_URL)
    except subprocess.CalledProcessError:
        print("Telegram HEAD failed. Checking the APK directly.")
        etag = ""
    if (previous and not overwrite and not first_parallel and not client_changed and etag and etag == previous["telegram_etag"]
            and module_tag == previous["module_tag"]):
        print(f"Unchanged CDN ETag and TeleVip {module_tag}.")
        write_output(False)
        return

    apk = directory / "Telegram.apk"
    if overwrite:
        with TemporaryDirectory() as work:
            wrapper = Path(work) / "published.apk"
            run("gh", "release", "download", f"build-{previous['version_code']}",
                "--repo", repo, "--pattern", previous["apks"][TELEGRAM_PACKAGE],
                "--output", str(wrapper))
            with apk.open("wb") as stream:
                for chunk in original_chunks(wrapper):
                    stream.write(chunk)
    else:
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
    telegram_changed = previous is None or (telegram_version, telegram_code) != (
        previous["telegram_version"], previous["telegram_code"])
    module_changed = previous is None or module_tag != previous["module_tag"]
    if overwrite:
        if telegram_changed:
            raise RuntimeError("Telegram in the published APK does not match the release metadata")
        previous["apks"][PARALLEL_PACKAGE] = (
            previous["apks"][PARALLEL_PACKAGE].replace("-parallel.apk", "-clone.apk"))
        (directory / "build-info.json").write_text(json.dumps(previous, indent=2) + "\n")
        print(f"Overwriting build-{previous['version_code']} with the same Telegram and TeleVip versions.")
        write_output(True)
        return
    if not (telegram_changed or module_changed or first_parallel or client_changed):
        print("Telegram manifest and TeleVip release are unchanged.")
        write_output(False)
        return

    supported = max_tested_web_version(module_tag)
    if not supported or version_tuple(telegram_version) > version_tuple(supported):
        print(f"Waiting for a TeleVip release verified with Telegram Web {telegram_version}. "
              f"TeleVip {module_tag} reports support through {supported or 'an unknown version'}.")
        write_output(False)
        return

    version_code = max(telegram_code, highest_published_build_code(repo)) + 1
    filename = f"Telegram-{telegram_version}-TeleVip-{module_tag.removeprefix('v')}-build-{version_code}"
    data = {
        "telegram_version": telegram_version,
        "telegram_code": telegram_code,
        "telegram_etag": etag,
        "module_tag": module_tag,
        "telegram_changed": telegram_changed,
        "module_changed": module_changed,
        "first_parallel": first_parallel,
        "first_release": previous is None,
        "client_changed": client_changed,
        "module_tested_web_version": supported,
        "apks": {
            TELEGRAM_PACKAGE: f"{filename}-web.apk",
            PARALLEL_PACKAGE: f"{filename}-clone.apk",
        },
        "version_code": version_code,
    }
    (directory / "build-info.json").write_text(json.dumps(data, indent=2) + "\n")
    print(f"Building Telegram {telegram_version} ({telegram_code}) + TeleVip {module_tag}"
          f" as build-{version_code}.")
    write_output(True)


if __name__ == "__main__":
    main()
