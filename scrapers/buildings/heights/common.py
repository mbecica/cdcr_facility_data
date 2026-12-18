"""
Shared constants, geometry/HTTP helpers, NAIP canvas renderer, and unified USGS 3DEP
LiDAR roof-height measurement utilities for scrapers/buildings/heights/.
"""
from __future__ import annotations

import csv
import json
import math
import os
import re
import subprocess
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path
from typing import Any

import laspy
import numpy as np
import rasterio
from PIL import Image, ImageDraw, ImageFont
from pyproj import Transformer
from shapely import contains_xy
from shapely.geometry import box, shape
from shapely.ops import transform as shp_transform, unary_union

SCRIPTS_DIR = Path(__file__).resolve().parent
ROOT = SCRIPTS_DIR.parents[2]
DATA_BUILDINGS = ROOT / "data" / "buildings"

# Public downloads and working tables are too big for the repository; they live in a gitignored cache.
CACHE_DIR = Path(os.environ.get("BUILDING_HEIGHTS_CACHE", ROOT / ".cache" / "building_heights"))
DOWNLOAD_DIR = CACHE_DIR / "downloads"
RAW_DIR = DOWNLOAD_DIR                                 # Prison_Boundaries_RAPT.geojson, usgs_lidar_resources.geojson
EPT_CACHE = DOWNLOAD_DIR / "lidar"                     # USGS 3DEP EPT LAZ tiles, one folder per collection
USA_DIR = DOWNLOAD_DIR / "usa_structures"              # FEMA USA Structures footprints
OVT_DIR = DOWNLOAD_DIR / "overture"                    # Overture Maps buildings
NAIP_YEAR = "2024"                                     # NAIP year used for every prison
NAIP_DIR = DOWNLOAD_DIR / f"naip_{NAIP_YEAR}"          # 4-band NAIP GeoTIFFs, {CODE}_naip_{NAIP_YEAR}.tif
WORK_DIR = CACHE_DIR / "intermediate"
FP_DIR = WORK_DIR / "footprints"                       # {CODE}_reconciled / _edited.geojson
HT_DIR = WORK_DIR / "heights"                          # {CODE}_heights / _reconciled / _triaged / _edited / _classified.csv
QA_DIR = WORK_DIR / "qa_overlays"
CAND_DIR = WORK_DIR / "lidar_candidates"
TRIAGE_DIR = WORK_DIR / "triage"
HOUSING_QA_DIR = WORK_DIR / "housing"
SUMMARY_CSV = WORK_DIR / "institution_summary.csv"
FEATURES_CSV = HOUSING_QA_DIR / "building_features.csv"
NAIP_RGB_DIR = ROOT / "sources" / "imagery" / f"naip_{NAIP_YEAR}_rgb"
QA_IMAGES_DIR = SCRIPTS_DIR / "qa_images"

TO_3857 = Transformer.from_crs("EPSG:4326", "EPSG:3857", always_xy=True).transform
TO_4326 = Transformer.from_crs("EPSG:3857", "EPSG:4326", always_xy=True).transform
M_TO_FT = 3.28084
SQM_TO_SQFT = 10.7639104
CLOSED_CODES = {"CAC", "CVSP", "FWF"}

TRIAGE_OVERRIDES_PATH = SCRIPTS_DIR / "triage_overrides.json"
HOUSING_OVERRIDES_PATH = SCRIPTS_DIR / "housing_overrides.json"

# PBSP's LiDAR collection (CA_NorthernCA_6_B22) is not in the USGS EPT index and has no ept.json on S3,
# so its tiles are fetched from a fixed list of octree keys.
PBSP_LIDAR_PROJECT = "CA_NorthernCA_6_B22"
PBSP_LIDAR_YEAR = 2022
PBSP_TILES_PATH = SCRIPTS_DIR / "pbsp_lidar_tiles.txt"
EPT_BUCKET_URL = "https://s3-us-west-2.amazonaws.com/usgs-lidar-public"
# LiDAR collection used for each prison. The USGS index gains collections over time, so the choice is fixed here;
# a prison missing from this file gets the newest collection covering it (select_ept_project).
LIDAR_COLLECTIONS_PATH = SCRIPTS_DIR / "lidar_collections.csv"
# Overture release the footprints were reconciled against.
OVERTURE_RELEASE = "2026-10-21.0"


