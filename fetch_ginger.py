#!/usr/bin/env python3
"""Fetch a high-resolution dramatic public-domain Ginger Rogers B&W still from Wikimedia Commons."""

from __future__ import annotations

import json
import re
import struct
import sys
from pathlib import Path
from typing import Any

import httpx

BASE_DIR = Path(__file__).resolve().parent
SOURCE_DIR = BASE_DIR / "assets" / "source"
META_PATH = SOURCE_DIR / "source_meta.json"
API_URL = "https://commons.wikimedia.org/w/api.php"
USER_AGENT = "TCMParallaxPoC/1.0 (https://github.com/jbrinso2/tcm-parallax-poc; jbrinso@gmail.com) httpx/0.29"

QUERIES = [
    ("Top Hat", "1935", '"Ginger Rogers" "Fred Astaire" "Top Hat" filetype:bitmap'),
    ("Swing Time", "1936", '"Ginger Rogers" "Fred Astaire" "Swing Time" filetype:bitmap'),
    ("Shall We Dance", "1937", '"Ginger Rogers" "Fred Astaire" "Shall We Dance" filetype:bitmap'),
    ("Follow the Fleet", "1936", '"Ginger Rogers" "Fred Astaire" "Follow the Fleet" filetype:bitmap'),
    ("Carefree", "1938", '"Ginger Rogers" "Fred Astaire" "Carefree" filetype:bitmap'),
    ("Stage Door", "1937", '"Ginger Rogers" "Stage Door" filetype:bitmap'),
    ("Kitty Foyle", "1940", '"Ginger Rogers" "Kitty Foyle" filetype:bitmap'),
    ("Bachelor Mother", "1939", '"Ginger Rogers" "Bachelor Mother" filetype:bitmap'),
    ("Ginger Rogers Classic", "1930s-1940s", '"Ginger Rogers" still OR publicity filetype:bitmap'),
]

BAD_TOKENS = (
    "poster",
    "lobby",
    "cover",
    "magazine",
    "book",
    "sheet music",
    "title card",
    "newspaper",
    "ad ",
    "advertisement",
    "pressbook",
    "autograph",
    "signature",
    "stamp",
    "dvd",
    "bluray",
    "logo",
    "trailer",
    "insert",
    "window card",
    "brochure",
    "playbill",
    "program",
    "grave",
    "tombstone",
    "statue",
    "plaque",
    "recueil",
    "btv1b",
    "colorized",
    "colourised",
    "tinted",
    "technicolor",
    "caricature",
    "drawing",
    "illustration",
)

ASPECT_RATIOS = [
    ("1:1", 1.0),
    ("2:3", 2 / 3),
    ("3:2", 3 / 2),
    ("3:4", 3 / 4),
    ("4:3", 4 / 3),
    ("4:5", 4 / 5),
    ("5:4", 5 / 4),
    ("9:16", 9 / 16),
    ("16:9", 16 / 9),
    ("21:9", 21 / 9),
]


def strip_html(text: str) -> str:
    return re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", text or "")).strip()


def is_pd(extmeta: dict[str, Any]) -> tuple[bool, str]:
    short = strip_html(extmeta.get("LicenseShortName", {}).get("value", ""))
    usage = strip_html(extmeta.get("UsageTerms", {}).get("value", ""))
    comb = f"{short} {usage}".lower()
    if any(t in comb for t in ("public domain", "pd-", "no restrictions", "cc0", "pd ")) or comb.strip() == "pd":
        return True, short or usage or "Public domain"
    return False, short or usage or "Unknown"


def parse_dims(data: bytes) -> tuple[int, int, str] | None:
    if len(data) >= 24 and data[:8] == b"\x89PNG\r\n\x1a\n":
        w, h = struct.unpack(">II", data[16:24])
        return w, h, "image/png"
    if len(data) >= 4 and data[:2] == b"\xff\xd8":
        i = 2
        n = len(data)
        sofs = {0xC0, 0xC1, 0xC2, 0xC3, 0xC5, 0xC6, 0xC7, 0xC9, 0xCA, 0xCB, 0xCD, 0xCE, 0xCF}
        while i + 3 < n:
            if data[i] != 0xFF:
                i += 1
                continue
            while i < n and data[i] == 0xFF:
                i += 1
            if i >= n:
                break
            m = data[i]
            i += 1
            if m in (0xD8, 0xD9, 0x01) or (0xD0 <= m <= 0xD7):
                continue
            if i + 2 > n:
                break
            seg = struct.unpack(">H", data[i : i + 2])[0]
            if seg < 2 or i + seg > n:
                break
            if m in sofs and seg >= 7:
                h, w = struct.unpack(">HH", data[i + 3 : i + 7])
                return w, h, "image/jpeg"
            i += seg
    return None


def nearest_aspect(w: int, h: int) -> str:
    r = w / max(h, 1)
    return min(ASPECT_RATIOS, key=lambda kv: abs(r - kv[1]) / kv[1])[0]


