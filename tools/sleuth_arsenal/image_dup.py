"""Fast Local Image-Panel Duplication Screener.

Implements:
  1. Perceptual hashing (64-bit dHash) with horizontal/vertical flip and 90/180/270
     rotation invariance across extracted figure panels.
  2. Vectorized sliding-window Normalized Cross-Correlation (NCC, r >= 0.90) on
     high-variance patches (std >= 8.0) both across images and within a single
     multi-panel figure (including horizontal/vertical flips).

Uses PIL when installed, with a built-in pure-Python + numpy PNG/PGM/PPM fallback
decoder so it runs in zero-PIL environments. Safe under `python3 -O` (`ast.Assert == 0`).
"""

from __future__ import annotations

import struct
import zlib
from pathlib import Path
from typing import Any

import numpy as np

try:
    from PIL import Image as _PILImage  # type: ignore[import-not-found]
except ImportError:
    _PILImage = None

IMAGE_EXTENSIONS: frozenset[str] = frozenset(
    {".png", ".jpg", ".jpeg", ".bmp", ".tif", ".tiff", ".webp", ".pgm", ".ppm"}
)


# ---------------------------------------------------------------------------
# Pure-Python PNG / PGM / PPM Fallback Loader & Writer (Zero PIL Required)
# ---------------------------------------------------------------------------


def _paeth_predictor(a: int, b: int, c: int) -> int:
    p = a + b - c
    pa = abs(p - a)
    pb = abs(p - b)
    pc = abs(p - c)
    if pa <= pb and pa <= pc:
        return a
    if pb <= pc:
        return b
    return c


def _decode_png_grayscale(raw: bytes) -> np.ndarray:
    if raw[:8] != b"\x89PNG\r\n\x1a\n":
        raise ValueError("Invalid PNG signature")
    pos = 8
    width = height = bit_depth = color_type = 0
    idat_chunks: list[bytes] = []
    while pos + 8 <= len(raw):
        length = struct.unpack(">I", raw[pos : pos + 4])[0]
        ctype = raw[pos + 4 : pos + 8]
        data = raw[pos + 8 : pos + 8 + length]
        pos += 12 + length
        if ctype == b"IHDR":
            width, height, bit_depth, color_type, comp, filt, interlace = struct.unpack(
                ">IIBBBBB", data
            )
            if bit_depth != 8 or comp != 0 or filt != 0 or interlace != 0:
                raise ValueError("Unsupported PNG mode in built-in fallback decoder")
        elif ctype == b"IDAT":
            idat_chunks.append(data)
        elif ctype == b"IEND":
            break

    channels_map = {0: 1, 2: 3, 4: 2, 6: 4}
    if color_type not in channels_map or width <= 0 or height <= 0:
        raise ValueError(f"Unsupported PNG color_type={color_type}")
    bpp = channels_map[color_type]
    stride = width * bpp
    decompressed = zlib.decompress(b"".join(idat_chunks))

    out = bytearray(height * stride)
    src_pos = 0
    for y in range(height):
        ftype = decompressed[src_pos]
        src_pos += 1
        row_off = y * stride
        prev_off = (y - 1) * stride
        for i in range(stride):
            x = decompressed[src_pos + i]
            a = out[row_off + i - bpp] if i >= bpp else 0
            b = out[prev_off + i] if y > 0 else 0
            c = out[prev_off + i - bpp] if (y > 0 and i >= bpp) else 0
            if ftype == 0:
                val = x
            elif ftype == 1:
                val = (x + a) & 0xFF
            elif ftype == 2:
                val = (x + b) & 0xFF
            elif ftype == 3:
                val = (x + ((a + b) >> 1)) & 0xFF
            elif ftype == 4:
                val = (x + _paeth_predictor(a, b, c)) & 0xFF
            else:
                raise ValueError(f"Unknown PNG filter type {ftype}")
            out[row_off + i] = val
        src_pos += stride

    arr = np.frombuffer(bytes(out), dtype=np.uint8).reshape((height, width, bpp))
    if bpp == 1:
        return arr[:, :, 0].astype(np.float32)
    if bpp == 2:
        return arr[:, :, 0].astype(np.float32)
    # RGB or RGBA -> luminance
    return (
        0.299 * arr[:, :, 0].astype(np.float32)
        + 0.587 * arr[:, :, 1].astype(np.float32)
        + 0.114 * arr[:, :, 2].astype(np.float32)
    )


