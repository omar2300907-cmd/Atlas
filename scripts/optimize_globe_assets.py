"""Optimize 3D globe textures to WebP and simplify countries.geojson.

Generates 5 WebP globe textures (max width 2048px, quality=82, method=6) and
a simplified countries_lite.geojson while leaving all original source files
untouched on disk.
"""
from __future__ import annotations

import json
import math
from pathlib import Path
from PIL import Image

REPO_ROOT = Path(__file__).resolve().parent.parent
GLOBE_IMG_DIR = REPO_ROOT / "apps" / "web" / "static" / "web" / "img" / "globe"
DATA_DIR = REPO_ROOT / "apps" / "web" / "static" / "web" / "data"

TEXTURE_SOURCES = (
    "earth-night.jpg",
    "earth-blue-marble.jpg",
    "earth-dark.jpg",
    "earth-topology.png",
    "night-sky.png",
)
BOOT_TRIPLET = ("earth-night.webp", "earth-topology.webp", "night-sky.webp")
MAX_TEXTURE_WIDTH = 2048
WEBP_QUALITY = 82
WEBP_METHOD = 6

ISO_PRIORITY = ("ISO_A3", "ISO_A3_EH", "ADM0_A3", "WB_A3", "BRK_A3", "SOV_A3")
KEEP_PROP_KEYS = ("ISO_A3", "ISO_A3_EH", "ADM0_A3", "WB_A3", "BRK_A3", "SOV_A3", "ADMIN")
EXCLUDED_ISOS = {"ATA", "ATF"}
DEFAULT_TOLERANCE_DEG = 0.09
TINY_RING_DIAG_THRESHOLD_DEG = 0.4
TINY_RING_TOLERANCE_DEG = 0.02


def resolve_iso3(feature: dict) -> str:
    """Resolve canonical 3-letter ISO code from a GeoJSON feature."""
    props = feature.get("properties") or {}
    for key in ISO_PRIORITY:
        val = props.get(key)
        if val and val != "-99" and len(str(val)) == 3:
            return str(val).upper()
    return ""


def _perpendicular_distance(point: list[float], start: list[float], end: list[float]) -> float:
    """Return distance from point to segment (start, end) in lon/lat degrees."""
    px, py = point[0], point[1]
    sx, sy = start[0], start[1]
    ex, ey = end[0], end[1]
    dx = ex - sx
    dy = ey - sy
    if dx == 0.0 and dy == 0.0:
        return math.hypot(px - sx, py - sy)
    t = ((px - sx) * dx + (py - sy) * dy) / (dx * dx + dy * dy)
    t = max(0.0, min(1.0, t))
    proj_x = sx + t * dx
    proj_y = sy + t * dy
    return math.hypot(px - proj_x, py - proj_y)


def _rdp_iterative(points: list[list[float]], tolerance: float) -> list[list[float]]:
    """Iterative Ramer-Douglas-Peucker simplification preserving endpoints."""
    n = len(points)
    if n <= 2:
        return [list(pt) for pt in points]

    keep = [False] * n
    keep[0] = True
    keep[n - 1] = True
    stack = [(0, n - 1)]

    while stack:
        start_idx, end_idx = stack.pop()
        if end_idx - start_idx <= 1:
            continue

        start_pt = points[start_idx]
        end_pt = points[end_idx]
        max_dist = -1.0
        max_idx = -1

        for idx in range(start_idx + 1, end_idx):
            dist = _perpendicular_distance(points[idx], start_pt, end_pt)
            if dist > max_dist:
                max_dist = dist
                max_idx = idx

        if max_dist > tolerance and max_idx != -1:
            keep[max_idx] = True
            stack.append((start_idx, max_idx))
            stack.append((max_idx, end_idx))

    return [list(points[i]) for i in range(n) if keep[i]]


def _bbox_diagonal(ring: list[list[float]]) -> float:
    """Compute bounding-box diagonal length in degrees for a coordinate ring."""
    xs = [pt[0] for pt in ring]
    ys = [pt[1] for pt in ring]
    return math.hypot(max(xs) - min(xs), max(ys) - min(ys))


def _round_dedup_close(ring: list[list[float]], decimals: int = 2) -> list[list[float]]:
    """Round coordinates, drop consecutive duplicates, and close the ring."""
    cleaned: list[list[float]] = []
    for pt in ring:
        rounded = [round(float(pt[0]), decimals), round(float(pt[1]), decimals)]
        if not cleaned or cleaned[-1] != rounded:
            cleaned.append(rounded)
    if not cleaned:
        return []
    if cleaned[-1] != cleaned[0]:
        cleaned.append(list(cleaned[0]))
    return cleaned


