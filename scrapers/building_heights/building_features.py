#!/usr/bin/env python3
"""
Per-footprint shape and roof-level features used by classify_stories.py.

Reads the cached {CODE}_edited.csv and {CODE}_edited.geojson tables and the cached LiDAR tiles, and writes
building_features.csv (one row per standing footprint inside the prison boundary):

  - footprint_sqft, roof_p25_ft ... roof_p98_ft, roof_spread_ft, multi_tier_flag, triage_status, footprint_source:
    copied from {CODE}_edited.csv.
  - solidity: footprint area / convex hull area.
  - aspect_ratio, short_m, long_m: sides of the footprint's minimum rotated rectangle (short_m and long_m in meters).
  - sub_tier_heights_ft: the roof levels found in the footprint's LiDAR returns, each with its share of roof
    returns, e.g. "16.8ft(77%);27.6ft(17%)". Method:
      1-2. Ground and roof returns as for roof_p* (common.ground_and_roof): ground = median of ground-class (2)
         returns 3-15 m outside the outline (lowest 15% of all ring returns when fewer than 8 are ground-class);
         roof = returns inside the outline eroded 1 m, 1.8-45 m above ground. Blank when fewer than 5 roof returns.
      3. Count roof returns in 1-ft bins and smooth with weights 0.25 / 0.5 / 0.25.
      4. Candidate levels = local peaks of the smoothed counts reaching at least 6 returns and 4% of roof returns,
         taken in order of their unsmoothed bin count; a candidate within 6 ft of a level already taken is skipped.
      5. Each level's height is the median of roof returns within 2.5 ft of its bin center, and its share is
         those returns over all roof returns. Levels are listed from low to high.
"""
from __future__ import annotations

import csv
import json
import math
import warnings
from typing import Any

import numpy as np
from shapely.geometry import shape
from shapely.ops import transform as shp_transform, unary_union

from common import (
    FEATURES_CSV, FP_DIR, GROUND_RING_M, HT_DIR, M_TO_FT, ROOF_WINDOW_M, TO_3857, edited_geojson, ground_and_roof,
    load_local_laz_points,
)

FEATURE_COLS = [
    "cdcr_code", "footprint_id", "footprint_sqft",
    "roof_p25_ft", "roof_p50_ft", "roof_p75_ft", "roof_p90_ft", "roof_p98_ft", "roof_spread_ft", "multi_tier_flag",
    "solidity", "aspect_ratio", "short_m", "long_m", "sub_tier_heights_ft", "triage_status", "footprint_source",
]
COPIED_COLS = [
    "footprint_sqft", "roof_p25_ft", "roof_p50_ft", "roof_p75_ft", "roof_p90_ft", "roof_p98_ft",
    "roof_spread_ft", "multi_tier_flag", "triage_status", "footprint_source",
]
EXCLUDED_TRIAGE = {"demolished_or_pad", "solar_carport_or_array"}

MIN_ROOF_PTS = 5
SMOOTH_KERNEL = np.array([0.25, 0.5, 0.25])
PEAK_MIN_COUNT, PEAK_MIN_SHARE = 6.0, 0.04
MIN_LEVEL_GAP_FT = 6.0
LEVEL_HALF_WINDOW_FT = 2.5


def roof_levels(poly: Any, lat: float, px: np.ndarray, py: np.ndarray, pz: np.ndarray, pcls: np.ndarray) -> str:
    """Roof levels of one footprint (EPSG:3857 polygon and points), formatted as '16.8ft(77%);27.6ft(17%)'.

    Uses the same ground and roof returns as the roof_p* columns (common.ground_and_roof)."""
    if len(px) == 0:
        return ""
    k = 1.0 / math.cos(math.radians(lat))
    pad = GROUND_RING_M[1] * k
    bx0, by0, bx1, by1 = poly.bounds
    m = (px >= bx0 - pad) & (px <= bx1 + pad) & (py >= by0 - pad) & (py <= by1 + pad)
    if not m.any():
        return ""
    _, _, _, roof = ground_and_roof(poly, px[m], py[m], pz[m], pcls[m], k)
    rf = roof * M_TO_FT
    n = len(rf)
    if n < MIN_ROOF_PTS:
        return ""

    edges = np.arange(0.0, math.ceil(ROOF_WINDOW_M[1] * M_TO_FT) + 5.0, 1.0)
    hist, _ = np.histogram(rf, bins=edges)
    sm = np.convolve(hist, SMOOTH_KERNEL, mode="same")
    floor = max(PEAK_MIN_COUNT, PEAK_MIN_SHARE * n)
    peaks = [i for i in range(1, len(sm) - 1) if sm[i] >= floor and sm[i] >= sm[i - 1] and sm[i] >= sm[i + 1]]
    peaks.sort(key=lambda i: -int(hist[i]))

    levels: list[tuple[float, float]] = []
    centers: list[float] = []
    for i in peaks:
        bc = float(edges[i]) + 0.5
        if any(abs(bc - c) < MIN_LEVEL_GAP_FT for c in centers):
            continue
        sub = rf[np.abs(rf - bc) <= LEVEL_HALF_WINDOW_FT]
        if len(sub):
            levels.append((float(np.median(sub)), len(sub) / n))
            centers.append(bc)
    levels.sort()
    return ";".join(f"{h:.1f}ft({s * 100:.0f}%)" for h, s in levels)


