#!/usr/bin/env python3
"""Build a production-optimized, 100% static release bundle in ./dist/.

Zero third-party Python installs required: uses stdlib + numpy + system libturbojpeg.
- Opaque B&W background plates, original references, thumbs, and OG card -> JPEG (4:2:0, q=90)
- Tangent-space RGB 3D normal maps -> JPEG (4:4:4 zero chroma subsampling, q=92)
- Transparent foreground RGBA cutouts -> lossless PNG with vectorized Sub/Up/Paeth filter + zlib level 9
- Writes ./dist/assets/packs.json, ./dist/og-preview.jpg (1200x630), and ./dist/_headers
"""

from __future__ import annotations

import ctypes
import ctypes.util
import json
import shutil
import struct
import zlib
from pathlib import Path
from typing import Any

import numpy as np

BASE_DIR = Path(__file__).resolve().parent
ASSETS_DIR = BASE_DIR / "assets"
DIST_DIR = BASE_DIR / "dist"

SCENE_MAP: list[tuple[str, str]] = [
    ("scene_09_bedford_falls_snow", "bedford-falls-christmas"),
    ("scene_01_noir_hd", "nocturne"),
    ("nb3_live", "indiscreet"),
    ("scene_07_stranger_clock", "the-stranger"),
    ("scene_06_kane_xanadu", "citizen-kane"),
    ("scene_05_rebecca", "rebecca"),
    ("scene_08_double_indemnity", "double-indemnity"),
    ("scene_03_swing_time", "swing-time"),
    ("scene_02_toast_of_ny", "toast-of-new-york"),
]

# libturbojpeg subsampling constants
TJSAMP_444 = 0
TJSAMP_420 = 2
TJPF_RGB = 0


def _load_turbojpeg() -> ctypes.CDLL:
    lib_name = ctypes.util.find_library("turbojpeg")
    if not lib_name:
        raise RuntimeError("libturbojpeg.so.0 not found on this system.")
    tj = ctypes.CDLL(lib_name)
    tj.tjInitCompress.restype = ctypes.c_void_p
    tj.tjInitDecompress.restype = ctypes.c_void_p
    tj.tjDestroy.argtypes = [ctypes.c_void_p]
    tj.tjFree.argtypes = [ctypes.c_void_p]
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
    tj.tjCompress2.argtypes = [
        ctypes.c_void_p,
        ctypes.c_void_p,
        ctypes.c_int,
        ctypes.c_int,
        ctypes.c_int,
        ctypes.c_int,
        ctypes.POINTER(ctypes.c_void_p),
        ctypes.POINTER(ctypes.c_ulong),
        ctypes.c_int,
        ctypes.c_int,
        ctypes.c_int,
    ]
    return tj


TJ = _load_turbojpeg()


def encode_jpeg_rgb(rgb: np.ndarray, quality: int = 90, subsamp: int = TJSAMP_420) -> bytes:
    """Encode an (H, W, 3) uint8 contiguous RGB numpy array to JPEG bytes."""
    arr = np.ascontiguousarray(rgb, dtype=np.uint8)
    h, w, c = arr.shape
    assert c == 3
    handle = TJ.tjInitCompress()
    if not handle:
        raise RuntimeError("tjInitCompress failed.")
    out_buf = ctypes.c_void_p()
    out_size = ctypes.c_ulong(0)
    try:
        rc = TJ.tjCompress2(
            handle,
            arr.ctypes.data_as(ctypes.c_void_p),
            w,
            w * 3,
            h,
            TJPF_RGB,
            ctypes.byref(out_buf),
            ctypes.byref(out_size),
            subsamp,
            quality,
            0,
        )
        if rc != 0:
            raise RuntimeError(f"tjCompress2 failed with code {rc}")
        return ctypes.string_at(out_buf.value, out_size.value)
    finally:
        if out_buf.value:
            TJ.tjFree(out_buf)
        TJ.tjDestroy(handle)


def _paeth_vec(a: np.ndarray, b: np.ndarray, c: np.ndarray) -> np.ndarray:
    a16 = a.astype(np.int16)
    b16 = b.astype(np.int16)
    c16 = c.astype(np.int16)
    p = a16 + b16 - c16
    pa = np.abs(p - a16)
    pb = np.abs(p - b16)
    pc = np.abs(p - c16)
    return np.where((pa <= pb) & (pa <= pc), a, np.where(pb <= pc, b, c)).astype(np.uint8)