def _decode_pnm_grayscale(raw: bytes) -> np.ndarray:
    tokens: list[bytes] = []
    i = 0
    n = len(raw)
    while len(tokens) < 4 and i < n:
        ch = raw[i : i + 1]
        if ch in b" \t\r\n":
            i += 1
        elif ch == b"#":
            nl = raw.find(b"\n", i)
            i = n if nl == -1 else nl + 1
        else:
            j = i
            while j < n and raw[j : j + 1] not in b" \t\r\n#":
                j += 1
            tokens.append(raw[i:j])
            i = j
    magic = tokens[0]
    w, h, _maxv = int(tokens[1]), int(tokens[2]), int(tokens[3])
    i += 1  # single whitespace byte after header
    payload = raw[i:]
    if magic == b"P5":
        return np.frombuffer(payload[: w * h], dtype=np.uint8).reshape((h, w)).astype(np.float32)
    if magic == b"P6":
        rgb = np.frombuffer(payload[: w * h * 3], dtype=np.uint8).reshape((h, w, 3)).astype(np.float32)
        return 0.299 * rgb[:, :, 0] + 0.587 * rgb[:, :, 1] + 0.114 * rgb[:, :, 2]
    raise ValueError(f"Unsupported PNM magic: {magic!r}")


def encode_grayscale_png(gray: np.ndarray) -> bytes:
    """Encode a 2D uint8/float numpy array as a valid 8-bit grayscale PNG (zero PIL)."""
    arr = np.clip(np.rint(gray), 0, 255).astype(np.uint8)
    h, w = arr.shape
    raw_rows = b"".join(b"\x00" + arr[y].tobytes() for y in range(h))
    compressed = zlib.compress(raw_rows, level=6)

    def chunk(ctype: bytes, data: bytes) -> bytes:
        crc = zlib.crc32(ctype + data) & 0xFFFFFFFF
        return struct.pack(">I", len(data)) + ctype + data + struct.pack(">I", crc)

    ihdr = struct.pack(">IIBBBBB", w, h, 8, 0, 0, 0, 0)
    return b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", ihdr) + chunk(b"IDAT", compressed) + chunk(b"IEND", b"")


def load_grayscale(path: str | Path) -> np.ndarray:
    """Load an image file as a 2D float32 grayscale array [0..255]."""
    p = Path(path)
    if _PILImage is not None:
        with _PILImage.open(p) as im:
            return np.asarray(im.convert("L"), dtype=np.float32)
    raw = p.read_bytes()
    if raw[:8] == b"\x89PNG\r\n\x1a\n":
        return _decode_png_grayscale(raw)
    if raw[:2] in (b"P5", b"P6"):
        return _decode_pnm_grayscale(raw)
    raise ValueError(f"Unsupported image format without Pillow installed: {p.name}")


# ---------------------------------------------------------------------------
# Resizing, Perceptual Hashing (dHash), and Vectorized Sliding-Window NCC
# ---------------------------------------------------------------------------


def _resize_bilinear(img: np.ndarray, out_h: int, out_w: int) -> np.ndarray:
    in_h, in_w = img.shape
    if in_h == out_h and in_w == out_w:
        return img.astype(np.float32, copy=False)
    y_coords = np.linspace(0.0, in_h - 1.0, out_h, dtype=np.float32)
    x_coords = np.linspace(0.0, in_w - 1.0, out_w, dtype=np.float32)
    y0 = np.floor(y_coords).astype(np.int32)
    x0 = np.floor(x_coords).astype(np.int32)
    y1 = np.minimum(y0 + 1, in_h - 1)
    x1 = np.minimum(x0 + 1, in_w - 1)
    wy = (y_coords - y0)[:, None]
    wx = (x_coords - x0)[None, :]
    top = (1.0 - wx) * img[y0[:, None], x0[None, :]] + wx * img[y0[:, None], x1[None, :]]
    bot = (1.0 - wx) * img[y1[:, None], x0[None, :]] + wx * img[y1[:, None], x1[None, :]]
    return (1.0 - wy) * top + wy * bot


def compute_dhash(img: np.ndarray) -> int:
    """Compute 64-bit difference hash (dHash) on an 8x9 grayscale grid."""
    small = _resize_bilinear(img, 8, 9)
    diff = small[:, 1:] > small[:, :-1]
    bits = diff.flatten()
    h = 0
    for b in bits:
        h = (h << 1) | int(bool(b))
    return h


def hamming_distance(h1: int, h2: int) -> int:
    return bin(h1 ^ h2).count("1")


def compute_oriented_dhashes(img: np.ndarray) -> dict[str, int]:
    """Compute dHash for original, flips, and 90/180/270 rotations."""
    return {
        "orig": compute_dhash(img),
        "fliph": compute_dhash(np.fliplr(img)),
        "flipv": compute_dhash(np.flipud(img)),
        "rot180": compute_dhash(np.rot90(img, 2)),
        "rot90": compute_dhash(np.rot90(img, 1)),
        "rot270": compute_dhash(np.rot90(img, 3)),
    }


