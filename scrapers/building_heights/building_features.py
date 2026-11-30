#!/usr/bin/env python3
"""
Per-footprint shape and roof-level features used by classify_stories.py.

Reads the cached {CODE}_triaged.csv and {CODE}_reconciled.geojson tables and the cached LiDAR tiles, and writes
building_features.csv (one row per standing footprint inside the prison boundary):

  - footprint_sqft, roof_p25_ft ... roof_p98_ft, roof_spread_ft, multi_tier_flag, triage_status, footprint_source:
    copied from {CODE}_triaged.csv.
  - solidity: footprint area / convex hull area.
  - aspect_ratio, short_m, long_m: sides of the footprint's minimum rotated rectangle (short_m and long_m in meters).
  - sub_tier_heights_ft: the roof levels found in the footprint's LiDAR returns, each with its share of roof
    returns, e.g. "16.8ft(77%);27.6ft(17%)". Method:
      1. Ground = median of ground-class (2) returns within 15 Web Mercator units outside the outline
         (lowest 15% of all ring returns when fewer than 8 are ground-class; blank when the ring has fewer than 8).
      2. Roof returns = returns inside the outline 6-150 ft above ground (blank when fewer than 5).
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
from shapely import contains_xy
from shapely.geometry import shape
from shapely.ops import transform as shp_transform, unary_union

from common import FEATURES_CSV, FP_DIR, HT_DIR, M_TO_FT, TO_3857, load_local_laz_points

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

GROUND_RING = 15.0          # Web Mercator units around the outline
BBOX_PAD = 20.0             # Web Mercator units
MIN_ROOF_FT, MAX_ROOF_FT = 6.0, 150.0
MIN_ROOF_PTS = 5
SMOOTH_KERNEL = np.array([0.25, 0.5, 0.25])
PEAK_MIN_COUNT, PEAK_MIN_SHARE = 6.0, 0.04
MIN_LEVEL_GAP_FT = 6.0
LEVEL_HALF_WINDOW_FT = 2.5


def roof_levels(poly: Any, px: np.ndarray, py: np.ndarray, pz: np.ndarray, pcls: np.ndarray) -> str:
    """Roof levels of one footprint (EPSG:3857 polygon and points), formatted as '16.8ft(77%);27.6ft(17%)'."""
    if len(px) == 0:
        return ""
    bx0, by0, bx1, by1 = poly.bounds
    m = (px >= bx0 - BBOX_PAD) & (px <= bx1 + BBOX_PAD) & (py >= by0 - BBOX_PAD) & (py <= by1 + BBOX_PAD)
    if not m.any():
        return ""
    lx, ly, lz, lc = px[m], py[m], pz[m], pcls[m]

    inside = contains_xy(poly, lx, ly)
    ring = contains_xy(poly.buffer(GROUND_RING), lx, ly) & ~inside
    ground = lz[ring & (lc == 2)]
    if len(ground) < 8:
        ring_all = lz[ring]
        if len(ring_all) < 8:
            return ""
        ground = ring_all[ring_all <= np.percentile(ring_all, 15)]
    gz = float(np.median(ground))

    rel = (lz[inside] - gz) * M_TO_FT
    rf = rel[(rel >= MIN_ROOF_FT) & (rel <= MAX_ROOF_FT)]
    n = len(rf)
    if n < MIN_ROOF_PTS:
        return ""

    edges = np.arange(0.0, max(MAX_ROOF_FT + 5.0, math.ceil(float(rf.max())) + 3.0), 1.0)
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
    """Write building_features.csv for every prison with a {CODE}_triaged.csv."""
    out: list[dict[str, str]] = []
    for tri_path in sorted(HT_DIR.glob("*_triaged.csv")):
        code = tri_path.name.split("_")[0]
        with open(tri_path, newline="") as f:
            tri = list(csv.DictReader(f))
        rows = [r for r in tri if r.get("in_rapt_boundary") == "yes" and r.get("triage_status") not in EXCLUDED_TRIAGE]
        if not rows:
            continue
        geo = {ft["properties"]["footprint_id"]: ft
               for ft in json.loads((FP_DIR / f"{code}_reconciled.geojson").read_text())["features"]}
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
                       sub_tier_heights_ft=roof_levels(polys[fid], px, py, pz, pc))
            out.append(row)
    FEATURES_CSV.parent.mkdir(parents=True, exist_ok=True)
    with open(FEATURES_CSV, "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=FEATURE_COLS)
        w.writeheader()
        w.writerows({c: r[c] for c in FEATURE_COLS} for r in out)
    print(f"Wrote {len(out)} footprint feature rows")


def features_stale() -> bool:
    """True when building_features.csv is missing or older than a triaged table or outline file."""
    if not FEATURES_CSV.exists():
        return True
    t = FEATURES_CSV.stat().st_mtime
    inputs = list(HT_DIR.glob("*_triaged.csv")) + list(FP_DIR.glob("*_reconciled.geojson"))
    return any(p.stat().st_mtime > t for p in inputs)


if __name__ == "__main__":
    build_features()
