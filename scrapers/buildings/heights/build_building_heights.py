#!/usr/bin/env python3
"""
Build and export final CDCR building heights & footprints deliverables into data/buildings/.

Stages, in order:
  --fetch      download the public sources into .cache/building_heights/downloads/ (prison boundaries, USGS
               LiDAR index and tiles, FEMA USA Structures, NAIP) and measure roof heights per footprint
  --reconcile  add Overture outlines, scan LiDAR + NAIP for buildings with no outline, and add the ones listed
               in footprint_ids.csv (which pins every footprint ID to its source record)
  --triage     sort footprints with no roof returns using NAIP and triage_overrides.json
  (always)     apply footprint_merges.json and footprint_redraws.geojson, rebuild building_features.csv when
               its inputs changed, classify buildings and stories (housing_overrides.json), and export:
                 - data/buildings/building_heights.csv
                 - data/buildings/building_footprints.geojson

Working tables are written to .cache/building_heights/intermediate/. On a fresh copy of the repository run
all stages once:  python3 scrapers/buildings/heights/build_building_heights.py --fetch --reconcile --triage
"""
from __future__ import annotations

import argparse
import collections
import csv
import io
import json
import math
from pathlib import Path
from typing import Any

from shapely.geometry import mapping, shape
from shapely.ops import transform as shp_transform, unary_union

from building_features import build_features, features_stale
from classify_stories import run_classify
from common import (
    DATA_BUILDINGS, FP_DIR, HT_DIR, LOG_KEEP_STATUS, LOG_KEEPS_PATH, ROOT, SQM_TO_SQFT, SUMMARY_CSV, TO_3857,
    TO_4326, compute_footprint_height_rows, edited_csv, edited_geojson, in_layer, load_local_laz_points,
    require_cache,
)
from fetch_sources import run_fetch
from footprint_ids import assign_ids
from reconcile_footprints import commit_lidar_candidates, reconcile_overture, scan_lidar_residuals, triage_zero_roof

OUT_CSV = DATA_BUILDINGS / "building_heights.csv"
MERGES_PATH = Path(__file__).with_name("footprint_merges.json")
REDRAWS_PATH = Path(__file__).with_name("footprint_redraws.geojson")
OUT_GEOJSON = DATA_BUILDINGS / "building_footprints.geojson"

OUTPUT_COLUMNS = [
    "cdcr_code",
    "footprint_id",
    "usa_structures_build_id",
    "overture_id",
    "lat",
    "lon",
    "footprint_sqft",
    "solidity",
    "footprint_source",
    "building_category",
    "is_housing",
    "housing_prototype",
    "stories",
    "stories_range",
    "story_confidence",
    "story_method",
    "roof_p10_ft",
    "roof_p25_ft",
    "roof_p50_ft",
    "roof_p75_ft",
    "roof_p90_ft",
    "roof_p98_ft",
    "roof_spread_ft",
    "multi_tier_flag",
    "sub_tier_heights_ft",
    "ground_slope_ft",
    "height_source",
    "lidar_project",
    "lidar_year",
]

INT_FIELDS = {"stories", "lidar_year"}
FLOAT_FIELDS = {
    "lat",
    "lon",
    "footprint_sqft",
    "solidity",
    "roof_p10_ft",
    "roof_p25_ft",
    "roof_p50_ft",
    "roof_p75_ft",
    "roof_p90_ft",
    "roof_p98_ft",
    "roof_spread_ft",
    "ground_slope_ft",
}


def typed_geojson_props(row: dict[str, str]) -> dict[str, Any]:
    """Convert CSV string row fields into typed JSON scalar values."""
    props: dict[str, Any] = {}
    for col in OUTPUT_COLUMNS:
        val = row.get(col, "")
        if val == "":
            props[col] = None
        elif col in INT_FIELDS:
            props[col] = int(round(float(val)))
        elif col in FLOAT_FIELDS:
            props[col] = round(float(val), 6) if col in {"lat", "lon"} else float(val)
        else:
            props[col] = val
    return props