def _downscale_max_side(img: np.ndarray, max_side: int = 192) -> np.ndarray:
    h, w = img.shape
    longest = max(h, w)
    if longest <= max_side:
        return img
    scale = max_side / float(longest)
    new_h = max(16, int(round(h * scale)))
    new_w = max(16, int(round(w * scale)))
    return _resize_bilinear(img, new_h, new_w)


def _extract_normalized_patches(
    img: np.ndarray,
    patch_size: int = 24,
    stride: int = 12,
    min_std: float = 8.0,
) -> tuple[np.ndarray, list[tuple[int, int]]]:
    """Extract zero-mean unit-norm flattened patches with std >= min_std."""
    h, w = img.shape
    if h < patch_size or w < patch_size:
        return np.empty((0, patch_size * patch_size), dtype=np.float64), []
    patches: list[np.ndarray] = []
    coords: list[tuple[int, int]] = []
    for y in range(0, h - patch_size + 1, stride):
        for x in range(0, w - patch_size + 1, stride):
            patch = img[y : y + patch_size, x : x + patch_size].astype(np.float64)
            std = float(np.std(patch))
            if std < min_std:
                continue
            centered = (patch - float(np.mean(patch))).ravel()
            norm = float(np.linalg.norm(centered))
            if norm > 1e-6:
                patches.append(centered / norm)
                coords.append((y, x))
    if not patches:
        return np.empty((0, patch_size * patch_size), dtype=np.float64), []
    return np.vstack(patches), coords


def _best_ncc_between(
    img_a: np.ndarray,
    img_b: np.ndarray,
    patch_size: int = 24,
    stride: int = 12,
    min_std: float = 8.0,
) -> dict[str, Any] | None:
    pa, coords_a = _extract_normalized_patches(img_a, patch_size=patch_size, stride=stride, min_std=min_std)
    if pa.shape[0] == 0:
        return None
    best: dict[str, Any] | None = None
    variants = (
        ("orig", img_b),
        ("fliph", np.fliplr(img_b)),
        ("flipv", np.flipud(img_b)),
    )
    for orient, vb in variants:
        pb, coords_b = _extract_normalized_patches(vb, patch_size=patch_size, stride=stride, min_std=min_std)
        if pb.shape[0] == 0:
            continue
        sim = pa @ pb.T
        flat_idx = int(np.argmax(sim))
        ia, ib = divmod(flat_idx, pb.shape[0])
        score = float(sim[ia, ib])
        if best is None or score > best["ncc"]:
            best = {
                "ncc": round(score, 4),
                "orientation": orient,
                "coord_a": list(coords_a[ia]),
                "coord_b": list(coords_b[ib]),
            }
    return best


def _best_intra_image_ncc(
    img: np.ndarray,
    patch_size: int = 24,
    stride: int = 12,
    min_std: float = 8.0,
) -> dict[str, Any] | None:
    """Detect duplicated or flipped non-overlapping panels inside a single figure."""
    pa, coords_a = _extract_normalized_patches(img, patch_size=patch_size, stride=stride, min_std=min_std)
    n = pa.shape[0]
    if n < 2:
        return None

    coords_arr = np.asarray(coords_a, dtype=np.int32)
    dy = np.abs(coords_arr[:, 0:1] - coords_arr[None, :, 0])
    dx = np.abs(coords_arr[:, 1:2] - coords_arr[None, :, 1])
    non_overlap = (dy >= patch_size) | (dx >= patch_size)

    best: dict[str, Any] | None = None

    # 1. Original-vs-original non-overlapping patches
    sim = pa @ pa.T
    sim_masked = np.where(non_overlap, sim, -1.0)
    flat_idx = int(np.argmax(sim_masked))
    ia, ib = divmod(flat_idx, n)
    score = float(sim_masked[ia, ib])
    if score > -0.5:
        best = {
            "ncc": round(score, 4),
            "orientation": "orig",
            "coord_a": list(coords_a[ia]),
            "coord_b": list(coords_a[ib]),
        }

    # 2. Check horizontal & vertical flipped patches against non-overlapping locations
    h, w = img.shape
    for orient, flip_fn in (("fliph", np.fliplr), ("flipv", np.flipud)):
        pf_list: list[np.ndarray] = []
        for idx in range(n):
            p2d = pa[idx].reshape((patch_size, patch_size))
            pf_list.append(flip_fn(p2d).ravel())
        pf = np.vstack(pf_list)
        sim_f = pa @ pf.T
        sim_f_masked = np.where(non_overlap, sim_f, -1.0)
        f_idx = int(np.argmax(sim_f_masked))
        ia, ib = divmod(f_idx, n)
        f_score = float(sim_f_masked[ia, ib])
        if best is None or f_score > best["ncc"]:
            best = {
                "ncc": round(f_score, 4),
                "orientation": orient,
                "coord_a": list(coords_a[ia]),
                "coord_b": list(coords_a[ib]),
            }

    return best