def score(title: str, desc: str, w: int, h: int) -> float:
    low_t = title.lower()
    low_all = f"{low_t} {desc.lower()}"
    if any(b in low_t for b in BAD_TOKENS):
        return -1.0
    if any(b in low_all for b in ("movie poster", "lobby card", "dvd cover", "sheet music", "colorized")):
        return -1.0
    ratio = w / max(h, 1)
    if ratio < 0.72 or ratio > 1.95:
        return -1.0
    s = 0.0
    if 1.18 <= ratio <= 1.55:
        s += 45.0
    elif 0.95 <= ratio < 1.18:
        s += 24.0
    elif ratio > 1.55:
        s += 30.0
    else:
        s += 10.0
    for kw, pts in (
        ("ginger rogers", 22.0),
        ("fred astaire", 16.0),
        ("still", 24.0),
        ("publicity", 18.0),
        ("dance", 14.0),
        ("dancing", 14.0),
        ("top hat", 12.0),
        ("swing time", 12.0),
        ("shall we dance", 10.0),
        ("follow the fleet", 10.0),
        ("stage door", 8.0),
    ):
        if kw in low_all:
            s += pts
    if "color" in low_all or "technicolor" in low_all:
        s -= 35.0
    s += min(w / 100.0, 26.0)
    return s


def main() -> int:
    SOURCE_DIR.mkdir(parents=True, exist_ok=True)
    cands: list[dict[str, Any]] = []
    seen: set[str] = set()
    with httpx.Client(headers={"User-Agent": USER_AGENT}, follow_redirects=True) as client:
        for film, year, q in QUERIES:
            try:
                r = client.get(
                    API_URL,
                    params={
                        "action": "query",
                        "format": "json",
                        "generator": "search",
                        "gsrnamespace": "6",
                        "gsrlimit": "20",
                        "gsrsearch": q,
                        "prop": "imageinfo",
                        "iiprop": "url|size|mime|extmetadata",
                        "iiurlwidth": "1800",
                    },
                    timeout=25.0,
                )
                r.raise_for_status()
                pages = r.json().get("query", {}).get("pages", {}).values()
            except Exception as exc:
                print(f"[warn] Query failed for {film}: {exc}", file=sys.stderr)
                continue

            for p in pages:
                title = p.get("title", "")
                if not title or title in seen:
                    continue
                ii = (p.get("imageinfo") or [None])[0]
                if not ii or ii.get("mime") not in ("image/jpeg", "image/png"):
                    continue
                w = int(ii.get("width") or 0)
                h = int(ii.get("height") or 0)
                if w < 900 or h < 600:
                    continue
                ext = ii.get("extmetadata") or {}
                ok, lic = is_pd(ext)
                if not ok:
                    continue
                desc = strip_html(ext.get("ImageDescription", {}).get("value", ""))
                sc = score(title, desc, w, h)
                if sc < 25.0:
                    continue
                size_b = int(ii.get("size") or 0)
                dl = ii.get("thumburl") if (size_b > 4_500_000 and ii.get("thumburl")) else ii.get("url")
                if not dl:
                    continue
                seen.add(title)
                cands.append(
                    {
                        "title": title,
                        "film": film,
                        "year": year,
                        "cast": "Ginger Rogers" + (" & Fred Astaire" if "astaire" in f"{title} {desc}".lower() else ""),
                        "description": desc[:260],
                        "license": lic,
                        "pageUrl": ii.get("descriptionurl") or f"https://commons.wikimedia.org/wiki/{title.replace(' ', '_')}",
                        "downloadUrl": dl,
                        "width": w,
                        "height": h,
                        "score": round(sc, 2),
                    }
                )

        if not cands:
            print("[error] No public-domain Ginger Rogers B&W candidates >= 900px found.", file=sys.stderr)
            return 1

        cands.sort(key=lambda x: x["score"], reverse=True)
        print(f"Found {len(cands)} Ginger Rogers PD candidates. Top 8:")
        for i, c in enumerate(cands[:8], 1):
            print(f"  {i}. [{c['score']}] {c['film']} ({c['year']}) {c['width']}x{c['height']} | {c['title']}")

        for c in cands[:5]:
            try:
                resp = client.get(c["downloadUrl"], timeout=40.0)
                resp.raise_for_status()
                raw = resp.content
                dims = parse_dims(raw)
                if not dims:
                    continue
                dw, dh, mime = dims
                ext_s = ".png" if mime == "image/png" else ".jpg"
                dest = SOURCE_DIR / f"ginger_rogers{ext_s}"
                dest.write_bytes(raw)
                alt = SOURCE_DIR / (f"ginger_rogers{'.jpg' if ext_s == '.png' else '.png'}")
                if alt.exists():
                    alt.unlink()
                meta = {
                    "file": dest.name,
                    "path": str(dest),
                    "title": c["title"],
                    "film": c["film"],
                    "year": c["year"],
                    "cast": c["cast"],
                    "description": c["description"],
                    "license": c["license"],
                    "pageUrl": c["pageUrl"],
                    "width": dw,
                    "height": dh,
                    "mimeType": mime,
                    "sizeBytes": len(raw),
                    "aspectRatio": nearest_aspect(dw, dh),
                    "score": c["score"],
                }
                existing = {}
                if META_PATH.exists():
                    existing = json.loads(META_PATH.read_text(encoding="utf-8"))
                existing["ginger"] = meta
                META_PATH.write_text(json.dumps(existing, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
                print(f"\nSaved ginger_rogers: {dest.name} ({dw}x{dh}, {meta['aspectRatio']}, {len(raw)} bytes) - {c['title']}")
                return 0
            except Exception as exc:
                print(f"[warn] Download failed for {c['title']}: {exc}", file=sys.stderr)
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