def apply_footprint_merges(code: str, gj: dict[str, Any], cols: list[str], rows: list[dict[str, str]]) -> list[dict[str, str]]:
    """Fold pieces listed in footprint_merges.json into their main footprint; return the remaining rows.

    merge: union the two outlines, close the gap, and recompute roof heights from cached LiDAR.
    sliver: drop the piece; the main outline stays as it is.
    """
    specs = json.loads(MERGES_PATH.read_text())
    geo = {ft["properties"]["footprint_id"]: ft for ft in gj["features"]}
    by_id = {r["footprint_id"]: r for r in rows}
    for piece, spec in specs.items():
        if not piece.startswith(f"{code}-"):
            continue
        into = spec["into"]
        missing = [i for i in (piece, into) if i not in by_id or i not in geo]
        if missing:
            raise SystemExit(f"footprint_merges.json: {', '.join(missing)} not in the {code} reconciled tables")
        if spec["mode"] == "merge":
            ft, row = geo[into], by_id[into]
            k = 1.0 / math.cos(math.radians(float(row["lat"])))
            g = unary_union([shp_transform(TO_3857, shape(geo[i]["geometry"])) for i in (into, piece)])
            g = g.buffer(3 * k, join_style=2).buffer(-3 * k, join_style=2)
            wgs = shp_transform(TO_4326, g)
            c = wgs.centroid
            ft["geometry"] = mapping(wgs)
            ft["properties"].update(
                SQFEET=g.area / k**2 * SQM_TO_SQFT, centroid_lat=round(c.y, 7), centroid_lon=round(c.x, 7)
            )
            ring = g.buffer(20 * k).bounds
            px, py, pz, pc = load_local_laz_points(code, row["lidar_project"], ring)
            new = compute_footprint_height_rows(code, row["lidar_project"], [ft], px, py, pz, pc, row["ept_depth"])[0]
            keep = {"usa_structures_build_id", "occ_cls", "prim_occ", "footprint_source"}
            row.update({c: str(v) for c, v in new.items() if c in cols and c not in keep})
        rows = [r for r in rows if r["footprint_id"] != piece]
        gj["features"] = [ft for ft in gj["features"] if ft["properties"]["footprint_id"] != piece]
        del by_id[piece], geo[piece]
        print(f"{spec['mode']:6s} {piece} -> {into}")
    return rows


def apply_footprint_redraws(code: str, gj: dict[str, Any], cols: list[str], rows: list[dict[str, str]]) -> list[dict[str, str]]:
    """Replace outlines listed in footprint_redraws.geojson with LiDAR-traced ones; return the new rows."""
    spec = json.loads(REDRAWS_PATH.read_text())
    new = [ft for ft in spec["features"] if ft["properties"]["cdcr_code"] == code]
    drop = {i for i in spec["drop"] if i.startswith(f"{code}-")}
    if not new and not drop:
        return rows
    new_ids = {ft["properties"]["footprint_id"] for ft in new}
    have = {r["footprint_id"] for r in rows}
    if drop - have:
        raise SystemExit(f"footprint_redraws.geojson drops {', '.join(sorted(drop - have))}, not in the {code} reconciled tables")
    if new_ids & have:
        raise SystemExit(f"footprint_redraws.geojson adds {', '.join(sorted(new_ids & have))}, already in the {code} reconciled tables")
    base = next(r for r in rows if r["triage_status"] == "valid_standing" and r["in_rapt_boundary"] == "yes")
    rows = [r for r in rows if r["footprint_id"] not in drop]
    gj["features"] = [f for f in gj["features"] if f["properties"]["footprint_id"] not in drop]
    for ft in new:
        fid = ft["properties"]["footprint_id"]
        g = shp_transform(TO_3857, shape(ft["geometry"]))
        c = shape(ft["geometry"]).centroid
        k = 1.0 / math.cos(math.radians(c.y))
        props = {
            "footprint_id": fid, "in_rapt_boundary": "yes", "other_rapt_code": "", "dist_to_rapt_m": 0.0,
            "BUILD_ID": "", "OCC_CLS": "", "PRIM_OCC": "", "SQFEET": g.area / k**2 * SQM_TO_SQFT,
            "centroid_lon": round(c.x, 7), "centroid_lat": round(c.y, 7), "footprint_source": "lidar_naip_patch",
        }
        feat = {"type": "Feature", "properties": props, "geometry": ft["geometry"]}
        pts = load_local_laz_points(code, base["lidar_project"], g.buffer(20 * k).bounds)
        hr = compute_footprint_height_rows(code, base["lidar_project"], [feat], *pts, base["ept_depth"], "lidar_naip_patch")[0]
        row = {c: "" for c in cols}
        row.update({c: base[c] for c in ("perimeter_status", "is_closed_facility", "cond_roofs_2026",
                                         "mpar_last_roof_year", "post_lidar_roof_project_flag") if c in cols})
        row.update({c: str(v) for c, v in hr.items() if c in cols})
        row.update(triage_status="valid_standing", building_category="standing_unclassified")
        rows.append(row)
        gj["features"].append(feat)
    print(f"redraw {code}: dropped {len(drop)}, added {len(new)}")
    return rows


