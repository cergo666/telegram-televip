#!/usr/bin/env python3
"""Drive the updater and Android installer on the CI emulator."""

import re
import subprocess
import sys
import time
from xml.etree import ElementTree


def adb(*args):
    return subprocess.check_output(["adb", *args], text=True, timeout=15)


def version(package):
    return re.search(r"\bversionCode=(\d+) ", adb("shell", "dumpsys", "package", package))[1]


def tap(node):
    x1, y1, x2, y2 = map(int, re.findall(r"\d+", node.attrib["bounds"]))
    adb("shell", "input", "tap", str((x1 + x2) // 2), str((y1 + y2) // 2))


def main(package, expected):
    screen = "/data/local/tmp/televip-update.xml"
    deadline = time.monotonic() + 150
    started = False
    confirmed = False
    labels = {}
    while time.monotonic() < deadline:
        if version(package) == expected:
            if not (started and confirmed):
                raise SystemExit(f"{package}: installation was not driven through the updater UI")
            print(f"{package}: in-app update installed build {expected}")
            return
        try:
            adb("shell", "uiautomator", "dump", screen)
            nodes = ElementTree.fromstring(adb("exec-out", "cat", screen)).iter("node")
            labels = {node.get("text", "").casefold(): node for node in nodes if node.get("text")}
        except (ElementTree.ParseError, subprocess.SubprocessError):
            continue
        if not started and "download and install" in labels:
            tap(labels["download and install"])
            started = True
        elif started and "update" in labels and labels["update"].get("package") in {
            "com.android.packageinstaller", "com.google.android.packageinstaller",
            "com.android.permissioncontroller", "com.google.android.permissioncontroller",
        }:
            tap(labels["update"])
            confirmed = True
        time.sleep(1)
    raise SystemExit(f"{package}: updater did not install build {expected}. Last screen: {list(labels)}")


if __name__ == "__main__":
    main(*sys.argv[1:])