def shape_features(poly: Any, lat: float) -> tuple[str, str, str, str]:
    """solidity, aspect_ratio, short_m, long_m of an EPSG:3857 polygon at latitude lat."""
    hull = poly.convex_hull.area
    solidity = poly.area / hull if hull > 0 else 0.0
    x, y = poly.minimum_rotated_rectangle.exterior.coords.xy
    k = 1.0 / math.cos(math.radians(lat))  # Web Mercator units per meter
    a, b = sorted(math.hypot(x[i + 1] - x[i], y[i + 1] - y[i]) / k for i in (0, 1))
    aspect = b / a if a > 0 else 0.0
    return f"{solidity:.3f}", f"{aspect:.2f}", f"{a:.1f}", f"{b:.1f}"


def build_features() -> None:
    """Write building_features.csv for every prison with a {CODE}_edited.csv."""
    out: list[dict[str, str]] = []
    for tri_path in sorted(HT_DIR.glob("*_edited.csv")):
        code = tri_path.name.split("_")[0]
        with open(tri_path, newline="") as f:
            tri = list(csv.DictReader(f))
        rows = [r for r in tri if r.get("in_rapt_boundary") == "yes" and r.get("triage_status") not in EXCLUDED_TRIAGE]
        if not rows:
            continue
        geo = {ft["properties"]["footprint_id"]: ft
               for ft in json.loads(edited_geojson(code).read_text())["features"]}
        polys, lats = {}, {}
        with warnings.catch_warnings():
            warnings.simplefilter("ignore", DeprecationWarning)
            for r in rows:
                g = shape(geo[r["footprint_id"]]["geometry"])
                polys[r["footprint_id"]] = shp_transform(TO_3857, g)
                lats[r["footprint_id"]] = g.centroid.y
        proj = next((r["lidar_project"] for r in tri if r.get("lidar_project")), "")
        if proj:
            bounds = unary_union([p.buffer(30.0) for p in polys.values()]).bounds
            px, py, pz, pc = load_local_laz_points(code, proj, bounds)
        else:
            px = py = pz = np.array([], dtype=np.float64)
            pc = np.array([], dtype=np.uint8)
        for r in rows:
            fid = r["footprint_id"]
            sol, asp, short_m, long_m = shape_features(polys[fid], lats[fid])
            row = {"cdcr_code": code, "footprint_id": fid, **{c: r[c] for c in COPIED_COLS}}
            row.update(solidity=sol, aspect_ratio=asp, short_m=short_m, long_m=long_m,
                       sub_tier_heights_ft=roof_levels(polys[fid], lats[fid], px, py, pz, pc))
            out.append(row)
    FEATURES_CSV.parent.mkdir(parents=True, exist_ok=True)
    with open(FEATURES_CSV, "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=FEATURE_COLS)
        w.writeheader()
        w.writerows({c: r[c] for c in FEATURE_COLS} for r in out)
    print(f"Wrote {len(out)} footprint feature rows")


def features_stale() -> bool:
    """True when building_features.csv is missing or older than an edited table or outline file."""
    if not FEATURES_CSV.exists():
        return True
    t = FEATURES_CSV.stat().st_mtime
    inputs = list(HT_DIR.glob("*_edited.csv")) + list(FP_DIR.glob("*_edited.geojson"))
    return any(p.stat().st_mtime > t for p in inputs)


if __name__ == "__main__":
    build_features()