def apply_log_keeps(code: str, gj: dict[str, Any], rows: list[dict[str, str]]) -> None:
    """Keep the outside-boundary buildings listed in log_location_footprints.csv, under pinned {CODE}-fp-NNN IDs.

    Outside footprints are numbered {CODE}-buf-NNN by distance at each fetch, so a kept one is pinned by its
    USA Structures BUILD_ID. in_rapt_boundary stays "no"; perimeter_status marks the row as kept.
    """
    with open(LOG_KEEPS_PATH, newline="") as f:
        want = [r["usa_structures_build_id"] for r in csv.DictReader(f) if r["cdcr_code"] == code]
    if not want:
        return
    outside = {r["usa_structures_build_id"]: r for r in rows if r["in_rapt_boundary"] == "no" and not r["other_rapt_code"]}
    missing = [k for k in want if k not in outside]
    if missing:
        raise SystemExit(f"{LOG_KEEPS_PATH.name}: {code} BUILD_ID(s) {', '.join(missing)} not among its outside footprints")
    ids = assign_ids(code, "usa_structures_outside", want)
    renamed = {}
    for k in want:
        r = outside[k]
        renamed[r["footprint_id"]] = ids[k]
        r.update(footprint_id=ids[k], perimeter_status=LOG_KEEP_STATUS)
    for ft in gj["features"]:
        old = ft["properties"]["footprint_id"]
        if old in renamed:
            ft["properties"]["footprint_id"] = renamed[old]


def apply_footprint_edits() -> None:
    """Write {CODE}_edited.geojson/.csv: the reconciled outlines and triaged rows with the hand merges and redraws.

    The reconciled and triaged tables are never changed here, so any stage can be rerun on its own.
    """
    for tri_path in sorted(HT_DIR.glob("*_triaged.csv")):
        code = tri_path.name.split("_")[0]
        gj = json.loads((FP_DIR / f"{code}_reconciled.geojson").read_text())
        with open(tri_path) as f:
            reader = csv.DictReader(f)
            cols, rows = list(reader.fieldnames or []), list(reader)
        apply_log_keeps(code, gj, rows)
        rows = apply_footprint_merges(code, gj, cols, rows)
        rows = apply_footprint_redraws(code, gj, cols, rows)
        buf = io.StringIO(newline="")
        w = csv.DictWriter(buf, fieldnames=cols)
        w.writeheader()
        w.writerows(rows)
        # Rewrite only on a change, so building_features.csv is rebuilt only when its inputs changed.
        for path, text in ((edited_csv(code), buf.getvalue()), (edited_geojson(code), json.dumps(gj))):
            data = text.encode()
            if not path.exists() or path.read_bytes() != data:
                path.write_bytes(data)