def scan_image_directory(
    directory: str | Path,
    ncc_threshold: float = 0.90,
    phash_max_hamming: int = 6,
    patch_size: int = 24,
    stride: int = 12,
    check_intra_image: bool = True,
) -> dict[str, Any]:
    """Screen all images in a directory for cross-image and intra-image panel duplications."""
    root = Path(directory)
    image_paths = sorted(
        p for p in root.rglob("*") if p.is_file() and p.suffix.lower() in IMAGE_EXTENSIONS
    )
    findings: list[dict[str, Any]] = []
    loaded: list[tuple[Path, np.ndarray, dict[str, int]]] = []
    load_errors: list[str] = []

    for p in image_paths:
        try:
            gray = _downscale_max_side(load_grayscale(p), max_side=192)
            hashes = compute_oriented_dhashes(gray)
            loaded.append((p, gray, hashes))
        except Exception as exc:
            load_errors.append(f"{p.name}: {exc}")

    # 1. Cross-image perceptual-hash & sliding-window NCC comparisons
    pairs_checked = 0
    for i in range(len(loaded)):
        p_a, img_a, hash_a = loaded[i]
        for j in range(i + 1, len(loaded)):
            p_b, img_b, hash_b = loaded[j]
            pairs_checked += 1

            # Perceptual hash check across orientations
            best_orient = "orig"
            best_dist = 64
            for orient, hb in hash_b.items():
                dist = hamming_distance(hash_a["orig"], hb)
                if dist < best_dist:
                    best_dist = dist
                    best_orient = orient

            if best_dist <= phash_max_hamming:
                findings.append(
                    {
                        "detector": "image_dup",
                        "code": "IMAGE_PHASH_DUPLICATE",
                        "severity": "Major",
                        "message": (
                            f"Near-identical figure panels via dHash (Hamming={best_dist}, "
                            f"orientation={best_orient}): '{p_a.name}' vs '{p_b.name}'."
                        ),
                        "evidence": {
                            "image_a": p_a.name,
                            "image_b": p_b.name,
                            "hamming_distance": best_dist,
                            "orientation": best_orient,
                        },
                    }
                )

            # Sliding-window NCC check
            ncc_res = _best_ncc_between(img_a, img_b, patch_size=patch_size, stride=stride)
            if ncc_res is not None and ncc_res["ncc"] >= ncc_threshold:
                findings.append(
                    {
                        "detector": "image_dup",
                        "code": "IMAGE_NCC_DUPLICATE",
                        "severity": "Fatal" if ncc_res["ncc"] >= 0.96 else "Major",
                        "message": (
                            f"High-correlation panel match (NCC r = {ncc_res['ncc']}, "
                            f"orientation={ncc_res['orientation']}) between '{p_a.name}' and '{p_b.name}'."
                        ),
                        "evidence": {
                            "image_a": p_a.name,
                            "image_b": p_b.name,
                            **ncc_res,
                        },
                    }
                )

    # 2. Intra-image duplicated panel check
    if check_intra_image:
        for p_a, img_a, _ in loaded:
            intra = _best_intra_image_ncc(img_a, patch_size=patch_size, stride=stride)
            if intra is not None and intra["ncc"] >= ncc_threshold:
                findings.append(
                    {
                        "detector": "image_dup",
                        "code": "INTRA_IMAGE_PANEL_DUPLICATE",
                        "severity": "Fatal" if intra["ncc"] >= 0.96 else "Major",
                        "message": (
                            f"Duplicated non-overlapping panel inside '{p_a.name}' "
                            f"(NCC r = {intra['ncc']}, orientation={intra['orientation']})."
                        ),
                        "evidence": {
                            "image": p_a.name,
                            **intra,
                        },
                    }
                )

    return {
        "detector": "image_dup",
        "metrics": {
            "images_found": len(image_paths),
            "images_loaded": len(loaded),
            "pairs_checked": pairs_checked,
            "load_errors": len(load_errors),
        },
        "load_errors": load_errors,
        "findings": findings,
    }