# Buildings outside the prison boundary kept in the published layer because a temperature log was taken there.
LOG_KEEPS_PATH = SCRIPTS_DIR / "log_location_footprints.csv"
LOG_KEEP_STATUS = "outside_log_location"   # perimeter_status of a kept outside building


def in_layer(r: dict[str, str]) -> bool:
    """A footprint that belongs in the published layer: inside the boundary, or kept for a log location."""
    return r.get("in_rapt_boundary") == "yes" or r.get("perimeter_status") == LOG_KEEP_STATUS


def edited_geojson(code: str) -> Path:
    """Outlines after the hand merges and redraws (written by apply_footprint_edits)."""
    return FP_DIR / f"{code}_edited.geojson"


def edited_csv(code: str) -> Path:
    """Triaged rows after the hand merges and redraws (written by apply_footprint_edits)."""
    return HT_DIR / f"{code}_edited.csv"


def read_csv(path: Path) -> list[dict[str, str]]:
    with open(path, newline="") as f:
        return list(csv.DictReader(f))


def write_rows_by_code(path: Path, rows: list[dict[str, Any]], only: list[str] | None = None) -> None:
    """Write a per-prison table. With --only, keep the rows of the other prisons already in the file."""
    if only and path.exists():
        with open(path, newline="") as f:
            old = list(csv.DictReader(f))
        new_by_code: dict[str, list[dict[str, Any]]] = {}
        for r in rows:
            new_by_code.setdefault(r.get("cdcr_code", ""), []).append(r)
        merged: list[dict[str, Any]] = []
        for r in old:
            code = r.get("cdcr_code", "")
            if code in only:
                merged.extend(new_by_code.pop(code, []))
            else:
                merged.append(r)
        rows = merged + [r for rs in new_by_code.values() for r in rs]
    if not rows:
        return
    with open(path, "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0].keys()))
        w.writeheader()
        w.writerows(rows)


def ensure_work_dirs() -> None:
    """Create cache directories when needed."""
    for d in (RAW_DIR, EPT_CACHE, USA_DIR, OVT_DIR, NAIP_DIR, FP_DIR, HT_DIR, QA_DIR, CAND_DIR, TRIAGE_DIR, HOUSING_QA_DIR):
        d.mkdir(parents=True, exist_ok=True)


def require_cache(stage_hint: str = "--fetch --reconcile --triage") -> None:
    """Stop with a plain message when the cached downloads or working tables are missing."""
    if not SUMMARY_CSV.exists():
        raise SystemExit(
            f"No cached working tables in {CACHE_DIR.relative_to(ROOT) if CACHE_DIR.is_relative_to(ROOT) else CACHE_DIR}.\n"
            f"Run: python3 scrapers/buildings/heights/build_building_heights.py {stage_hint}\n"
            "The first run downloads the public sources (about 2 GB) into the same folder."
        )


def fnum(value: Any, default: float = 0.0) -> float:
    """Parse float defensively, returning default for blank/invalid values."""
    try:
        if value is None or value == "":
            return default
        return float(value)
    except Exception:
        return default


def curl_bytes(
    url: str, headers: list[str] | None = None, data: str | None = None, timeout: int = 45
) -> bytes:
    """Fetch binary response via curl with optional headers and POST body."""
    cmd = ["curl", "-sS", "--fail", "--max-time", str(timeout), "-L", "-A", "cdcr-facility-data/1.0"]
    for h in headers or []:
        cmd += ["-H", h]
    if data is not None:
        cmd += ["-X", "POST", "--data-raw", data]
    cmd.append(url)
    return subprocess.run(cmd, capture_output=True, check=True).stdout


def curl_json(
    url: str, headers: list[str] | None = None, data: str | None = None, timeout: int = 45
) -> dict[str, Any]:
    """Fetch JSON object via curl."""
    return json.loads(curl_bytes(url, headers=headers, data=data, timeout=timeout))


def parse_ept_year(name: str) -> int:
    """Infer collection year from USGS EPT dataset name."""
    years = [int(y) for y in re.findall(r"(?:19|20)\d{2}", name)]
    if years:
        return max(years)
    match = re.search(r"_[A-Z](\d{2})$", name)
    return 2000 + int(match.group(1)) if match else 0


def pinned_lidar_collections() -> dict[str, tuple[str, float, int]]:
    """cdcr_code -> (lidar_project, overlap_frac, year) from lidar_collections.csv."""
    with open(LIDAR_COLLECTIONS_PATH, newline="") as f:
        return {r["cdcr_code"]: (r["lidar_project"], float(r["lidar_overlap_frac"] or 0), int(r["lidar_year"] or 0))
                for r in csv.DictReader(f)}


def choose_lidar_collection(code: str, rapt_wgs: Any, ept_feats: list[tuple[str, int, Any]]) -> tuple[str | None, float, int]:
    """The prison's collection from lidar_collections.csv, else the best one in the USGS index."""
    pinned = pinned_lidar_collections()
    best = select_ept_project(rapt_wgs, ept_feats)
    if code in pinned:
        if best[0] and best[0] != pinned[code][0]:
            print(f"[{code}] USGS index now also offers {best[0]} ({best[2]}); keeping {pinned[code][0]} from lidar_collections.csv")
        return pinned[code]
    if not best[0] and code == "PBSP":
        return PBSP_LIDAR_PROJECT, 1.0, PBSP_LIDAR_YEAR
    return best


def select_ept_project(rapt_geom_wgs: Any, ept_feats: list[tuple[str, int, Any]]) -> tuple[str | None, float, int]:
    """Select the highest-coverage, newest USGS EPT collection intersecting a facility."""
    candidates = []
    for name, cnt, geom in ept_feats:
        if geom.intersects(rapt_geom_wgs):
            frac = geom.intersection(rapt_geom_wgs).area / rapt_geom_wgs.area
            if frac > 0.05:
                candidates.append((frac >= 0.98, round(frac, 3), parse_ept_year(name), cnt or 0, name))
    if not candidates:
        return None, 0.0, 0
    candidates.sort(reverse=True)
    _, frac, yr, _, name = candidates[0]
    return name, frac, yr


def load_institutions_and_rapt() -> tuple[list[dict[str, str]], dict[str, Any]]:
    """Load crosswalk institutions and map cdcr_code to RAPT boundary polygons."""
    rapt_raw = json.loads((RAW_DIR / "Prison_Boundaries_RAPT.geojson").read_text())["features"]
    rapt_by_fid = {
        str(f["properties"]["FACILITYID"]).strip(): shape(f["geometry"])
        for f in rapt_raw
        if f["properties"].get("FACILITYID")
    }
    insts = read_csv(ROOT / "data" / "institutions.csv")
    rapt_by_code = {r["cdcr_code"]: rapt_by_fid[r["fema_facilityid"].strip()] for r in insts}
    return insts, rapt_by_code


def load_font(size: int) -> ImageFont.ImageFont:
    """Load a crisp TrueType font for QA overlays with Pillow default fallback."""
    for fp in (
        "/System/Library/Fonts/Helvetica.ttc",
        "/System/Library/Fonts/SFNSMono.ttf",
        "/Library/Fonts/Arial.ttf",
    ):
        if Path(fp).exists():
            try:
                return ImageFont.truetype(fp, size)
            except Exception:
                pass
    return ImageFont.load_default()


def open_naip_rgb_canvas(
    tif_path: Path, max_dim: int = 1800
) -> tuple[Image.Image, Any, float]:
    """Open 2024 NAIP GeoTIFF as RGB Pillow image scaled to max_dim, returning (img, transform, scale)."""
    with rasterio.open(tif_path) as src:
        rgb = np.transpose(src.read([1, 2, 3]), (1, 2, 0))
        transform = src.transform
        h, w = rgb.shape[:2]
    if rgb.dtype != np.uint8:
        rgb = np.clip(rgb, 0, 255).astype(np.uint8)
    scale = min(1.0, float(max_dim) / max(h, w))
    img = Image.fromarray(rgb, mode="RGB")
    if scale < 1.0:
        img = img.resize((int(round(w * scale)), int(round(h * scale))), Image.Resampling.BILINEAR)
    return img, transform, scale


def make_wgs_to_px(transform: Any, scale: float):
    """Return a WGS84 (lon, lat) -> canvas pixel (x, y) projection function."""
    inv = ~transform

    def to_px(lon: float, lat: float) -> tuple[float, float]:
        col, row = inv * (lon, lat)
        return col * scale, row * scale

    return to_px


def draw_wgs_outline(
    draw: ImageDraw.ImageDraw,
    geom: Any,
    to_px: Any,
    color: tuple[int, ...],
    width: int = 2,
) -> None:
    """Draw a Shapely Polygon or MultiPolygon exterior outline in canvas coordinates."""
    geoms = list(geom.geoms) if geom.geom_type == "MultiPolygon" else [geom]
    for poly in geoms:
        pts = [to_px(x, y) for x, y in poly.exterior.coords]
        if len(pts) >= 2:
            draw.line(pts, fill=color, width=width)


def _child_box(b: list[float], dx: int, dy: int, dz: int) -> list[float]:
    mx, my, mz = (b[0] + b[3]) / 2, (b[1] + b[4]) / 2, (b[2] + b[5]) / 2
    return [
        mx if dx else b[0], my if dy else b[1], mz if dz else b[2],
        b[3] if dx else mx, b[4] if dy else my, b[5] if dz else mz,
    ]


def _collect_ept_chunks_adaptive(
    base_url: str, ept: dict[str, Any], target_geom_3857: Any, max_pts: int = 18_000_000
) -> tuple[list[tuple[str, int]], int]:
    eb = ept["bounds"]
    all_nodes: list[tuple[int, str, int]] = []

    def walk_hier(root_key: str, root_box: list[float]) -> None:
        hier = curl_json(f"{base_url}/ept-hierarchy/{root_key}.json", timeout=30)
        stack = [(root_key, root_box)]
        while stack:
            k, nb = stack.pop()
            cnt = hier.get(k)
            if cnt is None or not target_geom_3857.intersects(box(nb[0], nb[1], nb[3], nb[4])):
                continue
            if cnt == -1:
                walk_hier(k, nb)
                continue
            d, x, y, z = map(int, k.split("-"))
            if d <= 13 and cnt > 0:
                all_nodes.append((d, k, cnt))
            if d < 13:
                for dx in (0, 1):
                    for dy in (0, 1):
                        for dz in (0, 1):
                            ck = f"{d+1}-{2*x+dx}-{2*y+dy}-{2*z+dz}"
                            if ck in hier:
                                stack.append((ck, _child_box(nb, dx, dy, dz)))

    walk_hier("0-0-0-0", eb)
    chosen_depth = 13
    for d_try in (13, 12, 11):
        if sum(cnt for d, _, cnt in all_nodes if d <= d_try) <= max_pts or d_try == 11:
            chosen_depth = d_try
            break
    return [(k, cnt) for d, k, cnt in all_nodes if d <= chosen_depth], chosen_depth


def load_local_laz_points(
    code: str, proj: str, bounds_3857: tuple[float, float, float, float]
) -> tuple[np.ndarray, np.ndarray, np.ndarray, np.ndarray]:
    """Load cached EPSG:3857 LAZ points intersecting bounds_3857 without network calls."""
    pdir = EPT_CACHE / proj
    if not pdir.exists():
        empty = np.array([], dtype=np.float64)
        return empty, empty, empty, np.array([], dtype=np.uint8)
    bx0, by0, bx1, by1 = bounds_3857
    xs, ys, zs, cls = [], [], [], []
    for lp in sorted(pdir.glob("*.laz")):
        with laspy.open(lp) as fp:
            h = fp.header
            if h.maxs[0] < bx0 or h.mins[0] > bx1 or h.maxs[1] < by0 or h.mins[1] > by1:
                continue
            las = fp.read()
            x, y = np.asarray(las.x), np.asarray(las.y)
            m = (x >= bx0) & (x <= bx1) & (y >= by0) & (y <= by1)
            if m.any():
                xs.append(x[m])
                ys.append(y[m])
                zs.append(np.asarray(las.z)[m])
                cls.append(np.asarray(las.classification)[m])
    if not xs:
        empty = np.array([], dtype=np.float64)
        return empty, empty, empty, np.array([], dtype=np.uint8)
    return np.concatenate(xs), np.concatenate(ys), np.concatenate(zs), np.concatenate(cls)


def fetch_pbsp_tiles() -> None:
    """Download PBSP's LiDAR tiles listed in pbsp_lidar_tiles.txt (skips tiles already cached)."""
    cache_dir = EPT_CACHE / PBSP_LIDAR_PROJECT
    cache_dir.mkdir(parents=True, exist_ok=True)
    keys = [k.strip() for k in PBSP_TILES_PATH.read_text().split() if k.strip()]
    todo = [k for k in keys if not (cache_dir / f"{k}.laz").exists() or (cache_dir / f"{k}.laz").stat().st_size == 0]

    def fetch_one(key: str) -> None:
        (cache_dir / f"{key}.laz").write_bytes(curl_bytes(f"{EPT_BUCKET_URL}/{PBSP_LIDAR_PROJECT}/ept-data/{key}.laz", timeout=60))

    with ThreadPoolExecutor(max_workers=10) as ex:
        for fut in as_completed([ex.submit(fetch_one, k) for k in todo]):
            fut.result()


def load_ept_points_for_features(
    code: str, proj: str, feats: list[dict[str, Any]], allow_remote: bool = True
) -> tuple[np.ndarray, np.ndarray, np.ndarray, np.ndarray, int]:
    """Load LAZ points covering feats (locally cached first, remote AWS EPT if allowed)."""
    polys_3857 = [shp_transform(TO_3857, shape(f["geometry"])) for f in feats]
    mean_lat = sum(f["properties"]["centroid_lat"] for f in feats) / len(feats)
    ring_15 = 15.0 / math.cos(math.radians(mean_lat))
    union_target = unary_union([g.buffer(ring_15) for g in polys_3857])

    if proj == PBSP_LIDAR_PROJECT:
        if allow_remote:
            fetch_pbsp_tiles()
        x, y, z, c = load_local_laz_points(code, proj, union_target.bounds)
        return x, y, z, c, 12
    if not allow_remote:
        x, y, z, c = load_local_laz_points(code, proj, union_target.bounds)
        return x, y, z, c, 12

    base_url = f"{EPT_BUCKET_URL}/{proj}"
    ept = curl_json(f"{base_url}/ept.json", timeout=30)
    horiz = str((ept.get("srs") or {}).get("horizontal", ""))
    assert horiz == "3857", f"Unexpected EPT SRS horizontal={horiz} for {proj}"
    chunks, used_depth = _collect_ept_chunks_adaptive(base_url, ept, union_target)
    cache_dir = EPT_CACHE / proj
    cache_dir.mkdir(parents=True, exist_ok=True)

    def fetch_one(key: str):
        p = cache_dir / f"{key}.laz"
        if not p.exists() or p.stat().st_size == 0:
            p.write_bytes(curl_bytes(f"{base_url}/ept-data/{key}.laz", timeout=60))
        las = laspy.read(p)
        return np.asarray(las.x), np.asarray(las.y), np.asarray(las.z), np.asarray(las.classification)

    xs, ys, zs, cs = [], [], [], []
    with ThreadPoolExecutor(max_workers=10) as ex:
        futs = [ex.submit(fetch_one, k) for k, _ in chunks]
        for fut in as_completed(futs):
            x, y, z, c = fut.result()
            xs.append(x)
            ys.append(y)
            zs.append(z)
            cs.append(c)
    if not xs:
        empty = np.array([], dtype=np.float64)
        return empty, empty, empty, np.array([], dtype=np.uint8), used_depth
    return np.concatenate(xs), np.concatenate(ys), np.concatenate(zs), np.concatenate(cs), used_depth


GROUND_RING_M = (3.0, 15.0)   # ground calibration ring around the outline
ROOF_ERODE_M = 1.0             # roof returns come from the outline eroded by this much
ROOF_WINDOW_M = (1.8, 45.0)    # returns this far above ground count as roof


def ground_and_roof(
    poly: Any, lx: np.ndarray, ly: np.ndarray, lz: np.ndarray, lcls: np.ndarray, m_to_3857: float
) -> tuple[np.ndarray, str, np.ndarray, np.ndarray]:
    """Ground and roof returns of one footprint (EPSG:3857 polygon and points near it).

    Ground: class-2 returns in a 3-15 m ring outside the outline (8 or more), else the lowest 15% of all ring returns.
    Roof: returns inside the outline eroded 1 m (the whole outline when the eroded one is small or nearly empty),
    1.8-45 m above the ground median.
    -> (ground z, ground method, inside-outline mask, roof heights in m above ground)
    """
    if not len(lx):
        return np.array([]), "none", np.array([], dtype=bool), np.array([])
    ring = poly.buffer(GROUND_RING_M[1] * m_to_3857).difference(poly.buffer(GROUND_RING_M[0] * m_to_3857))
    in_ring = contains_xy(ring, lx, ly)
    ring_gnd = lz[in_ring & (lcls == 2)]
    gnd_method = "ring_class2"
    if len(ring_gnd) < 8:
        ring_all = lz[in_ring]
        if len(ring_all) >= 8:
            ring_gnd = ring_all[ring_all <= np.percentile(ring_all, 15)]
            gnd_method = "ring_p15"
        else:
            ring_gnd = np.array([])
            gnd_method = "none"

    core = poly.buffer(-ROOF_ERODE_M * m_to_3857)
    if not core.is_empty and core.area > 0.25 * poly.area:
        in_bldg = contains_xy(core, lx, ly)
        if in_bldg.sum() < 12:
            in_bldg = contains_xy(poly, lx, ly)
    else:
        in_bldg = contains_xy(poly, lx, ly)

    roof = np.array([])
    if len(ring_gnd) and in_bldg.any():
        rel_z = lz[in_bldg] - float(np.median(ring_gnd))
        roof = rel_z[(rel_z >= ROOF_WINDOW_M[0]) & (rel_z <= ROOF_WINDOW_M[1])]
    return ring_gnd, gnd_method, in_bldg, roof


def compute_footprint_height_rows(
    code: str,
    proj: str | None,
    feats: list[dict[str, Any]],
    px: np.ndarray,
    py: np.ndarray,
    pz: np.ndarray,
    pcls: np.ndarray,
    used_depth: int | str = 12,
    footprint_source: str = "usa_structures",
) -> list[dict[str, Any]]:
    """
    Compute per-footprint roof percentiles (ft AGL) from LiDAR arrays (ground_and_roof).
    """
    if not feats:
        return []
    mean_lat = sum(f["properties"]["centroid_lat"] for f in feats) / len(feats)
    m_to_3857 = 1.0 / math.cos(math.radians(mean_lat))
    ring_15 = GROUND_RING_M[1] * m_to_3857

    rows: list[dict[str, Any]] = []
    for feat in feats:
        p = feat["properties"]
        if not proj:
            rows.append({
                "cdcr_code": code,
                "footprint_id": p["footprint_id"],
                "in_rapt_boundary": p["in_rapt_boundary"],
                "other_rapt_code": p.get("other_rapt_code", ""),
                "dist_to_rapt_m": p.get("dist_to_rapt_m", 0.0),
                "usa_structures_build_id": p.get("BUILD_ID", ""),
                "occ_cls": p.get("OCC_CLS", ""),
                "prim_occ": p.get("PRIM_OCC", ""),
                "lat": p["centroid_lat"],
                "lon": p["centroid_lon"],
                "footprint_sqft": round(p["SQFEET"], 1) if p.get("SQFEET") else "",
                "pts_inside": 0,
                "roof_pts": 0,
                "ground_pts": 0,
                "ground_method": "no_ept",
                "ground_slope_ft": "",
                "roof_p10_ft": "",
                "roof_p25_ft": "",
                "roof_p50_ft": "",
                "roof_p75_ft": "",
                "roof_p90_ft": "",
                "roof_p98_ft": "",
                "roof_spread_ft": "",
                "multi_tier_flag": "no",
                "zero_roof_flag": "yes",
                "bldg_cls_counts": "{}",
                "lidar_project": "",
                "ept_depth": "",
                "footprint_source": p.get("footprint_source", footprint_source),
                "height_source": "none",
            })
            continue

        poly = shp_transform(TO_3857, shape(feat["geometry"]))
        bx0, by0, bx1, by1 = poly.bounds
        if len(px):
            bmask = (px >= bx0 - ring_15) & (px <= bx1 + ring_15) & (py >= by0 - ring_15) & (py <= by1 + ring_15)
            lx, ly, lz, lcls = px[bmask], py[bmask], pz[bmask], pcls[bmask]
        else:
            lx = ly = lz = lcls = np.array([])

        ring_gnd, gnd_method, in_bldg, roof = ground_and_roof(poly, lx, ly, lz, lcls, m_to_3857)
        bcls = lcls[in_bldg] if len(lx) else np.array([])
        gslope_ft = (float((np.percentile(ring_gnd, 90) - np.percentile(ring_gnd, 10)) * M_TO_FT)
                     if len(ring_gnd) and in_bldg.any() else None)

        cls_counts = {int(k): int(v) for k, v in zip(*np.unique(bcls, return_counts=True))} if len(bcls) else {}
        has_roof = len(roof) >= 5
        p10 = round(float(np.percentile(roof, 10)) * M_TO_FT, 1) if has_roof else ""
        p25 = round(float(np.percentile(roof, 25)) * M_TO_FT, 1) if has_roof else ""
        p50 = round(float(np.percentile(roof, 50)) * M_TO_FT, 1) if has_roof else ""
        p75 = round(float(np.percentile(roof, 75)) * M_TO_FT, 1) if has_roof else ""
        p90 = round(float(np.percentile(roof, 90)) * M_TO_FT, 1) if has_roof else ""
        p98 = round(float(np.percentile(roof, 98)) * M_TO_FT, 1) if has_roof else ""
        spread = round(p90 - p25, 1) if has_roof else ""

        rows.append({
            "cdcr_code": code,
            "footprint_id": p["footprint_id"],
            "in_rapt_boundary": p["in_rapt_boundary"],
            "other_rapt_code": p.get("other_rapt_code", ""),
            "dist_to_rapt_m": p.get("dist_to_rapt_m", 0.0),
            "usa_structures_build_id": p.get("BUILD_ID", ""),
            "occ_cls": p.get("OCC_CLS", ""),
            "prim_occ": p.get("PRIM_OCC", ""),
            "lat": p["centroid_lat"],
            "lon": p["centroid_lon"],
            "footprint_sqft": round(p["SQFEET"], 1) if p.get("SQFEET") else "",
            "pts_inside": int(in_bldg.sum()) if len(in_bldg) else 0,
            "roof_pts": int(len(roof)),
            "ground_pts": int(len(ring_gnd)),
            "ground_method": gnd_method,
            "ground_slope_ft": round(gslope_ft, 1) if gslope_ft is not None else "",
            "roof_p10_ft": p10,
            "roof_p25_ft": p25,
            "roof_p50_ft": p50,
            "roof_p75_ft": p75,
            "roof_p90_ft": p90,
            "roof_p98_ft": p98,
            "roof_spread_ft": spread,
            "multi_tier_flag": "yes" if (has_roof and spread >= 4.5) else "no",
            "zero_roof_flag": "no" if has_roof else "yes",
            "bldg_cls_counts": json.dumps(cls_counts),
            "lidar_project": proj,
            "ept_depth": used_depth,
            "footprint_source": p.get("footprint_source", footprint_source),
            "height_source": f"usgs_3dep_ept:{proj}" if has_roof else "none",
        })
    return rows
