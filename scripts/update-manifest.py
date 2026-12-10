#!/usr/bin/env python3
"""Describe signed APKs for the built-in updater."""

import json
from pathlib import Path

directory = Path("build")
info = json.loads((directory / "build-info.json").read_text())
checksums = {
    name: digest
    for digest, name in (line.split() for line in (directory / "SHA256SUMS").read_text().splitlines())
}
manifest = {
    "tag": f"build-{info['version_code']}",
    "apks": {
        package: {"name": name, "sha256": checksums[name], "size": (directory / name).stat().st_size}
        for package, name in info["apks"].items()
    },
}
(directory / "update-manifest.json").write_text(json.dumps(manifest, indent=2) + "\n")