def simplify_ring(ring: list[list[float]]) -> list[list[float]]:
    """Simplify a polygon ring while guaranteeing >= 4 closed coordinates."""
    if not ring:
        return ring

    diag = _bbox_diagonal(ring)
    tolerance = TINY_RING_TOLERANCE_DEG if diag < TINY_RING_DIAG_THRESHOLD_DEG else DEFAULT_TOLERANCE_DEG
    simplified = _rdp_iterative(ring, tolerance)
    candidate = _round_dedup_close(simplified, decimals=2)

    if len(candidate) >= 4 and candidate[0] == candidate[-1]:
        return candidate

    fallback = _round_dedup_close(ring, decimals=2)
    if len(fallback) >= 4 and fallback[0] == fallback[-1]:
        return fallback

    # Last-resort higher precision if 2-decimal rounding collapsed a tiny ring.
    precise = _round_dedup_close(ring, decimals=4)
    if len(precise) >= 4 and precise[0] == precise[-1]:
        return precise
    return ring


def simplify_geometry(geometry: dict) -> dict:
    """Simplify Polygon or MultiPolygon geometry coordinates."""
    gtype = geometry.get("type")
    coords = geometry.get("coordinates") or []
    if gtype == "Polygon":
        return {
            "type": "Polygon",
            "coordinates": [simplify_ring(ring) for ring in coords],
        }
    if gtype == "MultiPolygon":
        return {
            "type": "MultiPolygon",
            "coordinates": [[simplify_ring(ring) for ring in poly] for poly in coords],
        }
    return geometry


def convert_textures() -> dict[str, tuple[int, int]]:
    """Convert the 5 globe textures to WebP and return {filename: (orig_bytes, webp_bytes)}."""
    sizes: dict[str, tuple[int, int]] = {}
    for src_name in TEXTURE_SOURCES:
        src_path = GLOBE_IMG_DIR / src_name
        dst_name = f"{src_path.stem}.webp"
        dst_path = GLOBE_IMG_DIR / dst_name
        orig_bytes = src_path.stat().st_size

        with Image.open(src_path) as img:
            work_img = img
            if img.mode not in ("RGB", "L"):
                work_img = img.convert("RGB")
            if work_img.width > MAX_TEXTURE_WIDTH:
                new_height = round(work_img.height * (MAX_TEXTURE_WIDTH / work_img.width))
                work_img = work_img.resize((MAX_TEXTURE_WIDTH, new_height), Image.Resampling.LANCZOS)
            work_img.save(dst_path, format="WEBP", quality=WEBP_QUALITY, method=WEBP_METHOD)

        webp_bytes = dst_path.stat().st_size
        sizes[dst_name] = (orig_bytes, webp_bytes)
    return sizes


def build_countries_lite() -> tuple[int, int, int]:
    """Generate simplified countries_lite.geojson and return (orig_bytes, lite_bytes, feature_count)."""
    src_path = DATA_DIR / "countries.geojson"
    dst_path = DATA_DIR / "countries_lite.geojson"
    orig_bytes = src_path.stat().st_size

    data = json.loads(src_path.read_text(encoding="utf-8"))
    lite_features = []
    for feat in data.get("features", []):
        iso = resolve_iso3(feat)
        props = feat.get("properties") or {}
        admin = props.get("ADMIN", "")
        if iso in EXCLUDED_ISOS or admin == "Antarctica":
            continue
        kept_props = {key: props.get(key) for key in KEEP_PROP_KEYS}
        lite_features.append(
            {
                "type": "Feature",
                "properties": kept_props,
                "geometry": simplify_geometry(feat.get("geometry") or {}),
            }
        )

    lite_payload = {
        "type": "FeatureCollection",
        "features": lite_features,
    }
    dst_path.write_text(
        json.dumps(lite_payload, separators=(",", ":"), ensure_ascii=False),
        encoding="utf-8",
    )
    lite_bytes = dst_path.stat().st_size
    return orig_bytes, lite_bytes, len(lite_features)


def main() -> None:
    tex_sizes = convert_textures()
    print("WebP Globe Textures:")
    boot_orig = 0
    boot_webp = 0
    for webp_name, (orig_b, webp_b) in tex_sizes.items():
        pct = 100.0 * (1.0 - (webp_b / orig_b)) if orig_b else 0.0
        print(f"  {webp_name}: {orig_b:,} -> {webp_b:,} bytes (-{pct:.1f}%)")
        if webp_name in BOOT_TRIPLET:
            boot_orig += orig_b
            boot_webp += webp_b
    print(f"Boot WebP triplet total: {boot_orig:,} -> {boot_webp:,} bytes")

    gj_orig, gj_lite, feat_count = build_countries_lite()
    gj_pct = 100.0 * (1.0 - (gj_lite / gj_orig)) if gj_orig else 0.0
    print(f"countries_lite.geojson ({feat_count} features): {gj_orig:,} -> {gj_lite:,} bytes (-{gj_pct:.1f}%)")


if __name__ == "__main__":
    main()
