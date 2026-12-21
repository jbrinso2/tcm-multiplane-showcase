#!/usr/bin/env python3
"""Nano Banana 3 layer-decomposition & 3D surface-normal slicer CLI.

Supports:
  --build-demo   Generate a local 5-layer Art Deco B&W parallax + real PNG normal map
                 fixture so the interactive viewer works immediately offline.
  --dry-run      Print redacted v1beta Interactions request payloads (works without API key).
  (default)      Run live Gemini Nano Banana 3 (v1beta) layer decomposition (Pass 1) and
                 tangent-space 3D surface-normal map generation (Pass 2), with automatic
                 fallback from primary still -> fallback still -> synthetic 1940s B&W still
                 if a celebrity/likeness safety refusal occurs.
"""

from __future__ import annotations

import argparse
import base64
import json
import math
import os
import re
import shutil
import struct
import sys
import zlib
from pathlib import Path
from typing import Any

BASE_DIR = Path(__file__).resolve().parent
ASSETS_DIR = BASE_DIR / "assets"
SOURCE_META_PATH = ASSETS_DIR / "source" / "source_meta.json"
STARTER_ENV_PATH = BASE_DIR.parent / "google-sdk-starter" / ".env"

NB3_MODEL = "gemini-nano-banana-3"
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

SAFETY_TOKENS = (
    "safety",
    "prohibited",
    "blocked",
    "refusal",
    "policy",
    "likeness",
    "public figure",
    "celebrity",
    "recitation",
)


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


def load_gemini_api_key() -> str | None:
    """Resolve GEMINI_API_KEY from environment or starter .env without printing secrets."""
    key = os.getenv("GEMINI_API_KEY") or os.getenv("GOOGLE_API_KEY")
    if key:
        return key.strip()
    if STARTER_ENV_PATH.exists():
        try:
            from dotenv import load_dotenv

            load_dotenv(dotenv_path=STARTER_ENV_PATH, override=False)
        except ImportError:
            pass
        key = os.getenv("GEMINI_API_KEY") or os.getenv("GOOGLE_API_KEY")
        if key:
            return key.strip()
    return None