def decode_png(path: Path) -> tuple[int, int, int, np.ndarray]:
    """Decode an 8-bit non-interlaced RGB (color_type=2) or RGBA (color_type=6) PNG."""
    raw = path.read_bytes()
    if raw[:8] != b"\x89PNG\r\n\x1a\n":
        raise ValueError(f"Not a PNG file: {path}")
    pos = 8
    idat_parts: list[bytes] = []
    width = height = bit_depth = color_type = interlace = 0
    while pos < len(raw):
        length = struct.unpack(">I", raw[pos : pos + 4])[0]
        ctype = raw[pos + 4 : pos + 8]
        cdata = raw[pos + 8 : pos + 8 + length]
        pos += 12 + length
        if ctype == b"IHDR":
            width, height, bit_depth, color_type, _comp, _filt, interlace = struct.unpack(
                ">IIBBBBB", cdata
            )
            if bit_depth != 8 or interlace != 0 or color_type not in (2, 6):
                raise ValueError(
                    f"Unsupported PNG format in {path}: bit={bit_depth}, ct={color_type}, int={interlace}"
                )
        elif ctype == b"IDAT":
            idat_parts.append(cdata)
        elif ctype == b"IEND":
            break

    bpp = 4 if color_type == 6 else 3
    stride = width * bpp
    decomp = zlib.decompress(b"".join(idat_parts))
    rows = np.frombuffer(decomp, dtype=np.uint8).reshape((height, stride + 1))
    out = np.empty((height, stride), dtype=np.uint8)
    prev = np.zeros(stride, dtype=np.uint8)

    for y in range(height):
        ftype = int(rows[y, 0])
        src = rows[y, 1:]
        if ftype == 0:
            recon = src.copy()
        elif ftype == 1:
            recon = src.copy()
            for x in range(bpp, stride):
                recon[x] = (int(recon[x]) + int(recon[x - bpp])) & 0xFF
        elif ftype == 2:
            recon = ((src.astype(np.uint16) + prev.astype(np.uint16)) & 0xFF).astype(np.uint8)
        elif ftype == 3:
            recon = np.empty(stride, dtype=np.uint8)
            for x in range(stride):
                a = int(recon[x - bpp]) if x >= bpp else 0
                b = int(prev[x])
                recon[x] = (int(src[x]) + ((a + b) >> 1)) & 0xFF
        elif ftype == 4:
            recon = np.empty(stride, dtype=np.uint8)
            for x in range(stride):
                a = int(recon[x - bpp]) if x >= bpp else 0
                b = int(prev[x])
                c = int(prev[x - bpp]) if x >= bpp else 0
                p = a + b - c
                pa, pb, pc = abs(p - a), abs(p - b), abs(p - c)
                pr = a if (pa <= pb and pa <= pc) else (b if pb <= pc else c)
                recon[x] = (int(src[x]) + pr) & 0xFF
        else:
            raise ValueError(f"Unknown PNG filter {ftype} in {path}")
        out[y] = recon
        prev = recon

    return width, height, color_type, out.reshape((height, width, bpp))


