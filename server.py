#!/usr/bin/env python3
"""Zero-dependency local HTTP server for the Nano Banana 3 Multiplane Parallax Showcase.

Serves static assets from this directory and exposes GET /api/packs scanning
assets/*/manifest.json so newly sliced HD packs appear automatically, sorted
with dramatic live packs ahead of the offline demo fixture.
"""

from __future__ import annotations

import json
import os
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent
ASSETS_DIR = BASE_DIR / "assets"
SOURCE_META_PATH = ASSETS_DIR / "source" / "source_meta.json"


def read_json(path: Path) -> dict | None:
    if not path.exists():
        return None
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        return data if isinstance(data, dict) else None
    except (OSError, json.JSONDecodeError):
        return None


def pick_thumbnail(folder_path: Path, manifest: dict) -> str:
    folder_name = folder_path.name
    for name in ("stacked_check.png", manifest.get("originalFile") or "", "original.jpg", "original.svg"):
        if name and (folder_path / name).exists():
            return f"/assets/{folder_name}/{name}"
    layers = manifest.get("layers") or []
    if layers and layers[0].get("file"):
        return f"/assets/{folder_name}/{layers[0]['file']}"
    return ""


def pack_sort_key(pack: dict) -> tuple[int, str]:
    pid = pack.get("packId", "")
    is_live = pack.get("mode") == "nb3_live"
    if is_live and pid.startswith("scene_"):
        return (0, pid)
    if is_live:
        return (1, pid)
    return (2, pid)


def collect_packs() -> dict:
    packs = []
    if ASSETS_DIR.exists():
        for manifest_path in sorted(ASSETS_DIR.glob("*/manifest.json")):
            manifest = read_json(manifest_path)
            if not manifest:
                continue
            folder_path = manifest_path.parent
            manifest_copy = dict(manifest)
            manifest_copy["baseUrl"] = f"/assets/{folder_path.name}"
            manifest_copy["thumbUrl"] = pick_thumbnail(folder_path, manifest)
            packs.append(manifest_copy)

    packs.sort(key=pack_sort_key)
    default_id = packs[0]["packId"] if packs else None
    source_meta = read_json(SOURCE_META_PATH)
    return {
        "packs": packs,
        "activeDefault": default_id,
        "sourceMeta": source_meta,
    }


class ParallaxHandler(SimpleHTTPRequestHandler):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, directory=str(BASE_DIR), **kwargs)

    def end_headers(self):
        self.send_header("Cache-Control", "no-store")
        super().end_headers()

    def _send_json(self, status: int, body: dict):
        raw = json.dumps(body, ensure_ascii=False).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(raw)))
        self.end_headers()
        self.wfile.write(raw)

    def do_GET(self):
        route = self.path.split("?", 1)[0]
        if route == "/api/packs":
            self._send_json(200, collect_packs())
            return
        super().do_GET()

    def log_message(self, format_str, *args):
        print(f"[nb3-parallax] {self.address_string()} - {format_str % args}", flush=True)


def main():
    port = int(os.environ.get("PORT", "8766"))
    host = os.environ.get("HOST", "0.0.0.0")
    server = ThreadingHTTPServer((host, port), ParallaxHandler)
    print(f"NB3 Parallax Showcase running at http://localhost:{port}", flush=True)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()


if __name__ == "__main__":
    main()
