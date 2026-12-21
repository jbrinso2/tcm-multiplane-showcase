#!/usr/bin/env python3
"""Fetch high-resolution public-domain classic Hollywood B&W stills from Wikimedia Commons.

Downloads a primary still and an alternate fallback still for Nano Banana 3
layer decomposition testing, computes image dimensions using pure Python
(no Pillow dependency), and writes assets/source/source_meta.json.
"""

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
API_URL = "https://commons.wikimedia.org/w/api.php"
USER_AGENT = "TCMParallaxPoC/1.0 (https://github.com/jbrinso2/tcm-parallax-poc; jbrinso@gmail.com) httpx/0.29"

NB3_ASPECT_RATIOS: list[tuple[str, float]] = [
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

SEARCH_SPECS: list[dict[str, str]] = [
    {
        "query": '"His Girl Friday" "Cary Grant" publicity still OR photograph filetype:bitmap',
        "film": "His Girl Friday",
        "year": "1940",
        "cast": "Cary Grant, Rosalind Russell",
    },
    {
        "query": '"Top Hat" "Ginger Rogers" "Fred Astaire" filetype:bitmap',
        "film": "Top Hat",
        "year": "1935",
        "cast": "Fred Astaire, Ginger Rogers",
    },
    {
        "query": '"Swing Time" "Ginger Rogers" "Fred Astaire" filetype:bitmap',
        "film": "Swing Time",
        "year": "1936",
        "cast": "Fred Astaire, Ginger Rogers",
    },
    {
        "query": '"The Awful Truth" "Cary Grant" filetype:bitmap',
        "film": "The Awful Truth",
        "year": "1937",
        "cast": "Cary Grant, Irene Dunne",
    },
    {
        "query": '"Bringing Up Baby" "Cary Grant" filetype:bitmap',
        "film": "Bringing Up Baby",
        "year": "1938",
        "cast": "Cary Grant, Katharine Hepburn",
    },
    {
        "query": '"Once Upon a Honeymoon" "Cary Grant" "Ginger Rogers" filetype:bitmap',
        "film": "Once Upon a Honeymoon",
        "year": "1942",
        "cast": "Cary Grant, Ginger Rogers",
    },
    {
        "query": '"Monkey Business" "Cary Grant" "Ginger Rogers" filetype:bitmap',
        "film": "Monkey Business",
        "year": "1952",
        "cast": "Cary Grant, Ginger Rogers",
    },
    {
        "query": '"Cary Grant" still 1940 OR 1938 OR 1937 filetype:bitmap',
        "film": "Classic Hollywood Publicity Still",
        "year": "1930s-1940s",
        "cast": "Cary Grant",
    },
    {
        "query": '"Ginger Rogers" "Fred Astaire" 1935 OR 1936 OR 1937 filetype:bitmap',
        "film": "Classic Hollywood Publicity Still",
        "year": "1930s",
        "cast": "Ginger Rogers, Fred Astaire",
    },
]

BAD_TITLE_TOKENS = (
    "poster",
    "lobby card",
    "lobbycard",
    "cover",
    "magazine",
    "book",
    "sheet music",
    "title card",
    "titlecard",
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
    "screenshot",
    "insert",
    "window card",
    "one-sheet",
    "half-sheet",
    "brochure",
    "herald",
    "flyer",
    "playbill",
    "program",
    "star ",
    "grave",
    "tombstone",
    "statue",
    "plaque",
)


def strip_html(text: str) -> str:
    return re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", text or "")).strip()


def is_public_domain(extmeta: dict[str, Any]) -> tuple[bool, str]:
    short = strip_html(extmeta.get("LicenseShortName", {}).get("value", ""))
    usage = strip_html(extmeta.get("UsageTerms", {}).get("value", ""))
    combined = f"{short} {usage}".lower()
    if any(
        tok in combined
        for tok in ("public domain", "pd-", "no restrictions", "cc0", "pd ")
    ):
        return True, short or usage or "Public domain"
    if combined.strip() == "pd":
        return True, "Public domain"
    return False, short or usage or "Unknown"


def parse_image_dimensions(data: bytes) -> tuple[int, int, str] | None:
    """Return (width, height, mime_type) for PNG or JPEG using stdlib only."""
    if len(data) >= 24 and data[:8] == b"\x89PNG\r\n\x1a\n":
        width, height = struct.unpack(">II", data[16:24])
        return width, height, "image/png"

    if len(data) >= 4 and data[:2] == b"\xff\xd8":
        i = 2
        n = len(data)
        sof_markers = {
            0xC0,
            0xC1,
            0xC2,
            0xC3,
            0xC5,
            0xC6,
            0xC7,
            0xC9,
            0xCA,
            0xCB,
            0xCD,
            0xCE,
            0xCF,
        }
        while i + 3 < n:
            if data[i] != 0xFF:
                i += 1
                continue
            while i < n and data[i] == 0xFF:
                i += 1
            if i >= n:
                break
            marker = data[i]
            i += 1
            if marker in (0xD8, 0xD9, 0x01) or (0xD0 <= marker <= 0xD7):
                continue
            if i + 2 > n:
                break
            seg_len = struct.unpack(">H", data[i : i + 2])[0]
            if seg_len < 2 or i + seg_len > n:
                break
            if marker in sof_markers and seg_len >= 7:
                height, width = struct.unpack(">HH", data[i + 3 : i + 7])
                return width, height, "image/jpeg"
            i += seg_len
    return None


def nearest_aspect_ratio(width: int, height: int) -> str:
    ratio = width / max(height, 1)
    best_name = "4:3"
    best_dist = float("inf")
    for name, target in NB3_ASPECT_RATIOS:
        dist = abs(ratio - target) / target
        if dist < best_dist:
            best_dist = dist
            best_name = name
    return best_name


def score_candidate(title: str, desc: str, width: int, height: int) -> float:
    low_title = title.lower()
    low_all = f"{low_title} {desc.lower()}"
    if any(tok in low_title for tok in BAD_TITLE_TOKENS):
        return -1.0
    if any(tok in low_all for tok in ("movie poster", "lobby card", "dvd cover")):
        return -1.0

    ratio = width / max(height, 1)
    if ratio < 0.72 or ratio > 1.95:
        return -1.0

    score = 0.0
    # Prefer landscape 4:3 / 5:4 / 3:2 stills for dramatic multi-axis parallax
    if 1.15 <= ratio <= 1.55:
        score += 40.0
    elif 0.95 <= ratio < 1.15:
        score += 20.0
    elif ratio > 1.55:
        score += 25.0
    else:
        score += 8.0

    # Reward classic still descriptors
    for kw, pts in (
        ("still", 25.0),
        ("publicity", 20.0),
        ("scene", 15.0),
        ("cary grant", 12.0),
        ("ginger rogers", 12.0),
        ("fred astaire", 8.0),
        ("rosalind russell", 6.0),
        ("katharine hepburn", 6.0),
        ("dance", 8.0),
        ("dancing", 8.0),
    ):
        if kw in low_all:
            score += pts

    # Mildly penalize color stills if explicitly noted
    if "color" in low_all or "technicolor" in low_all or "tinted" in low_all:
        score -= 30.0
    if "colorized" in low_all or "colourised" in low_all:
        score -= 40.0

    # Resolution sweet spot
    score += min(width / 100.0, 22.0)
    return score


def query_commons(client: httpx.Client, search_query: str) -> list[dict[str, Any]]:
    params = {
        "action": "query",
        "format": "json",
        "generator": "search",
        "gsrnamespace": "6",
        "gsrlimit": "20",
        "gsrsearch": search_query,
        "prop": "imageinfo",
        "iiprop": "url|size|mime|extmetadata",
        "iiurlwidth": "1600",
    }
    resp = client.get(API_URL, params=params, timeout=25.0)
    resp.raise_for_status()
    payload = resp.json()
    pages = payload.get("query", {}).get("pages", {})
    return list(pages.values())


def gather_candidates(client: httpx.Client, min_width: int = 1000) -> list[dict[str, Any]]:
    seen_titles: set[str] = set()
    candidates: list[dict[str, Any]] = []

    for spec in SEARCH_SPECS:
        try:
            pages = query_commons(client, spec["query"])
        except Exception as exc:
            print(f"[warn] Query failed for {spec['film']}: {exc}", file=sys.stderr)
            continue

        for page in pages:
            title = page.get("title", "")
            if not title or title in seen_titles:
                continue
            ii_list = page.get("imageinfo") or []
            if not ii_list:
                continue
            ii = ii_list[0]
            mime = ii.get("mime", "")
            if mime not in ("image/jpeg", "image/png"):
                continue

            width = int(ii.get("width") or 0)
            height = int(ii.get("height") or 0)
            if width < min_width or height < 600:
                continue

            extmeta = ii.get("extmetadata") or {}
            ok_pd, license_label = is_public_domain(extmeta)
            if not ok_pd:
                continue

            desc = strip_html(extmeta.get("ImageDescription", {}).get("value", ""))
            score = score_candidate(title, desc, width, height)
            if score < 15.0:
                continue

            # Prefer thumburl around 1600px if original is massive (> 4.5 MB) to keep NB3 input snappy
            size_bytes = int(ii.get("size") or 0)
            orig_url = ii.get("url") or ""
            thumb_url = ii.get("thumburl") or ""
            dl_url = thumb_url if (size_bytes > 4_500_000 and thumb_url) else orig_url
            if not dl_url:
                continue

            seen_titles.add(title)
            candidates.append(
                {
                    "title": title,
                    "film": spec["film"],
                    "year": spec["year"],
                    "cast": spec["cast"],
                    "description": desc[:260],
                    "license": license_label,
                    "pageUrl": ii.get("descriptionurl")
                    or f"https://commons.wikimedia.org/wiki/{title.replace(' ', '_')}",
                    "downloadUrl": dl_url,
                    "origWidth": width,
                    "origHeight": height,
                    "mime": mime,
                    "score": round(score, 2),
                }
            )

    candidates.sort(key=lambda c: c["score"], reverse=True)
    return candidates


def download_and_save(client: httpx.Client, cand: dict[str, Any], dest_stem: str) -> dict[str, Any]:
    resp = client.get(cand["downloadUrl"], timeout=40.0, follow_redirects=True)
    resp.raise_for_status()
    raw = resp.content
    dims = parse_image_dimensions(raw)
    if not dims:
        raise ValueError(f"Downloaded file is not a valid JPEG/PNG: {cand['title']}")
    width, height, detected_mime = dims
    ext = ".png" if detected_mime == "image/png" else ".jpg"
    dest_path = SOURCE_DIR / f"{dest_stem}{ext}"
    dest_path.write_bytes(raw)

    # Remove stale alternate extension if present
    alt_ext = ".jpg" if ext == ".png" else ".png"
    alt_path = SOURCE_DIR / f"{dest_stem}{alt_ext}"
    if alt_path.exists():
        alt_path.unlink()

    aspect_ratio = nearest_aspect_ratio(width, height)
    return {
        "file": dest_path.name,
        "path": str(dest_path),
        "title": cand["title"],
        "film": cand["film"],
        "year": cand["year"],
        "cast": cand["cast"],
        "description": cand["description"],
        "license": cand["license"],
        "pageUrl": cand["pageUrl"],
        "width": width,
        "height": height,
        "mimeType": detected_mime,
        "sizeBytes": len(raw),
        "aspectRatio": aspect_ratio,
        "score": cand["score"],
    }


def main() -> int:
    SOURCE_DIR.mkdir(parents=True, exist_ok=True)
    headers = {"User-Agent": USER_AGENT}

    with httpx.Client(headers=headers, follow_redirects=True) as client:
        candidates = gather_candidates(client, min_width=1000)
        if len(candidates) < 2:
            print("[info] Fewer than 2 hits >= 1000px wide; retrying >= 800px.", file=sys.stderr)
            candidates = gather_candidates(client, min_width=800)

        if not candidates:
            print("[error] No suitable public-domain B&W stills found.", file=sys.stderr)
            return 1

        print(f"Found {len(candidates)} public-domain candidates. Top 6:")
        for idx, c in enumerate(candidates[:6], 1):
            print(
                f"  {idx}. [{c['score']}] {c['film']} ({c['year']}) "
                f"{c['origWidth']}x{c['origHeight']} | {c['title']}"
            )

        saved: list[dict[str, Any]] = []
        used_films: set[str] = set()
        used_titles: set[str] = set()

        # First pick primary
        for cand in candidates:
            try:
                meta = download_and_save(client, cand, "primary")
                saved.append(meta)
                used_films.add(cand["film"])
                used_titles.add(cand["title"])
                print(
                    f"\nSaved primary: {meta['file']} ({meta['width']}x{meta['height']}, "
                    f"{meta['aspectRatio']}, {meta['sizeBytes']} bytes) - {meta['title']}"
                )
                break
            except Exception as exc:
                print(f"[warn] Primary download failed for {cand['title']}: {exc}", file=sys.stderr)

        if not saved:
            print("[error] Failed to download any primary still.", file=sys.stderr)
            return 1

        # Prefer a different film for fallback to diversify likeness/safety chances
        fallback_order = [
            c for c in candidates if c["title"] not in used_titles and c["film"] not in used_films
        ] + [
            c for c in candidates if c["title"] not in used_titles and c["film"] in used_films
        ]
        for cand in fallback_order:
            try:
                meta = download_and_save(client, cand, "fallback")
                saved.append(meta)
                print(
                    f"Saved fallback: {meta['file']} ({meta['width']}x{meta['height']}, "
                    f"{meta['aspectRatio']}, {meta['sizeBytes']} bytes) - {meta['title']}"
                )
                break
            except Exception as exc:
                print(f"[warn] Fallback download failed for {cand['title']}: {exc}", file=sys.stderr)

    meta_out = {
        "primary": saved[0],
        "fallback": saved[1] if len(saved) > 1 else None,
        "candidateCount": len(candidates),
    }
    meta_path = SOURCE_DIR / "source_meta.json"
    meta_path.write_text(json.dumps(meta_out, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(f"\nWrote {meta_path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