def load_source_meta() -> dict[str, Any]:
    if SOURCE_META_PATH.exists():
        try:
            return json.loads(SOURCE_META_PATH.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            pass
    return {}


def build_layer_prompt(num_layers: int) -> str:
    return (
        f"Decompose this classic black-and-white Hollywood photograph into exactly {num_layers} "
        f"full-canvas, pixel-registered image layers ordered strictly back-to-front "
        f"(Layer 0 = farthest background through Layer {num_layers - 1} = closest foreground).\n\n"
        "Strict registration and fidelity rules:\n"
        "- Layer 0 MUST be a complete opaque background plate with all foreground/midground "
        "people and occluding furniture removed, seamlessly inpainting the architecture, walls, "
        "paneling, artwork, and lighting hidden behind them in the exact same silver-gelatin "
        "B&W tone and film grain.\n"
        f"- Layers 1 through {num_layers - 1} MUST have clean transparent RGBA backgrounds "
        "containing only the elements belonging to that depth plane (for example: midground "
        "furniture or architectural framing, left subject, right subject, closest foreground "
        "couch/curtain/prop).\n"
        "- Every layer MUST keep the exact same canvas dimensions, framing, camera perspective, "
        "scale, silver-gelatin contrast, fine grain, and original facial features/clothing.\n"
        "- Do NOT re-center, crop, zoom, or reposition any subject. When all layers are stacked "
        "at exact offset (0, 0), they must reproduce the original photograph seamlessly.\n\n"
        "In your text reply, provide one concise line per layer in this exact format:\n"
        "LAYER 0: <short description>\n"
        "LAYER 1: <short description>"
    )


def build_normal_prompt() -> str:
    return (
        "Generate a pixel-aligned tangent-space RGB 3D surface-normal map of this exact "
        "photograph for real-time 2.5D relighting.\n"
        "- Color encoding: R = surface X pointing right (0 left, 128 neutral, 255 right), "
        "G = surface Y pointing up (0 down, 128 neutral, 255 up), "
        "B = surface Z pointing toward the camera (flat forward surface = RGB 128,128,255).\n"
        "- Capture smooth, high-precision 3D curvature across faces, tuxedos, draped gowns, "
        "furniture cushions, fireplace moldings, picture frames, and background walls.\n"
        "- Strict 1:1 pixel registration with the original image: no cropping, no padding, "
        "no borders, no text, no drop shadows, and no stylized outlines."
    )


def build_synthetic_prompt() -> str:
    return (
        "A classic 1940s Golden Age Hollywood black-and-white silver-gelatin studio publicity "
        "photograph shot on 4x5 view camera film. Inside a grand Art Deco penthouse salon with "
        "strong foreground, midground, and background depth separation: in the closest foreground "
        "edge on the bottom right, a plush velvet sofa back and crystal coupe glass slightly out "
        "of focus; in the midground, a sharply dressed gentleman in a white-tie tuxedo and a "
        "glamorous woman in a satin evening gown conversing beside a carved marble fireplace; "
        "in the background, tall French windows, framed geometric paintings, recessed bookshelves, "
        "and glowing wall sconces casting soft rim light. Authentic Kodak Super-XX tonal range, "
        "fine organic film grain, zero text, zero borders, 5:4 horizontal composition."
    )


def default_motion_vectors(count: int) -> list[dict[str, Any]]:
    """Assign opposing multi-axis vectors and 3D Z-deck spacing so layers fan apart
    dramatically off-center and converge strictly to (0, 0, 0) at t = 0.
    """
    presets: dict[int, list[dict[str, Any]]] = {
        3: [
            {"vx": -76, "vy": -18, "scale": -0.025, "rot": -0.6, "vert": -46, "ptr": 8, "z": -160},
            {"vx": 28, "vy": 10, "scale": 0.015, "rot": 0.3, "vert": 8, "ptr": 24, "z": 20},
            {"vx": 114, "vy": 38, "scale": 0.045, "rot": 1.1, "vert": 72, "ptr": 46, "z": 210},
        ],
        4: [
            {"vx": -86, "vy": -22, "scale": -0.03, "rot": -0.8, "vert": -56, "ptr": 8, "z": -190},
            {"vx": 64, "vy": -30, "scale": 0.0, "rot": 0.55, "vert": -18, "ptr": 20, "z": -40},
            {"vx": -48, "vy": 28, "scale": 0.025, "rot": -0.65, "vert": 30, "ptr": 34, "z": 110},
            {"vx": 132, "vy": 46, "scale": 0.055, "rot": 1.25, "vert": 82, "ptr": 52, "z": 250},
        ],
        5: [
            {"vx": -98, "vy": -24, "scale": -0.035, "rot": -0.75, "vert": -66, "ptr": 6, "z": -220},
            {"vx": 68, "vy": -38, "scale": -0.01, "rot": 0.5, "vert": -30, "ptr": 18, "z": -95},
            {"vx": -128, "vy": 26, "scale": 0.02, "rot": -1.1, "vert": 12, "ptr": 30, "z": 35},
            {"vx": 104, "vy": 22, "scale": 0.035, "rot": 0.85, "vert": 48, "ptr": 42, "z": 165},
            {"vx": 156, "vy": 58, "scale": 0.065, "rot": 1.4, "vert": 98, "ptr": 58, "z": 285},
        ],
        6: [
            {"vx": -102, "vy": -26, "scale": -0.035, "rot": -0.8, "vert": -70, "ptr": 6, "z": -240},
            {"vx": 76, "vy": -38, "scale": -0.01, "rot": 0.6, "vert": -38, "ptr": 14, "z": -130},
            {"vx": -130, "vy": -12, "scale": 0.01, "rot": -0.9, "vert": -8, "ptr": 24, "z": -20},
            {"vx": 108, "vy": 18, "scale": 0.03, "rot": 0.9, "vert": 26, "ptr": 34, "z": 90},
            {"vx": -70, "vy": 44, "scale": 0.045, "rot": -0.7, "vert": 60, "ptr": 46, "z": 200},
            {"vx": 158, "vy": 60, "scale": 0.07, "rot": 1.5, "vert": 102, "ptr": 60, "z": 300},
        ],
    }
    if count in presets:
        return presets[count]
    out = []
    for i in range(count):
        frac = i / max(count - 1, 1)
        sign = -1 if i % 2 == 0 else 1
        out.append(
            {
                "vx": round(sign * (65 + frac * 90), 1),
                "vy": round((-28 + frac * 84), 1),
                "scale": round(-0.03 + frac * 0.1, 3),
                "rot": round(sign * (0.5 + frac * 0.9), 2),
                "vert": round(-64 + frac * 160, 1),
                "ptr": round(6 + frac * 50, 1),
                "z": round(-200 + frac * 460, 1),
            }
        )
    return out


def parse_layer_labels(text: str | None, count: int) -> list[str]:
    found: dict[int, str] = {}
    if text:
        for line in text.splitlines():
            m = re.match(r"^\s*(?:[-*]\s*)?(?:LAYER|Layer)\s*(\d+)\s*[:\-]\s*(.+?)\s*$", line)
            if m:
                idx = int(m.group(1))
                found[idx] = m.group(2).strip()[:96]
    labels = []
    for i in range(count):
        if i in found:
            labels.append(found[i])
        elif i == 0:
            labels.append("Background Architecture & Inpainted Set")
        elif i == count - 1:
            labels.append("Closest Foreground Framing")
        else:
            labels.append(f"Midground Depth Plane {i}")
    return labels


def extract_images_from_interaction(interaction: Any) -> list[tuple[bytes, str]]:
    """Extract all generated image byte blobs from interaction.steps."""
    images: list[tuple[bytes, str]] = []
    steps = getattr(interaction, "steps", None) or []
    for step in steps:
        if getattr(step, "type", None) != "model_output":
            continue
        content = getattr(step, "content", None) or []
        for item in content:
            if getattr(item, "type", None) == "image" and getattr(item, "data", None):
                data = item.data
                raw = base64.b64decode(data) if isinstance(data, str) else bytes(data)
                mime = getattr(item, "mime_type", None) or "image/png"
                images.append((raw, mime))

    if not images:
        out_img = getattr(interaction, "output_image", None)
        if out_img and getattr(out_img, "data", None):
            data = out_img.data
            raw = base64.b64decode(data) if isinstance(data, str) else bytes(data)
            mime = getattr(out_img, "mime_type", None) or "image/png"
            images.append((raw, mime))
    return images


def looks_like_safety_error(message: str) -> bool:
    low = (message or "").lower()
    return any(tok in low for tok in SAFETY_TOKENS)


def write_png_rgb(path: Path, width: int, height: int, rgb_rows: list[bytes]) -> None:
    """Write a valid 8-bit RGB PNG using Python stdlib only."""

    def chunk(tag: bytes, payload: bytes) -> bytes:
        crc = zlib.crc32(tag + payload) & 0xFFFFFFFF
        return struct.pack(">I", len(payload)) + tag + payload + struct.pack(">I", crc)

    raw_scanlines = b"".join(b"\x00" + row for row in rgb_rows)
    compressed = zlib.compress(raw_scanlines, level=6)
    ihdr = struct.pack(">IIBBBBB", width, height, 8, 2, 0, 0, 0)
    png = b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", ihdr) + chunk(b"IDAT", compressed) + chunk(b"IEND", b"")
    path.write_bytes(png)


def generate_demo_normal_map(path: Path, width: int = 640, height: int = 480) -> None:
    """Generate a smooth analytical tangent-space RGB normal map matching the demo Art Deco diorama.

    Encodes R=X right, G=Y up, B=Z toward viewer (flat = 128,128,255).
    """

    def clamp_n(nx: float, ny: float, nz: float) -> tuple[int, int, int]:
        mag = math.sqrt(nx * nx + ny * ny + nz * nz) or 1.0
        nx, ny, nz = nx / mag, ny / mag, nz / mag
        r = max(0, min(255, int(round((nx * 0.5 + 0.5) * 255))))
        g = max(0, min(255, int(round((ny * 0.5 + 0.5) * 255))))
        b = max(0, min(255, int(round((nz * 0.5 + 0.5) * 255))))
        return r, g, b

    def cyl_nx(u: float, center: float, half_w: float) -> float | None:
        dx = (u - center) / half_w
        if abs(dx) <= 1.0:
            return dx * 0.92
        return None

    def sphere_n(u: float, v: float, cx: float, cy: float, rx: float, ry: float) -> tuple[float, float, float] | None:
        dx = (u - cx) / rx
        dy = (v - cy) / ry
        r2 = dx * dx + dy * dy
        if r2 <= 1.0:
            nz = math.sqrt(max(0.0, 1.0 - r2))
            return dx * 0.85, -dy * 0.85, max(0.18, nz)
        return None

    rows: list[bytes] = []
    for y in range(height):
        v = y / max(height - 1, 1)
        row = bytearray(width * 3)
        for x in range(width):
            u = x / max(width - 1, 1)

            # Base room wall & gentle concave arch
            nx = (0.5 - u) * 0.16
            ny = (v - 0.42) * 0.12
            nz = 1.0

            # Art Deco skylight dome curve in upper center
            if v < 0.48:
                dome = sphere_n(u, v, 0.5, 0.34, 0.28, 0.30)
                if dome is not None:
                    nx, ny, nz = dome[0] * -0.35, dome[1] * -0.35, 0.95

            # Distant skyline step ridges
            if 0.36 < v < 0.62 and (0.28 < u < 0.72):
                nx += math.sin(u * 48.0) * 0.18

            # Midground terrace balustrade horizontal rail & curved spindles
            if 0.64 <= v <= 0.70:
                ny = (0.67 - v) / 0.03 * 0.82
                nx *= 0.25
                nz = 0.65
            elif 0.70 < v < 0.86:
                spindle = math.sin(u * 85.0)
                nx = spindle * 0.48
                ny = 0.02
                nz = 0.86

            # Left and right fluted Art Deco pillars
            for cx, hw in ((0.14, 0.052), (0.86, 0.052)):
                c = cyl_nx(u, cx, hw)
                if c is not None:
                    flute = math.sin((u - cx) / hw * math.pi * 5.0) * 0.18
                    nx, ny, nz = c + flute, 0.0, math.sqrt(max(0.05, 1.0 - min(0.95, c * c)))

            # Ballroom couple silhouettes (curved 3D torsos, gown skirt, shoulders, heads)
            # Gentleman (left center)
            man_head = sphere_n(u, v, 0.435, 0.385, 0.033, 0.052)
            if man_head is not None:
                nx, ny, nz = man_head
            elif 0.43 < v < 0.68 and abs(u - 0.43) < 0.068:
                t = (u - 0.43) / 0.068
                nx, ny, nz = t * 0.82, 0.08, math.sqrt(max(0.12, 1.0 - t * t * 0.8))
            elif 0.68 <= v < 0.90 and abs(u - 0.435) < 0.055:
                t = (u - 0.435) / 0.055
                nx, ny, nz = t * 0.72, -0.05, 0.72

            # Lady in evening gown (right center)
            lady_head = sphere_n(u, v, 0.555, 0.405, 0.031, 0.049)
            if lady_head is not None:
                nx, ny, nz = lady_head
            elif 0.45 < v < 0.62 and abs(u - 0.548) < 0.054:
                t = (u - 0.548) / 0.054
                nx, ny, nz = t * 0.85, 0.12, math.sqrt(max(0.15, 1.0 - t * t * 0.8))
            elif 0.62 <= v < 0.92:
                half_skirt = 0.055 + (v - 0.62) * 0.25
                if abs(u - 0.562) < half_skirt:
                    t = (u - 0.562) / half_skirt
                    pleat = math.sin(t * math.pi * 6.0) * 0.22
                    nx = t * 0.76 + pleat
                    ny = 0.14
                    nz = math.sqrt(max(0.14, 1.0 - min(0.85, t * t * 0.72)))

            # Foreground right-edge velvet curtain & left coupe table silhouette
            if u < 0.085 + 0.015 * math.sin(v * 9.0):
                fold = math.sin(u * 130.0 + v * 3.0) * 0.58
                nx, ny, nz = fold + 0.28, 0.06, 0.76
            elif u > 0.915 - 0.015 * math.cos(v * 8.0):
                fold = math.sin(u * 130.0 - v * 3.0) * 0.58
                nx, ny, nz = fold - 0.28, 0.06, 0.76
            elif v > 0.84 and 0.72 < u < 0.90:
                nx, ny, nz = (u - 0.81) * 2.2, 0.72, 0.62

            r, g, b = clamp_n(nx, ny, nz)
            idx = x * 3
            row[idx] = r
            row[idx + 1] = g
            row[idx + 2] = b
        rows.append(bytes(row))

    write_png_rgb(path, width, height, rows)


def build_demo_svg_layers(out_dir: Path) -> list[dict[str, str]]:
    """Create 5 cohesive 1280x960 silver-gelatin Art Deco diorama SVG layers."""
    common_defs = """
    <defs>
      <filter id="grain" x="0" y="0" width="100%" height="100%">
        <feTurbulence type="fractalNoise" baseFrequency="0.72" numOctaves="2" stitchTiles="stitch" result="n"/>
        <feColorMatrix type="saturate" values="0" in="n" result="g"/>
        <feComponentTransfer in="g" result="t">
          <feFuncA type="linear" slope="0.06"/>
        </feComponentTransfer>
      </filter>
      <linearGradient id="sky" x1="0" y1="0" x2="0" y2="1">
        <stop offset="0%" stop-color="#090a0d"/>
        <stop offset="48%" stop-color="#191c22"/>
        <stop offset="78%" stop-color="#3a3d45"/>
        <stop offset="100%" stop-color="#121316"/>
      </linearGradient>
      <radialGradient id="moonGlow" cx="50%" cy="32%" r="34%">
        <stop offset="0%" stop-color="#f2ede2" stop-opacity="0.92"/>
        <stop offset="16%" stop-color="#d8d2c6" stop-opacity="0.48"/>
        <stop offset="52%" stop-color="#7c7a74" stop-opacity="0.16"/>
        <stop offset="100%" stop-color="#090a0d" stop-opacity="0"/>
      </radialGradient>
      <linearGradient id="marble" x1="0" y1="0" x2="0" y2="1">
        <stop offset="0%" stop-color="#cfcac0"/>
        <stop offset="35%" stop-color="#6d6b66"/>
        <stop offset="100%" stop-color="#1d1d20"/>
      </linearGradient>
      <linearGradient id="pillarL" x1="0" y1="0" x2="1" y2="0">
        <stop offset="0%" stop-color="#101013"/>
        <stop offset="38%" stop-color="#5a5955"/>
        <stop offset="68%" stop-color="#d4cfc4"/>
        <stop offset="100%" stop-color="#222226"/>
      </linearGradient>
      <linearGradient id="pillarR" x1="0" y1="0" x2="1" y2="0">
        <stop offset="0%" stop-color="#202024"/>
        <stop offset="32%" stop-color="#d4cfc4"/>
        <stop offset="64%" stop-color="#595753"/>
        <stop offset="100%" stop-color="#101013"/>
      </linearGradient>
      <linearGradient id="beamL" x1="0" y1="0" x2="1" y2="1">
        <stop offset="0%" stop-color="#f4efe4" stop-opacity="0.30"/>
        <stop offset="55%" stop-color="#dcd6ca" stop-opacity="0.09"/>
        <stop offset="100%" stop-color="#dcd6ca" stop-opacity="0"/>
      </linearGradient>
      <linearGradient id="beamR" x1="1" y1="0" x2="0" y2="1">
        <stop offset="0%" stop-color="#f4efe4" stop-opacity="0.24"/>
        <stop offset="58%" stop-color="#dcd6ca" stop-opacity="0.07"/>
        <stop offset="100%" stop-color="#dcd6ca" stop-opacity="0"/>
      </linearGradient>
      <linearGradient id="gown" x1="0" y1="0" x2="1" y2="1">
        <stop offset="0%" stop-color="#f3eee3"/>
        <stop offset="36%" stop-color="#bdb7aa"/>
        <stop offset="72%" stop-color="#5c5954"/>
        <stop offset="100%" stop-color="#202022"/>
      </linearGradient>
      <linearGradient id="tux" x1="0" y1="0" x2="1" y2="0">
        <stop offset="0%" stop-color="#0d0d10"/>
        <stop offset="65%" stop-color="#19191d"/>
        <stop offset="92%" stop-color="#4e4d4a"/>
        <stop offset="100%" stop-color="#b8b3a8"/>
      </linearGradient>
      <linearGradient id="velvetL" x1="0" y1="0" x2="1" y2="0">
        <stop offset="0%" stop-color="#070709"/>
        <stop offset="48%" stop-color="#222226"/>
        <stop offset="78%" stop-color="#454442"/>
        <stop offset="100%" stop-color="#111114"/>
      </linearGradient>
      <linearGradient id="velvetR" x1="1" y1="0" x2="0" y2="0">
        <stop offset="0%" stop-color="#070709"/>
        <stop offset="48%" stop-color="#222226"/>
        <stop offset="78%" stop-color="#454442"/>
        <stop offset="100%" stop-color="#111114"/>
      </linearGradient>
    </defs>
    """

    l0 = f"""
    <g id="l0">
      <rect width="1280" height="960" fill="url(#sky)"/>
      <circle cx="640" cy="312" r="320" fill="url(#moonGlow)"/>
      <circle cx="640" cy="312" r="88" fill="#ece7dc" opacity="0.9"/>
      <polygon points="180,960 510,0 590,0 320,960" fill="#efeae0" opacity="0.06"/>
      <polygon points="1100,960 770,0 690,0 960,960" fill="#efeae0" opacity="0.06"/>
      <g fill="#121316">
        <rect x="0" y="540" width="1280" height="420"/>
        <rect x="240" y="455" width="76" height="220"/>
        <rect x="330" y="388" width="90" height="287"/>
        <polygon points="330,388 375,326 420,388"/>
        <rect x="435" y="430" width="68" height="245"/>
        <rect x="520" y="362" width="108" height="313"/>
        <rect x="548" y="328" width="52" height="34"/>
        <rect x="569" y="268" width="10" height="60"/>
        <rect x="646" y="405" width="96" height="270"/>
        <rect x="758" y="352" width="102" height="323"/>
        <polygon points="758,352 809,288 860,352"/>
        <rect x="876" y="425" width="84" height="250"/>
        <rect x="975" y="472" width="110" height="203"/>
      </g>
      <g fill="#ebe6da" opacity="0.58">
        <rect x="348" y="410" width="8" height="8"/><rect x="366" y="410" width="8" height="8"/><rect x="384" y="410" width="8" height="8"/>
        <rect x="348" y="436" width="8" height="8"/><rect x="384" y="436" width="8" height="8"/>
        <rect x="542" y="386" width="10" height="10"/><rect x="566" y="386" width="10" height="10"/><rect x="590" y="386" width="10" height="10"/>
        <rect x="542" y="414" width="10" height="10"/><rect x="590" y="414" width="10" height="10"/>
        <rect x="778" y="376" width="9" height="9"/><rect x="802" y="376" width="9" height="9"/><rect x="826" y="376" width="9" height="9"/>
        <rect x="778" y="404" width="9" height="9"/><rect x="826" y="404" width="9" height="9"/>
      </g>
      <g fill="#191a1f" opacity="0.72">
        <path d="M0 640 L1280 640 L1280 960 L0 960 Z"/>
      </g>
      <rect width="1280" height="960" filter="url(#grain)" opacity="0.45"/>
    </g>
    """

    l1 = """
    <g id="l1">
      <rect x="116" y="0" width="126" height="960" fill="url(#pillarL)"/>
      <rect x="132" y="0" width="10" height="960" fill="#18181b" opacity="0.5"/>
      <rect x="160" y="0" width="12" height="960" fill="#18181b" opacity="0.35"/>
      <rect x="190" y="0" width="10" height="960" fill="#ece7dc" opacity="0.4"/>
      <rect x="1038" y="0" width="126" height="960" fill="url(#pillarR)"/>
      <rect x="1080" y="0" width="10" height="960" fill="#ece7dc" opacity="0.4"/>
      <rect x="1110" y="0" width="12" height="960" fill="#18181b" opacity="0.35"/>
      <rect x="1138" y="0" width="10" height="960" fill="#18181b" opacity="0.5"/>
      <path d="M242 150 Q640 -20 1038 150 L1038 190 Q640 24 242 190 Z" fill="#252529" stroke="#bab4a8" stroke-width="2"/>
      <path d="M242 120 L1038 120 L1038 134 L242 134 Z" fill="#16161a"/>
      <rect x="0" y="618" width="1280" height="44" fill="url(#marble)"/>
      <rect x="0" y="618" width="1280" height="6" fill="#ebe5d8" opacity="0.82"/>
      <g fill="#42413e" stroke="#999489" stroke-width="1.5">
        <rect x="260" y="662" width="24" height="162" rx="6"/>
        <rect x="334" y="662" width="24" height="162" rx="6"/>
        <rect x="408" y="662" width="24" height="162" rx="6"/>
        <rect x="482" y="662" width="24" height="162" rx="6"/>
        <rect x="556" y="662" width="24" height="162" rx="6"/>
        <rect x="630" y="662" width="24" height="162" rx="6"/>
        <rect x="704" y="662" width="24" height="162" rx="6"/>
        <rect x="778" y="662" width="24" height="162" rx="6"/>
        <rect x="852" y="662" width="24" height="162" rx="6"/>
        <rect x="926" y="662" width="24" height="162" rx="6"/>
        <rect x="1000" y="662" width="24" height="162" rx="6"/>
      </g>
      <polygon points="0,824 1280,824 1280,960 0,960" fill="#2b2b2f"/>
      <g stroke="#b9b3a7" stroke-opacity="0.24" stroke-width="2">
        <line x1="640" y1="824" x2="260" y2="960"/>
        <line x1="640" y1="824" x2="480" y2="960"/>
        <line x1="640" y1="824" x2="640" y2="960"/>
        <line x1="640" y1="824" x2="800" y2="960"/>
        <line x1="640" y1="824" x2="1020" y2="960"/>
      </g>
      <rect x="0" y="818" width="1280" height="10" fill="#c9c3b7" opacity="0.55"/>
    </g>
    """

    l2 = """
    <g id="l2">
      <polygon points="180,0 560,0 920,960 320,960" fill="url(#beamL)"/>
      <polygon points="1080,0 740,0 380,960 980,960" fill="url(#beamR)"/>
      <g opacity="0.16" stroke="#f4efe4" stroke-width="18">
        <line x1="-80" y1="160" x2="1360" y2="390"/>
        <line x1="-80" y1="240" x2="1360" y2="470"/>
        <line x1="-80" y1="320" x2="1360" y2="550"/>
        <line x1="-80" y1="400" x2="1360" y2="630"/>
      </g>
      <ellipse cx="640" cy="842" rx="340" ry="38" fill="#ece7dc" opacity="0.12"/>
    </g>
    """

    l3 = """
    <g id="l3">
      <ellipse cx="634" cy="866" rx="196" ry="22" fill="#070709" opacity="0.62"/>
      <g id="gentleman">
        <path d="M518 852 L532 628 L592 624 L608 852 L578 852 L566 710 L552 852 Z" fill="url(#tux)"/>
        <path d="M498 446 C508 420 538 410 584 416 C616 420 634 442 640 482 L666 516 L644 548 L602 522 L592 638 L528 638 L516 520 L488 572 L462 558 Z" fill="url(#tux)"/>
        <path d="M558 418 L580 418 L576 508 L556 508 Z" fill="#efeae0"/>
        <polygon points="560,420 578,420 569,432" fill="#f7f3ea"/>
        <rect x="559" y="424" width="20" height="7" rx="3" fill="#e6e1d6"/>
        <circle cx="570" cy="368" r="34" fill="#d7d1c6"/>
        <path d="M535 362 C538 326 592 322 604 352 C594 342 560 342 538 368 Z" fill="#17171a"/>
        <path d="M562 368 C578 365 594 374 600 384" stroke="#85817a" stroke-width="2" fill="none"/>
        <path d="M518 338 L612 338 L604 282 C590 274 540 274 526 284 Z" fill="#101013" stroke="#9e998e" stroke-width="1.5"/>
        <ellipse cx="565" cy="338" rx="56" ry="8" fill="#1a1a1f" stroke="#d5cfc3" stroke-width="1.5"/>
      </g>
      <g id="lady">
        <path d="M688 548 C674 630 612 764 590 864 C664 892 786 892 848 848 C816 742 768 628 748 548 Z" fill="url(#gown)"/>
        <path d="M694 562 C672 652 632 762 622 862" stroke="#f7f3ea" stroke-opacity="0.55" stroke-width="4" fill="none"/>
        <path d="M726 558 C734 654 762 766 786 862" stroke="#2c2b2f" stroke-opacity="0.5" stroke-width="5" fill="none"/>
        <path d="M674 452 C682 430 712 426 738 442 C754 454 764 492 748 552 L686 552 C670 502 642 508 626 492 L646 472 Z" fill="url(#gown)"/>
        <path d="M736 456 C762 468 790 486 798 518 C778 524 756 512 738 492 Z" fill="#e6e0d5"/>
        <path d="M652 478 C668 468 676 478 666 490" fill="#e6e0d5"/>
        <circle cx="712" cy="390" r="30" fill="#dfd9ce"/>
        <path d="M682 396 C678 358 728 342 746 376 C754 392 752 414 736 420 C724 410 726 392 714 384 C698 378 690 390 682 396 Z" fill="#59554f"/>
        <path d="M692 366 C704 352 728 354 740 370" stroke="#f3eee3" stroke-width="3" fill="none" opacity="0.72"/>
        <path d="M682 426 Q712 440 738 426" stroke="#ffffff" stroke-width="2.5" stroke-dasharray="2 3" fill="none"/>
      </g>
    </g>
    """

    l4 = """
    <g id="l4">
      <path d="M0 0 L132 0 C110 240 166 420 112 710 C88 830 114 910 132 960 L0 960 Z" fill="url(#velvetL)"/>
      <path d="M1280 0 L1148 0 C1170 240 1114 420 1168 710 C1192 830 1166 910 1148 960 L1280 960 Z" fill="url(#velvetR)"/>
      <path d="M0 0 L1280 0 L1280 56 C1000 18 280 18 0 56 Z" fill="#09090c"/>
      <g opacity="0.96">
        <path d="M978 824 L1120 824 L1106 960 L992 960 Z" fill="#131316"/>
        <ellipse cx="1049" cy="824" rx="71" ry="12" fill="#2e2d31" stroke="#b8b2a5" stroke-width="1.5"/>
        <path d="M1018 766 L1080 766 C1078 784 1062 792 1052 792 L1052 820 L1068 824 L1030 824 L1046 820 L1046 792 C1036 792 1020 784 1018 766 Z" fill="#e9e4d8" fill-opacity="0.72" stroke="#f7f3ea" stroke-width="1.5"/>
        <ellipse cx="1049" cy="766" rx="31" ry="5" fill="#f7f3ea" opacity="0.88"/>
      </g>
      <rect x="0" y="0" width="1280" height="960" fill="none" stroke="#08080a" stroke-width="20"/>
    </g>
    """

    def wrap_svg(body: str) -> str:
        return (
            '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 1280 960" '
            'width="1280" height="960">'
            f"{common_defs}{body}</svg>\n"
        )

    layer_specs = [
        ("layer_00.svg", l0, "Night Skyline & Art Deco Moonlit Backdrop", "opaque"),
        ("layer_01.svg", l1, "Terrace Balustrade & Fluted Columns", "transparent"),
        ("layer_02.svg", l2, "Silver-Nitrate Keylight & Gobo Haze", "transparent"),
        ("layer_03.svg", l3, "Tuxedo & Evening Gown Dancing Couple", "transparent"),
        ("layer_04.svg", l4, "Foreground Velvet Drapes & Coupe Glass", "transparent"),
    ]
    created: list[dict[str, str]] = []
    for filename, content, label, bg in layer_specs:
        (out_dir / filename).write_text(wrap_svg(content), encoding="utf-8")
        created.append({"file": filename, "label": label, "background": bg})

    composite = f"{l0}\n{l1}\n{l2}\n{l3}\n{l4}"
    (out_dir / "original.svg").write_text(wrap_svg(composite), encoding="utf-8")
    return created


def build_demo_fixture() -> Path:
    demo_dir = ASSETS_DIR / "demo"
    demo_dir.mkdir(parents=True, exist_ok=True)

    layer_files = build_demo_svg_layers(demo_dir)
    generate_demo_normal_map(demo_dir / "normal_map.png", width=640, height=480)

    vectors = default_motion_vectors(len(layer_files))
    layers_meta = []
    for idx, (lf, vec) in enumerate(zip(layer_files, vectors)):
        layers_meta.append(
            {
                "index": idx,
                "file": lf["file"],
                "label": lf["label"],
                "background": lf["background"],
                "vector": {"vx": vec["vx"], "vy": vec["vy"], "scale": vec["scale"], "rot": vec["rot"]},
                "vertical": vec["vert"],
                "pointerDepth": vec["ptr"],
            }
        )

    source_meta = load_source_meta()
    queued_primary = source_meta.get("primary")
    queued_rel = None
    if queued_primary and (ASSETS_DIR / "source" / queued_primary["file"]).exists():
        queued_rel = {
            **queued_primary,
            "url": f"/assets/source/{queued_primary['file']}",
        }

    manifest = {
        "packId": "demo",
        "mode": "demo_preview",
        "displayName": "Demo Preview (Offline Diorama)",
        "width": 1280,
        "height": 960,
        "aspectRatio": "4:3",
        "originalFile": "original.svg",
        "normalMap": "normal_map.png",
        "source": {
            "title": "Art Deco Terrace Waltz (Offline Demo Fixture)",
            "film": "Silver-Gelatin Multiplane Test",
            "year": "1935",
            "cast": "Synthetic SVG diorama for immediate offline inspection",
            "license": "Generated locally",
            "pageUrl": None,
        },
        "queuedRealStill": queued_rel,
        "titleSandwich": {
            "eyebrow": "TCM MULTIPLANE ARCHIVE STUDY",
            "title": "TOP HAT",
            "subtitle": "SILVER-GELATIN REGISTERED DEPTH",
            "year": "1935",
            "afterLayerIndex": 1,
        },
        "layers": layers_meta,
    }
    (demo_dir / "manifest.json").write_text(
        json.dumps(manifest, indent=2, ensure_ascii=False) + "\n", encoding="utf-8"
    )
    print(f"Built offline demo fixture in {demo_dir}")
    print(f"  - {len(layer_files)} registered SVG layers + original.svg")
    print(f"  - normal_map.png (640x480 real PNG)")
    print(f"  - manifest.json")
    return demo_dir


def resolve_title_for_file(input_path: Path, source_meta: dict[str, Any]) -> dict[str, Any]:
    for slot in ("primary", "fallback"):
        info = source_meta.get(slot) or {}
        if info.get("file") and Path(info["file"]).name == input_path.name:
            return info
    return {
        "title": input_path.name,
        "film": input_path.stem.replace("_", " ").replace("-", " ").title(),
        "year": "Classic Era",
        "cast": "Archival still",
        "license": "User-supplied",
        "pageUrl": None,
    }


def derive_title_sandwich(src_info: dict[str, Any], num_layers: int) -> dict[str, Any]:
    raw_title = (src_info.get("title") or "").lower()
    if "indiscreet" in raw_title:
        title = "INDISCREET"
        subtitle = "CARY GRANT & INGRID BERGMAN"
        year = "1958"
    elif "toast of new york" in raw_title:
        title = "THE TOAST OF NEW YORK"
        subtitle = "CARY GRANT & THELMA LEEDS"
        year = "1937"
    elif "awful truth" in raw_title:
        title = "THE AWFUL TRUTH"
        subtitle = "CARY GRANT & IRENE DUNNE"
        year = "1937"
    elif "his girl friday" in raw_title:
        title = "HIS GIRL FRIDAY"
        subtitle = "CARY GRANT & ROSALIND RUSSELL"
        year = "1940"
    elif "top hat" in raw_title:
        title = "TOP HAT"
        subtitle = "FRED ASTAIRE & GINGER ROGERS"
        year = "1935"
    else:
        title = (src_info.get("film") or "SILVER GELATIN").upper()
        subtitle = (src_info.get("cast") or "REGISTERED LAYER STUDY").upper()
        year = str(src_info.get("year") or "")
    after_idx = max(0, min(num_layers - 2, 1))
    return {
        "eyebrow": "NANO BANANA 3 LAYER DECOMPOSITION",
        "title": title,
        "subtitle": subtitle,
        "year": year,
        "afterLayerIndex": after_idx,
    }


def print_dry_run(
    input_path: Path,
    num_layers: int,
    image_size: str,
    skip_normals: bool,
    out_dir: Path,
) -> int:
    if not input_path.exists():
        print(f"[error] Input image not found: {input_path}", file=sys.stderr)
        return 1
    raw = input_path.read_bytes()
    dims = parse_image_dimensions(raw)
    if not dims:
        print(f"[error] Could not parse image dimensions: {input_path}", file=sys.stderr)
        return 1
    width, height, mime = dims
    aspect_ratio = nearest_aspect_ratio(width, height)
    key_status = "SET" if load_gemini_api_key() else "MISSING"

    payload_layers = {
        "api_version": "v1beta",
        "timeout_ms": 300_000,
        "model": NB3_MODEL,
        "input": [
            {
                "type": "image",
                "mime_type": mime,
                "data": f"<base64 redacted: {len(raw)} bytes, {width}x{height}>",
            },
            {"type": "text", "text": build_layer_prompt(num_layers)},
        ],
        "response_modalities": ["text", "image"],
        "generation_config": {"thinking_level": "high"},
        "response_format": {
            "type": "image",
            "background": "auto",
            "mime_type": "image/png",
            "aspect_ratio": aspect_ratio,
            "image_size": image_size,
        },
    }

    print(f"== Nano Banana 3 Dry Run (GEMINI_API_KEY: {key_status}) ==")
    print(f"Input: {input_path} ({width}x{height}, {mime}, aspect_ratio={aspect_ratio})")
    print(f"Output dir: {out_dir}")
    print("\n--- Pass 1: Registered Layer Decomposition ---")
    print(json.dumps(payload_layers, indent=2))

    if not skip_normals:
        payload_normals = {
            "api_version": "v1beta",
            "timeout_ms": 300_000,
            "model": NB3_MODEL,
            "input": [
                {
                    "type": "image",
                    "mime_type": mime,
                    "data": f"<base64 redacted: {len(raw)} bytes, {width}x{height}>",
                },
                {"type": "text", "text": build_normal_prompt()},
            ],
            "response_modalities": ["image"],
            "generation_config": {"thinking_level": "high"},
            "response_format": {
                "type": "image",
                "background": "opaque",
                "mime_type": "image/png",
                "aspect_ratio": aspect_ratio,
                "image_size": image_size,
            },
        }
        print("\n--- Pass 2: 3D Surface-Normal Map ---")
        print(json.dumps(payload_normals, indent=2))
    return 0


def call_nb3_decompose(
    client: Any,
    src_bytes: bytes,
    src_mime: str,
    aspect_ratio: str,
    num_layers: int,
    image_size: str,
) -> tuple[list[tuple[bytes, str]], str]:
    b64 = base64.b64encode(src_bytes).decode("utf-8")
    interaction = client.interactions.create(
        model=NB3_MODEL,
        input=[
            {"type": "image", "mime_type": src_mime, "data": b64},
            {"type": "text", "text": build_layer_prompt(num_layers)},
        ],
        response_modalities=["text", "image"],
        generation_config={"thinking_level": "high"},
        response_format={
            "type": "image",
            "background": "auto",
            "mime_type": "image/png",
            "aspect_ratio": aspect_ratio,
            "image_size": image_size,
        },
    )
    images = extract_images_from_interaction(interaction)
    text = getattr(interaction, "output_text", None) or ""
    return images, text


def call_nb3_normals(
    client: Any,
    src_bytes: bytes,
    src_mime: str,
    aspect_ratio: str,
    image_size: str,
) -> bytes | None:
    b64 = base64.b64encode(src_bytes).decode("utf-8")
    interaction = client.interactions.create(
        model=NB3_MODEL,
        input=[
            {"type": "image", "mime_type": src_mime, "data": b64},
            {"type": "text", "text": build_normal_prompt()},
        ],
        response_modalities=["image"],
        generation_config={"thinking_level": "high"},
        response_format={
            "type": "image",
            "background": "opaque",
            "mime_type": "image/png",
            "aspect_ratio": aspect_ratio,
            "image_size": image_size,
        },
    )
    images = extract_images_from_interaction(interaction)
    return images[-1][0] if images else None


def call_nb3_synthetic(client: Any, aspect_ratio: str, image_size: str) -> tuple[bytes, str]:
    interaction = client.interactions.create(
        model=NB3_MODEL,
        input=build_synthetic_prompt(),
        response_modalities=["image"],
        generation_config={"thinking_level": "high"},
        response_format={
            "type": "image",
            "background": "opaque",
            "mime_type": "image/png",
            "aspect_ratio": aspect_ratio,
            "image_size": image_size,
        },
    )
    images = extract_images_from_interaction(interaction)
    if not images:
        raise RuntimeError("Synthetic 1940s studio still fallback returned no images.")
    return images[0]


def run_live(args: argparse.Namespace) -> int:
    api_key = load_gemini_api_key()
    if not api_key:
        print(
            "[error] GEMINI_API_KEY is missing. Add a paid-tier key to "
            "workspace/google-sdk-starter/.env or export GEMINI_API_KEY, then re-run.",
            file=sys.stderr,
        )
        return 2

    from google import genai

    client = genai.Client(
        api_key=api_key,
        http_options={"api_version": "v1beta", "timeout": 300_000},
    )

    out_dir: Path = args.out_dir
    out_dir.mkdir(parents=True, exist_ok=True)
    source_meta = load_source_meta()

    attempts: list[tuple[str, Path]] = [("primary", args.input)]
    if args.fallback_input and args.fallback_input.exists():
        if args.fallback_input.resolve() != args.input.resolve():
            attempts.append(("fallback", args.fallback_input))

    chosen_path: Path | None = None
    chosen_bytes: bytes = b""
    chosen_dims: tuple[int, int, str] | None = None
    chosen_aspect = "5:4"
    chosen_label = ""
    layer_images: list[tuple[bytes, str]] = []
    layer_text = ""

    for label, cand_path in attempts:
        if not cand_path.exists():
            print(f"[warn] Missing {label} still: {cand_path}", file=sys.stderr)
            continue
        raw = cand_path.read_bytes()
        dims = parse_image_dimensions(raw)
        if not dims:
            print(f"[warn] Invalid image format for {label}: {cand_path}", file=sys.stderr)
            continue
        w, h, mime = dims
        aspect = nearest_aspect_ratio(w, h)
        print(f"Pass 1 ({label}): decomposing {cand_path.name} ({w}x{h}, {aspect}) into {args.layers} layers...")
        try:
            imgs, txt = call_nb3_decompose(client, raw, mime, aspect, args.layers, args.image_size)
        except Exception as exc:
            msg = str(exc)
            print(f"[warn] Pass 1 failed on {label}: {msg}", file=sys.stderr)
            if looks_like_safety_error(msg):
                print("[info] Safety/likeness refusal detected; trying next fallback.", file=sys.stderr)
                continue
            return 1

        if not imgs:
            print(f"[warn] Pass 1 returned 0 images on {label} (possible safety block).", file=sys.stderr)
            continue

        chosen_path = cand_path
        chosen_bytes = raw
        chosen_dims = dims
        chosen_aspect = aspect
        chosen_label = label
        layer_images = imgs
        layer_text = txt
        break

    if not layer_images and not args.no_synthetic_fallback:
        print("Fallback: generating synthetic 1940s B&W Hollywood studio still with NB3...")
        syn_bytes, syn_mime = call_nb3_synthetic(client, "5:4", args.image_size)
        syn_path = out_dir / "synthetic_source.png"
        syn_path.write_bytes(syn_bytes)
        syn_dims = parse_image_dimensions(syn_bytes) or (1280, 1024, syn_mime)
        chosen_path = syn_path
        chosen_bytes = syn_bytes
        chosen_dims = syn_dims
        chosen_aspect = nearest_aspect_ratio(syn_dims[0], syn_dims[1])
        chosen_label = "synthetic"
        print(f"Pass 1 (synthetic): decomposing synthetic_source.png into {args.layers} layers...")
        layer_images, layer_text = call_nb3_decompose(
            client, syn_bytes, syn_dims[2], chosen_aspect, args.layers, args.image_size
        )

    if not layer_images or not chosen_dims or not chosen_path:
        print("[error] All layer decomposition attempts produced 0 images.", file=sys.stderr)
        return 1

    # Save original source copy inside out_dir
    orig_ext = ".png" if chosen_dims[2] == "image/png" else ".jpg"
    orig_name = f"original{orig_ext}"
    if chosen_path.resolve() != (out_dir / orig_name).resolve():
        shutil.copy2(chosen_path, out_dir / orig_name)

    # Save extracted PNG layers
    for old_png in out_dir.glob("layer_*.png"):
        old_png.unlink()

    labels = parse_layer_labels(layer_text, len(layer_images))
    vectors = default_motion_vectors(len(layer_images))
    layers_meta = []
    for idx, ((img_bytes, _mime), lbl, vec) in enumerate(zip(layer_images, labels, vectors)):
        fname = f"layer_{idx:02d}.png"
        (out_dir / fname).write_bytes(img_bytes)
        layers_meta.append(
            {
                "index": idx,
                "file": fname,
                "label": lbl,
                "background": "opaque" if idx == 0 else "transparent",
                "vector": {"vx": vec["vx"], "vy": vec["vy"], "scale": vec["scale"], "rot": vec["rot"]},
                "vertical": vec["vert"],
                "pointerDepth": vec["ptr"],
            }
        )
        print(f"  Saved {fname} ({len(img_bytes)} bytes) - {lbl}")

    # Pass 2: 3D surface-normal map
    normal_file: str | None = None
    if not args.skip_normals:
        print(f"Pass 2: generating pixel-aligned 3D surface-normal map ({chosen_aspect}, {args.image_size})...")
        try:
            normal_bytes = call_nb3_normals(
                client, chosen_bytes, chosen_dims[2], chosen_aspect, args.image_size
            )
            if normal_bytes:
                normal_file = "normal_map.png"
                (out_dir / normal_file).write_bytes(normal_bytes)
                print(f"  Saved {normal_file} ({len(normal_bytes)} bytes)")
            else:
                print("[warn] Pass 2 returned 0 images; continuing without normal map.", file=sys.stderr)
        except Exception as exc:
            print(f"[warn] Pass 2 failed: {exc}; continuing without normal map.", file=sys.stderr)

    if chosen_label == "synthetic":
        src_info = {
            "title": "Synthetic 1940s Salon Study",
            "film": "Generated Golden Age Still",
            "year": "1940s",
            "cast": "NB3 synthetic fallback",
            "license": "Generated via Gemini Nano Banana 3",
            "pageUrl": None,
        }
    else:
        src_info = resolve_title_for_file(chosen_path, source_meta)

    manifest = {
        "packId": out_dir.name,
        "mode": "nb3_live",
        "displayName": f"NB3 Live: {src_info.get('title', chosen_path.name)}",
        "width": chosen_dims[0],
        "height": chosen_dims[1],
        "aspectRatio": chosen_aspect,
        "originalFile": orig_name,
        "normalMap": normal_file,
        "source": src_info,
        "model": NB3_MODEL,
        "imageSize": args.image_size,
        "titleSandwich": derive_title_sandwich(src_info, len(layers_meta)),
        "layers": layers_meta,
    }
    manifest_path = out_dir / "manifest.json"
    manifest_path.write_text(json.dumps(manifest, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(f"\nDone! Wrote {manifest_path}")
    return 0


def write_png_rgba(path: Path, width: int, height: int, rgba_bytes: bytes) -> None:
    """Write a valid 8-bit RGBA PNG using Python stdlib only."""

    def chunk(tag: bytes, payload: bytes) -> bytes:
        crc = zlib.crc32(tag + payload) & 0xFFFFFFFF
        return struct.pack(">I", len(payload)) + tag + payload + struct.pack(">I", crc)

    stride = width * 4
    raw_scanlines = b"".join(
        b"\x00" + rgba_bytes[y * stride : (y + 1) * stride] for y in range(height)
    )
    compressed = zlib.compress(raw_scanlines, level=6)
    ihdr = struct.pack(">IIBBBBB", width, height, 8, 6, 0, 0, 0)
    png = b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", ihdr) + chunk(b"IDAT", compressed) + chunk(b"IEND", b"")
    path.write_bytes(png)


def decode_jpeg_rgb(path: Path) -> tuple[int, int, Any]:
    """Decode a JPEG file to an (H, W, 3) uint8 numpy array via system libturbojpeg."""
    import ctypes
    import ctypes.util
    import numpy as np

    lib_name = ctypes.util.find_library("turbojpeg")
    if not lib_name:
        raise RuntimeError("libturbojpeg is not installed; cannot decode JPEG natively.")
    tj = ctypes.CDLL(lib_name)

    tj.tjInitDecompress.restype = ctypes.c_void_p
    tj.tjDestroy.argtypes = [ctypes.c_void_p]
    tj.tjDecompressHeader3.argtypes = [
        ctypes.c_void_p,
        ctypes.c_char_p,
        ctypes.c_ulong,
        ctypes.POINTER(ctypes.c_int),
        ctypes.POINTER(ctypes.c_int),
        ctypes.POINTER(ctypes.c_int),
        ctypes.POINTER(ctypes.c_int),
    ]
    tj.tjDecompress2.argtypes = [
        ctypes.c_void_p,
        ctypes.c_char_p,
        ctypes.c_ulong,
        ctypes.c_void_p,
        ctypes.c_int,
        ctypes.c_int,
        ctypes.c_int,
        ctypes.c_int,
        ctypes.c_int,
    ]

    jpeg_bytes = path.read_bytes()
    handle = tj.tjInitDecompress()
    if not handle:
        raise RuntimeError("tjInitDecompress failed.")
    try:
        w = ctypes.c_int()
        h = ctypes.c_int()
        subsamp = ctypes.c_int()
        colorspace = ctypes.c_int()
        rc = tj.tjDecompressHeader3(
            handle,
            jpeg_bytes,
            len(jpeg_bytes),
            ctypes.byref(w),
            ctypes.byref(h),
            ctypes.byref(subsamp),
            ctypes.byref(colorspace),
        )
        if rc != 0:
            raise RuntimeError(f"tjDecompressHeader3 failed for {path}")
        buf = np.empty((h.value, w.value, 3), dtype=np.uint8)
        # TJPF_RGB = 0
        rc = tj.tjDecompress2(
            handle,
            jpeg_bytes,
            len(jpeg_bytes),
            buf.ctypes.data_as(ctypes.c_void_p),
            w.value,
            0,
            h.value,
            0,
            0,
        )
        if rc != 0:
            raise RuntimeError(f"tjDecompress2 failed for {path}")
        return w.value, h.value, buf
    finally:
        tj.tjDestroy(handle)


def write_png_from_rgb_array(path: Path, rgb: Any) -> None:
    h, w, _ = rgb.shape
    rows = [rgb[y].tobytes() for y in range(h)]
    write_png_rgb(path, w, h, rows)


def chroma_key_bw_to_rgba(rgb: Any) -> Any:
    """Convert a B&W subject on flat #00FF00 chroma green into a clean RGBA grayscale array.

    Uses green excess (g - max(r, b)) for smooth anti-aliased alpha edges and
    desaturates surviving pixels to pure silver-gelatin luminance with zero green spill.
    """
    import numpy as np

    rf = rgb[:, :, 0].astype(np.float32)
    gf = rgb[:, :, 1].astype(np.float32)
    bf = rgb[:, :, 2].astype(np.float32)

    max_rb = np.maximum(rf, bf)
    green_excess = gf - max_rb

    # Pure white-edge soft ramp removes JPEG chroma ringing cleanly without dark outlines
    lo = 34.0
    hi = 122.0
    alpha_f = 1.0 - np.clip((green_excess - lo) / (hi - lo), 0.0, 1.0)
    # Suppress sparse chroma-compression dust below 16/255 alpha
    alpha = np.where(alpha_f * 255.0 < 16.0, 0, np.round(alpha_f * 255.0)).astype(np.uint8)

    # Pure neutral grayscale luminance from R/B so green spill never brightens edges
    luma_raw = np.clip(0.55 * rf + 0.45 * bf, 0.0, 255.0)
    # Apply anti-halo edge clamp only to darker subjects; preserve luminous white tulle/feathers
    is_dark = (luma_raw < 145.0).astype(np.float32)
    edge_factor = np.where(alpha_f < 0.99, np.clip(alpha_f * 1.12, 0.0, 1.0), 1.0)
    edge_blend = edge_factor * is_dark + (1.0 - is_dark)
    luma = np.clip(np.round(luma_raw * edge_blend), 0, 255).astype(np.uint8)

    rgba = np.empty((rgb.shape[0], rgb.shape[1], 4), dtype=np.uint8)
    rgba[:, :, 0] = luma
    rgba[:, :, 1] = luma
    rgba[:, :, 2] = luma
    rgba[:, :, 3] = alpha
    return rgba


def read_png_rgba_or_rgb(path: Path) -> tuple[int, int, int, bytes]:
    """Minimal pure-Python check for PNG IHDR metadata (returns w, h, color_type, raw_bytes)."""
    raw = path.read_bytes()
    if raw[:8] != b"\x89PNG\r\n\x1a\n":
        raise ValueError(f"Not a PNG file: {path}")
    w, h, bit_depth, color_type = struct.unpack(">IIBB", raw[16:26])
    return w, h, color_type, raw


def crop_viewfinder(arr: Any, overscan: float) -> Any:
    """Crop an overscan image (H, W, C) to its inner 100% camera viewfinder."""
    if overscan <= 0:
        return arr
    h, w = arr.shape[:2]
    crop_frac = overscan / (1.0 + 2.0 * overscan)
    dy = int(round(h * crop_frac))
    dx = int(round(w * crop_frac))
    return arr[dy : h - dy, dx : w - dx]


def pack_native_layers(
    native_dir: Path,
    out_dir: Path,
    source_path: Path,
    layer_specs: list[tuple[Path, str]],
    normal_path: Path | None,
    invert_normal_x: bool = False,
    display_name: str | None = None,
    title_override: str | None = None,
    subtitle_override: str | None = None,
    year_override: str | None = None,
    eyebrow_override: str | None = None,
    after_layer_override: int | None = None,
    use_stacked_as_original: bool = False,
    overscan: float = 0.0,
    weather: str | None = None,
) -> int:
    """Pack Antigravity native image-generator outputs into assets/nb3_live/ as RGBA PNGs + manifest."""
    import numpy as np

    out_dir.mkdir(parents=True, exist_ok=True)
    for old_png in out_dir.glob("layer_*.png"):
        old_png.unlink()

    width = 0
    height = 0
    layers_meta = []
    vectors = default_motion_vectors(len(layer_specs))
    saved_rgb_layers: list[tuple[Any, Any | None]] = []

    for idx, ((src_file, label), vec) in enumerate(zip(layer_specs, vectors)):
        if not src_file.exists():
            print(f"[error] Native layer file missing: {src_file}", file=sys.stderr)
            return 1
        dst_path = out_dir / f"layer_{idx:02d}.png"
        is_bg = idx == 0

        if src_file.suffix.lower() in (".jpg", ".jpeg"):
            w, h, rgb = decode_jpeg_rgb(src_file)
            if idx == 0:
                width, height = w, h
            if is_bg:
                write_png_from_rgb_array(dst_path, rgb)
                saved_rgb_layers.append((rgb, None))
                print(f"  Packed layer_{idx:02d}.png ({w}x{h}, opaque RGB) - {label}")
            else:
                rgba = chroma_key_bw_to_rgba(rgb)
                write_png_rgba(dst_path, w, h, rgba.tobytes())
                saved_rgb_layers.append((rgba[:, :, :3], rgba[:, :, 3]))
                transparent_pct = float((rgba[:, :, 3] == 0).mean() * 100.0)
                print(
                    f"  Packed layer_{idx:02d}.png ({w}x{h}, RGBA, {transparent_pct:.1f}% transparent) - {label}"
                )
        else:
            w, h, color_type, raw = read_png_rgba_or_rgb(src_file)
            if idx == 0:
                width, height = w, h
            shutil.copy2(src_file, dst_path)
            print(
                f"  Copied layer_{idx:02d}.png ({w}x{h}, PNG color_type={color_type}) - {label}"
            )

        layers_meta.append(
            {
                "index": idx,
                "file": dst_path.name,
                "label": label,
                "background": "opaque" if is_bg else "transparent",
                "vector": {
                    "vx": vec["vx"],
                    "vy": vec["vy"],
                    "scale": vec["scale"],
                    "rot": vec["rot"],
                },
                "vertical": vec["vert"],
                "pointerDepth": vec["ptr"],
                "zDepth": vec["z"],
            }
        )

    # Normal map processing (cropped to exact inner 100% viewfinder when overscan > 0)
    normal_file: str | None = None
    if normal_path and normal_path.exists():
        dst_norm = out_dir / "normal_map.png"
        if normal_path.suffix.lower() in (".jpg", ".jpeg"):
            nw, nh, nrgb = decode_jpeg_rgb(normal_path)
            if invert_normal_x:
                nrgb = nrgb.copy()
                nrgb[:, :, 0] = 255 - nrgb[:, :, 0]
            if overscan > 0:
                nrgb = np.ascontiguousarray(crop_viewfinder(nrgb, overscan))
                nh, nw = nrgb.shape[:2]
            write_png_from_rgb_array(dst_norm, nrgb)
            print(
                f"  Packed normal_map.png ({nw}x{nh}, RGB, invert_x={invert_normal_x}, overscan={overscan:.3f})"
            )
        else:
            shutil.copy2(normal_path, dst_norm)
            print(f"  Copied normal_map.png from {normal_path.name}")
        normal_file = "normal_map.png"

    # Also save a flattened stacked composite from the packed layers for exact 1:1 visual audit
    view_w, view_h = width, height
    if saved_rgb_layers and saved_rgb_layers[0][0] is not None:
        comp = saved_rgb_layers[0][0].astype(np.float32)
        for fg_rgb, fg_a in saved_rgb_layers[1:]:
            if fg_a is None:
                continue
            af = (fg_a.astype(np.float32) / 255.0)[:, :, None]
            comp = fg_rgb.astype(np.float32) * af + comp * (1.0 - af)
        comp_u8 = np.clip(np.round(comp), 0, 255).astype(np.uint8)
        if overscan > 0:
            write_png_from_rgb_array(out_dir / "stacked_check_overscan.png", comp_u8)
            comp_inner = np.ascontiguousarray(crop_viewfinder(comp_u8, overscan))
            view_h, view_w = comp_inner.shape[:2]
            write_png_from_rgb_array(out_dir / "stacked_check.png", comp_inner)
            print(
                f"  Wrote stacked_check_overscan.png ({width}x{height}) and inner stacked_check.png ({view_w}x{view_h})"
            )
        else:
            write_png_from_rgb_array(out_dir / "stacked_check.png", comp_u8)
            print(f"  Wrote stacked_check.png ({width}x{height}) for registration audit")

    orig_name = "original.jpg"
    if use_stacked_as_original and (out_dir / "stacked_check.png").exists():
        orig_name = "stacked_check.png"
    elif source_path.exists():
        shutil.copy2(source_path, out_dir / orig_name)

    source_meta = load_source_meta()
    src_info = resolve_title_for_file(source_path, source_meta)
    aspect = nearest_aspect_ratio(view_w, view_h)
    title_cfg = derive_title_sandwich(src_info, len(layers_meta))
    if title_override:
        title_cfg["title"] = title_override
    if subtitle_override:
        title_cfg["subtitle"] = subtitle_override
    if year_override:
        title_cfg["year"] = year_override
    if eyebrow_override:
        title_cfg["eyebrow"] = eyebrow_override
    if after_layer_override is not None:
        title_cfg["afterLayerIndex"] = max(0, min(len(layers_meta) - 1, after_layer_override))

    manifest = {
        "packId": out_dir.name,
        "mode": "nb3_live",
        "displayName": display_name or f"NB3 Native: {src_info.get('title', source_path.name)}",
        "width": view_w,
        "height": view_h,
        "aspectRatio": aspect,
        "originalFile": orig_name,
        "normalMap": normal_file,
        "source": src_info,
        "model": "Antigravity Native Nano Banana (image-generator)",
        "imageSize": f"{width}x{height}" if overscan > 0 else f"{view_w}x{view_h}",
        "titleSandwich": title_cfg,
        "layers": layers_meta,
    }
    if overscan > 0:
        manifest["overscan"] = round(overscan, 4)
        manifest["overscanImageSize"] = f"{width}x{height}"
    if weather:
        manifest["weather"] = weather
    manifest_path = out_dir / "manifest.json"
    manifest_path.write_text(
        json.dumps(manifest, indent=2, ensure_ascii=False) + "\n", encoding="utf-8"
    )
    print(f"\nPacked native live pack! Wrote {manifest_path}")
    return 0


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Slice a classic B&W still into registered parallax layers + 3D normals with Nano Banana 3."
    )
    parser.add_argument(
        "--input",
        type=Path,
        default=ASSETS_DIR / "source" / "primary.jpg",
        help="Primary source image path.",
    )
    parser.add_argument(
        "--fallback-input",
        type=Path,
        default=ASSETS_DIR / "source" / "fallback.jpg",
        help="Alternate public-domain still tried if primary triggers a likeness/safety refusal.",
    )
    parser.add_argument(
        "--no-synthetic-fallback",
        action="store_true",
        help="Disable NB3 synthetic 1940s B&W still fallback if both real stills are blocked.",
    )
    parser.add_argument(
        "--out-dir",
        type=Path,
        default=ASSETS_DIR / "nb3_live",
        help="Output folder for layers, normal map, and manifest.json.",
    )
    parser.add_argument(
        "--layers",
        type=int,
        default=5,
        help="Requested layer count (clamped to 3..6).",
    )
    parser.add_argument(
        "--image-size",
        choices=["1K", "2K", "4K"],
        default="2K",
        help="Nano Banana 3 output resolution.",
    )
    parser.add_argument(
        "--skip-normals",
        action="store_true",
        help="Skip Pass 2 (3D surface-normal map).",
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Print redacted v1beta request payloads without calling the Gemini API.",
    )
    parser.add_argument(
        "--build-demo",
        action="store_true",
        help="Generate offline 5-layer silver-gelatin Art Deco demo fixture in assets/demo/.",
    )
    parser.add_argument(
        "--pack-native",
        action="store_true",
        help="Convert Antigravity native image-generator JPEGs into RGBA PNGs + manifest.json.",
    )
    parser.add_argument(
        "--native-layer",
        action="append",
        default=[],
        help="Repeatable '<path>::<label>' pair ordered back-to-front (Layer 0 = opaque background).",
    )
    parser.add_argument(
        "--native-normal",
        type=Path,
        default=None,
        help="Path to native generated normal map image.",
    )
    parser.add_argument(
        "--invert-normal-x",
        action="store_true",
        help="Flip the Red (+X) channel of the normal map (R = 255 - R).",
    )
    parser.add_argument("--display-name", type=str, default=None, help="Custom pack display name.")
    parser.add_argument("--title", type=str, default=None, help="Sandwiched headline override.")
    parser.add_argument("--subtitle", type=str, default=None, help="Sandwiched subtitle override.")
    parser.add_argument("--year", type=str, default=None, help="Sandwiched year override.")
    parser.add_argument("--eyebrow", type=str, default=None, help="Sandwiched eyebrow override.")
    parser.add_argument("--after-layer", type=int, default=None, help="Default layer index after which title sits.")
    parser.add_argument(
        "--use-stacked-original",
        action="store_true",
        help="Set stacked_check.png as originalFile for exact aspect-matched A/B inspection.",
    )
    parser.add_argument(
        "--overscan",
        type=float,
        default=0.0,
        help="Fractional overscan padding per side (e.g., 0.14 = 128%% virtual soundstage).",
    )
    parser.add_argument(
        "--weather",
        type=str,
        default=None,
        help="Optional atmospheric weather preset (e.g., 'snow').",
    )
    args = parser.parse_args()
    args.layers = max(3, min(6, args.layers))
    return args


def main() -> int:
    args = parse_args()
    if args.build_demo:
        build_demo_fixture()
        return 0
    if args.pack_native:
        if not args.native_layer:
            print("[error] --pack-native requires at least one --native-layer <path>::<label>.", file=sys.stderr)
            return 2
        specs: list[tuple[Path, str]] = []
        for idx, item in enumerate(args.native_layer):
            if "::" in item:
                p_str, lbl = item.split("::", 1)
            else:
                p_str, lbl = item, f"Layer {idx}"
            specs.append((Path(p_str), lbl.strip()))
        return pack_native_layers(
            native_dir=specs[0][0].parent,
            out_dir=args.out_dir,
            source_path=args.input,
            layer_specs=specs,
            normal_path=args.native_normal,
            invert_normal_x=args.invert_normal_x,
            display_name=args.display_name,
            title_override=args.title,
            subtitle_override=args.subtitle,
            year_override=args.year,
            eyebrow_override=args.eyebrow,
            after_layer_override=args.after_layer,
            use_stacked_as_original=args.use_stacked_original,
            overscan=max(0.0, min(0.35, args.overscan)),
            weather=args.weather,
        )
    if args.dry_run:
        return print_dry_run(
            args.input, args.layers, args.image_size, args.skip_normals, args.out_dir
        )
    return run_live(args)


if __name__ == "__main__":
    raise SystemExit(main())
