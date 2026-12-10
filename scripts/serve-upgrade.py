#!/usr/bin/env python3
"""Serve only this repository's release files to the CI Android emulator."""

import argparse
import json
import shutil
import ssl
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("certificate")
    parser.add_argument("key")
    parser.add_argument("port_file", type=Path)
    parser.add_argument("repository")
    args = parser.parse_args()
    build = Path("build")
    manifest = json.loads((build / "update-manifest.json").read_text())
    releases = f"/{args.repository}/releases"
    tag = manifest["tag"]
    base = f"{releases}/download/{tag}"
    names = {asset["name"] for asset in manifest["apks"].values()}
    files = {f"{base}/{name}": build / name for name in names | {"update-manifest.json", "changelog.json"}}

    tls = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    tls.load_cert_chain(args.certificate, args.key)

    class ReleaseHandler(BaseHTTPRequestHandler):
        def do_GET(self):
            if self.path == f"{releases}/latest/download/update-manifest.json":
                self.send_response(302)
                self.send_header("Location", f"https://github.com{base}/update-manifest.json")
                self.end_headers()
                return
            file = files.get(self.path)
            if file is None:
                self.send_error(404)
                return
            with file.open("rb") as stream:
                self.send_response(200)
                self.send_header("Content-Length", str(file.stat().st_size))
                self.send_header("Content-Type", "application/json" if file.suffix == ".json"
                                 else "application/vnd.android.package-archive")
                self.end_headers()
                shutil.copyfileobj(stream, self.wfile)

    class ProxyHandler(BaseHTTPRequestHandler):
        def do_CONNECT(self):
            if self.path != "github.com:443":
                self.send_error(403)
                return
            self.send_response(200)
            self.end_headers()
            with tls.wrap_socket(self.connection, server_side=True) as connection:
                ReleaseHandler(connection, self.client_address, self.server)

    with ThreadingHTTPServer(("127.0.0.1", 0), ProxyHandler) as server:
        args.port_file.write_text(str(server.server_port))
        server.serve_forever()


if __name__ == "__main__":
    main()