def encode_png_rgba_opt(rgba: np.ndarray) -> bytes:
    """Write a highly compressed lossless 8-bit RGBA PNG using Paeth filtering + zlib level 9."""
    arr = np.ascontiguousarray(rgba, dtype=np.uint8)
    h, w, c = arr.shape
    assert c == 4
    stride = w * 4
    flat = arr.reshape((h, stride))

    # Vectorized Up/Sub/Paeth candidate selection per row for compact lossless output
    prev_rows = np.zeros_like(flat)
    prev_rows[1:] = flat[:-1]
    left = np.zeros_like(flat)
    left[:, 4:] = flat[:, :-4]
    up_left = np.zeros_like(flat)
    up_left[1:, 4:] = flat[:-1, :-4]

    f_sub = (flat.astype(np.int16) - left.astype(np.int16)).astype(np.uint8)
    f_up = (flat.astype(np.int16) - prev_rows.astype(np.int16)).astype(np.uint8)
    pred_paeth = _paeth_vec(left, prev_rows, up_left)
    f_paeth = (flat.astype(np.int16) - pred_paeth.astype(np.int16)).astype(np.uint8)

    def score_rows(buf: np.ndarray) -> np.ndarray:
        signed = buf.astype(np.int8).astype(np.int16)
        return np.abs(signed).sum(axis=1)

    s_none = score_rows(flat)
    s_sub = score_rows(f_sub)
    s_up = score_rows(f_up)
    s_paeth = score_rows(f_paeth)

    packed = np.empty((h, stride + 1), dtype=np.uint8)
    for y in range(h):
        best_idx = int(np.argmin((s_none[y], s_sub[y], s_up[y], s_paeth[y])))
        if best_idx == 0:
            packed[y, 0] = 0
            packed[y, 1:] = flat[y]
        elif best_idx == 1:
            packed[y, 0] = 1
            packed[y, 1:] = f_sub[y]
        elif best_idx == 2:
            packed[y, 0] = 2
            packed[y, 1:] = f_up[y]
        else:
            packed[y, 0] = 4
            packed[y, 1:] = f_paeth[y]

    compressed = zlib.compress(packed.tobytes(), level=9)

    def chunk(tag: bytes, payload: bytes) -> bytes:
        crc = zlib.crc32(tag + payload) & 0xFFFFFFFF
        return struct.pack(">I", len(payload)) + tag + payload + struct.pack(">I", crc)

    ihdr = struct.pack(">IIBBBBB", w, h, 8, 6, 0, 0, 0)
    return b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", ihdr) + chunk(b"IDAT", compressed) + chunk(b"IEND", b"")


def resize_bilinear(rgb: np.ndarray, out_w: int, out_h: int) -> np.ndarray:
    """Fast vectorized bilinear resize using numpy."""
    in_h, in_w, ch = rgb.shape
    ys = np.linspace(0, in_h - 1, out_h, dtype=np.float32)
    xs = np.linspace(0, in_w - 1, out_w, dtype=np.float32)
    y0 = np.floor(ys).astype(np.int32)
    x0 = np.floor(xs).astype(np.int32)
    y1 = np.minimum(y0 + 1, in_h - 1)
    x1 = np.minimum(x0 + 1, in_w - 1)
    wy = (ys - y0)[:, None, None]
    wx = (xs - x0)[None, :, None]

    top = rgb[y0][:, x0].astype(np.float32) * (1 - wx) + rgb[y0][:, x1].astype(np.float32) * wx
    bot = rgb[y1][:, x0].astype(np.float32) * (1 - wx) + rgb[y1][:, x1].astype(np.float32) * wx
    return np.clip(np.round(top * (1 - wy) + bot * wy), 0, 255).astype(np.uint8)


def center_crop_to_aspect(rgb: np.ndarray, target_w: int, target_h: int) -> np.ndarray:
    in_h, in_w, _ = rgb.shape
    in_ar = in_w / in_h
    tgt_ar = target_w / target_h
    if in_ar > tgt_ar:
        new_w = int(round(in_h * tgt_ar))
        x0 = (in_w - new_w) // 2
        cropped = rgb[:, x0 : x0 + new_w]
    else:
        new_h = int(round(in_w / tgt_ar))
        y0 = (in_h - new_h) // 2
        cropped = rgb[y0 : y0 + new_h, :]
    return resize_bilinear(cropped, target_w, target_h)