def export_deliverables() -> None:
    """Export final standing buildings and shade canopies into data/buildings/: those inside the boundaries,
    plus the outside buildings kept for log locations (log_location_footprints.csv)."""
    with open(ROOT / "data" / "institutions.csv") as f:
        codes = sorted(r["cdcr_code"] for r in csv.DictReader(f))
    with open(SUMMARY_CSV) as f:
        lidar_year_by_code = {r["cdcr_code"]: r["lidar_year"] for r in csv.DictReader(f)}

    out_rows: list[dict[str, str]] = []
    geojson_features: list[dict[str, Any]] = []

    for code in codes:
        classified_csv = HT_DIR / f"{code}_classified.csv"
        reconciled_gj = edited_geojson(code)

        with open(classified_csv) as f:
            standing_rows = [
                r
                for r in csv.DictReader(f)
                if in_layer(r)
                and r["triage_status"] in ("valid_standing", "new_post_lidar_bldg")
            ]

        geom_by_id = {
            ft["properties"]["footprint_id"]: ft["geometry"]
            for ft in json.loads(reconciled_gj.read_text())["features"]
        }

        lidar_yr = lidar_year_by_code.get(code, "")
        for r in standing_rows:
            fid = r["footprint_id"]
            if fid not in geom_by_id:
                raise KeyError(f"Missing reconciled GeoJSON geometry for {fid}")
            merged = dict(r)
            merged["lidar_year"] = lidar_yr
            clean_row = {col: merged.get(col, "") for col in OUTPUT_COLUMNS}
            out_rows.append(clean_row)
            geojson_features.append({
                "type": "Feature",
                "properties": typed_geojson_props(clean_row),
                "geometry": geom_by_id[fid],
            })

    OUT_CSV.parent.mkdir(parents=True, exist_ok=True)
    with open(OUT_CSV, "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=OUTPUT_COLUMNS)
        w.writeheader()
        w.writerows(out_rows)

    OUT_GEOJSON.write_text(json.dumps({"type": "FeatureCollection", "features": geojson_features}))

    cats = collections.Counter(r["building_category"] for r in out_rows)
    h_rows = [r for r in out_rows if r["is_housing"] == "yes"]
    conf = collections.Counter(r["story_confidence"] for r in out_rows)
    print(f"\nInstitutions exported : {len({r['cdcr_code'] for r in out_rows})} / {len(codes)}")
    print(f"Total buildings/canopies: {len(out_rows)}")
    print(f"Categories            : {dict(sorted(cats.items()))}")
    print(f"Housing units         : {len(h_rows)} (stories filled={sum(1 for r in h_rows if r['stories'])})")
    print(f"Story confidence      : {dict(sorted(conf.items()))}")
    print(f"Wrote {OUT_CSV.relative_to(ROOT)}")
    print(f"Wrote {OUT_GEOJSON.relative_to(ROOT)}")


def main() -> None:
    parser = argparse.ArgumentParser(description="Build CDCR building heights CSV and footprints GeoJSON.")
    parser.add_argument("--fetch", action="store_true", help="Re-run source fetching & raw EPT extraction")
    parser.add_argument("--reconcile", action="store_true", help="Re-run Overture reconciliation & residual LiDAR scan")
    parser.add_argument("--triage", action="store_true", help="Re-run zero-roof triage before classification")
    parser.add_argument("--qa-png", action="store_true", help="Render housing QA overlay PNGs during classification")
    parser.add_argument("--only", nargs="*", help="Limit --fetch, --reconcile, --triage and --qa-png to these codes; "
                        "the merges, classification and export always cover every prison")
    args = parser.parse_args()

    if args.fetch:
        run_fetch(only=args.only)
    if args.reconcile:
        reconcile_overture(only=args.only)
        scan_lidar_residuals(only=args.only)
        commit_lidar_candidates(only=args.only)
    if args.triage:
        triage_zero_roof(render_sheets=args.qa_png, only=args.only)

    require_cache()
    apply_footprint_edits()
    if features_stale():
        build_features()
    run_classify(qa_png=args.qa_png, codes=args.only)
    export_deliverables()


if __name__ == "__main__":
    main()