def build_app_icon_png(size: int) -> bytes:
    """Generate a darkroom-obsidian icon with overlapping brass and ivory multiplane frames."""
    arr = np.zeros((size, size, 4), dtype=np.uint8)
    arr[:, :, 0] = 8
    arr[:, :, 1] = 8
    arr[:, :, 2] = 10
    arr[:, :, 3] = 255

    def stroke_rect(x0: float, y0: float, x1: float, y1: float, thickness: int, color: tuple[int, int, int]) -> None:
        ix0, iy0 = int(round(x0 * size)), int(round(y0 * size))
        ix1, iy1 = int(round(x1 * size)), int(round(y1 * size))
        t = max(2, thickness)
        arr[iy0 : iy0 + t, ix0:ix1, :3] = color
        arr[iy1 - t : iy1, ix0:ix1, :3] = color
        arr[iy0:iy1, ix0 : ix0 + t, :3] = color
        arr[iy0:iy1, ix1 - t : ix1, :3] = color

    # Subtle outer vignette border
    stroke_rect(0.06, 0.06, 0.94, 0.94, int(round(size * 0.016)), (34, 32, 29))
    # Rear brass frame
    stroke_rect(0.16, 0.22, 0.72, 0.68, int(round(size * 0.048)), (201, 168, 106))
    # Fill foreground ivory frame interior to occlude rear brass cleanly
    fx0, fy0, fx1, fy1 = int(round(0.28 * size)), int(round(0.32 * size)), int(round(0.84 * size)), int(round(0.78 * size))
    arr[fy0:fy1, fx0:fx1, :3] = (8, 8, 10)
    # Front warm-ivory frame
    stroke_rect(0.28, 0.32, 0.84, 0.78, int(round(size * 0.048)), (236, 231, 220))
    return encode_png_rgba_opt(arr)


def fmt_mb(n_bytes: int) -> str:
    return f"{n_bytes / (1024 * 1024):.2f} MB"


def fmt_kb(n_bytes: int) -> str:
    return f"{n_bytes / 1024:.0f} KB"


def build_dist() -> int:
    if DIST_DIR.exists():
        shutil.rmtree(DIST_DIR)
    (DIST_DIR / "assets").mkdir(parents=True, exist_ok=True)

    # Copy core static frontend files
    for fname in ("index.html", "styles.css", "app.js"):
        shutil.copy2(BASE_DIR / fname, DIST_DIR / fname)

    # Cloudflare Workers Static Assets caching & security headers
    headers_txt = (
        "/assets/*\n"
        "  Cache-Control: public, max-age=31536000, immutable\n\n"
        "/index.html\n"
        "  Cache-Control: public, max-age=0, must-revalidate\n\n"
        "/*\n"
        "  X-Content-Type-Options: nosniff\n"
        "  Referrer-Policy: strict-origin-when-cross-origin\n"
    )
    (DIST_DIR / "_headers").write_text(headers_txt, encoding="utf-8")

    # Build 1200x630 OpenGraph preview card from Bedford Falls Christmas Eve Snow (native 16:9 hero still)
    hero_stack_path = ASSETS_DIR / "scene_09_bedford_falls_snow" / "stacked_check.png"
    _, _, _, hero_rgb = decode_png(hero_stack_path)
    og_rgb = center_crop_to_aspect(hero_rgb, 1200, 630)
    og_bytes = encode_jpeg_rgb(og_rgb, quality=90, subsamp=TJSAMP_420)
    (DIST_DIR / "og-preview.jpg").write_bytes(og_bytes)

    # Build installable PWA manifest & crisp multiplane PNG icons
    icon_192 = build_app_icon_png(192)
    icon_512 = build_app_icon_png(512)
    (DIST_DIR / "icon-192.png").write_bytes(icon_192)
    (DIST_DIR / "icon-512.png").write_bytes(icon_512)
    manifest_obj = {
        "name": "TCM Golden Age Multiplane Showcase",
        "short_name": "NB3 Layers",
        "description": "Interactive frame-breaking 3D parallax, live editable typography, and WebGL normal-map noir relighting.",
        "start_url": "./",
        "display": "standalone",
        "background_color": "#08080a",
        "theme_color": "#08080a",
        "icons": [
            {"src": "./icon-192.png", "sizes": "192x192", "type": "image/png", "purpose": "any"},
            {"src": "./icon-512.png", "sizes": "512x512", "type": "image/png", "purpose": "any"},
        ],
    }
    manifest_bytes = (json.dumps(manifest_obj, indent=2) + "\n").encode("utf-8")
    (DIST_DIR / "manifest.webmanifest").write_bytes(manifest_bytes)

    total_src = 0
    total_dst = len(og_bytes) + len(icon_192) + len(icon_512) + len(manifest_bytes)
    packs_out: list[dict[str, Any]] = []

    print("== Building Optimized Static Bundle (./dist/) ==")
    print(f"  og-preview.jpg: {fmt_kb(len(og_bytes))} (1200x630)")

    for src_folder, slug in SCENE_MAP:
        src_dir = ASSETS_DIR / src_folder
        dst_dir = DIST_DIR / "assets" / slug
        dst_dir.mkdir(parents=True, exist_ok=True)

        manifest = json.loads((src_dir / "manifest.json").read_text(encoding="utf-8"))
        scene_src = 0
        scene_dst = 0
        new_layers = []

        for lyr in manifest["layers"]:
            in_path = src_dir / lyr["file"]
            scene_src += in_path.stat().st_size
            w, h, ct, arr = decode_png(in_path)
            out_lyr = dict(lyr)

            if lyr["index"] == 0 and ct == 2:
                # Opaque background plate -> crisp 4:2:0 JPEG
                out_name = Path(lyr["file"]).stem + ".jpg"
                enc = encode_jpeg_rgb(arr, quality=90, subsamp=TJSAMP_420)
                (dst_dir / out_name).write_bytes(enc)
                out_lyr["file"] = out_name
                scene_dst += len(enc)
            else:
                # Transparent foreground cutout -> lossless optimized RGBA PNG
                out_name = Path(lyr["file"]).stem + ".png"
                enc = encode_png_rgba_opt(arr)
                (dst_dir / out_name).write_bytes(enc)
                out_lyr["file"] = out_name
                scene_dst += len(enc)
            new_layers.append(out_lyr)

        # Normal map -> 4:4:4 JPEG (zero chroma subsampling preserves exact tangent vectors!)
        norm_out = None
        if manifest.get("normalMap"):
            np_in = src_dir / manifest["normalMap"]
            scene_src += np_in.stat().st_size
            _, _, nct, narr = decode_png(np_in)
            nrgb = narr[:, :, :3] if nct == 6 else narr
            norm_bytes = encode_jpeg_rgb(nrgb, quality=92, subsamp=TJSAMP_444)
            norm_out = "normal_map.jpg"
            (dst_dir / norm_out).write_bytes(norm_bytes)
            scene_dst += len(norm_bytes)

        # Reference composite + filmstrip thumbnail from stacked_check.png
        stack_in = src_dir / "stacked_check.png"
        scene_src += stack_in.stat().st_size
        sw, sh, sct, sarr = decode_png(stack_in)
        srgb = sarr[:, :, :3] if sct == 6 else sarr
        orig_bytes = encode_jpeg_rgb(srgb, quality=90, subsamp=TJSAMP_420)
        (dst_dir / "original.jpg").write_bytes(orig_bytes)
        scene_dst += len(orig_bytes)

        thumb_w = 320
        thumb_h = max(1, int(round(sh * (thumb_w / sw))))
        thumb_rgb = resize_bilinear(srgb, thumb_w, thumb_h)
        thumb_bytes = encode_jpeg_rgb(thumb_rgb, quality=84, subsamp=TJSAMP_420)
        (dst_dir / "thumb.jpg").write_bytes(thumb_bytes)
        scene_dst += len(thumb_bytes)

        out_manifest = {
            **manifest,
            "packId": slug,
            "baseUrl": f"./assets/{slug}",
            "thumbUrl": f"./assets/{slug}/thumb.jpg",
            "originalFile": "original.jpg",
            "normalMap": norm_out,
            "layers": new_layers,
        }
        (dst_dir / "manifest.json").write_text(
            json.dumps(out_manifest, indent=2, ensure_ascii=False) + "\n", encoding="utf-8"
        )
        packs_out.append(out_manifest)
        total_src += scene_src
        total_dst += scene_dst
        pct = (1.0 - scene_dst / max(scene_src, 1)) * 100.0
        print(f"  {slug:18s}: {fmt_mb(scene_src)} -> {fmt_mb(scene_dst)} (-{pct:.1f}%)")

    # Combined static packs index
    packs_index = {
        "packs": packs_out,
        "activeDefault": packs_out[0]["packId"] if packs_out else None,
    }
    (DIST_DIR / "assets" / "packs.json").write_text(
        json.dumps(packs_index, indent=2, ensure_ascii=False) + "\n", encoding="utf-8"
    )

    total_pct = (1.0 - total_dst / max(total_src, 1)) * 100.0
    print(f"\nTOTAL: {fmt_mb(total_src)} -> {fmt_mb(total_dst)} (-{total_pct:.1f}% saved)")
    return 0


if __name__ == "__main__":
    raise SystemExit(build_dist())
