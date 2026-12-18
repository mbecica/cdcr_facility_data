"""
Pinned footprint IDs.

Every hand decision (housing_overrides.json, footprint_merges.json, footprint_redraws.geojson, triage_overrides.json)
and every published table is keyed by footprint ID, so the IDs must not move when a source changes. footprint_ids.csv
maps each ID to the source record it stands for:

  source          source_key
  usa_structures  FEMA USA Structures BUILD_ID                        ({CODE}-fp-NNN)
  overture        Overture building id                                ({CODE}-ovt-NNN)
  usa_structures_outside  BUILD_ID of a building outside the boundary kept for a log location
                  (log_location_footprints.csv)                       ({CODE}-fp-NNN)
  lidar_scan      centroid "lat,lon" of an accepted LiDAR+NAIP scan   ({CODE}-lid-NNN); only listed candidates are added
  redraw          footprint_redraws.geojson                           (IDs drawn by hand; reserved here)

A source record not in the file gets the next free number for its prison and kind, and the file is rewritten with it.
A pinned record missing from the source stops the build with a list. A lidar_scan row with a blank footprint_id
accepts that scan candidate; it is numbered on the next run.
"""
from __future__ import annotations

import csv
import re
from pathlib import Path
from typing import Any, Iterable

PIN_PATH = Path(__file__).with_name("footprint_ids.csv")
PIN_COLS = ["cdcr_code", "footprint_id", "source", "source_key"]
KIND_BY_SOURCE = {"usa_structures": "fp", "usa_structures_outside": "fp", "overture": "ovt", "lidar_scan": "lid"}


def read_pins() -> list[dict[str, str]]:
    if not PIN_PATH.exists():
        return []
    with open(PIN_PATH, newline="") as f:
        return list(csv.DictReader(f))


def write_pins(rows: list[dict[str, str]]) -> None:
    def order(r: dict[str, str]) -> tuple[str, str, int, str]:
        m = re.fullmatch(r".+-([a-z]+)-(\d+)", r["footprint_id"])
        return (r["cdcr_code"], m.group(1), int(m.group(2)), "") if m else (r["cdcr_code"], "~", 0, r["source_key"])
    with open(PIN_PATH, "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=PIN_COLS, lineterminator="\n")
        w.writeheader()
        w.writerows({c: r[c] for c in PIN_COLS} for r in sorted(rows, key=order))


def scan_key(props: dict[str, Any]) -> str:
    """Key for a LiDAR+NAIP scan candidate: its centroid, as the scan writes it."""
    return f"{float(props['centroid_lat']):.7f},{float(props['centroid_lon']):.7f}"


def assign_ids(code: str, source: str, keys: Iterable[str], accepted_only: bool = False) -> dict[str, str]:
    """Return {source_key: footprint_id} for one prison and source, pinning new keys in footprint_ids.csv.

    keys: the source records, in the order new ones are numbered.
    accepted_only: return only keys already listed (lidar_scan); unlisted keys are skipped, not added.
    """
    prefix = f"{code}-{KIND_BY_SOURCE[source]}-"
    keys = list(keys)
    rows = read_pins()
    pinned = {r["source_key"]: r for r in rows if r["cdcr_code"] == code and r["source"] == source}

    present = set(keys)
    missing = sorted(r["footprint_id"] or r["source_key"] for k, r in pinned.items() if k not in present)
    if missing:
        raise SystemExit(
            f"{code}: {len(missing)} pinned {source} footprint(s) are no longer in the source: {', '.join(missing)}\n"
            f"Check the source change and the decisions keyed on these IDs, then edit {PIN_PATH.name}."
        )

    used = [int(m.group(1)) for r in rows if (m := re.fullmatch(re.escape(prefix) + r"(\d+)", r["footprint_id"]))]
    next_num = max(used, default=0) + 1
    out: dict[str, str] = {}
    changed = False
    for k in keys:
        r = pinned.get(k)
        if r is None:
            if accepted_only:
                continue
            r = {"cdcr_code": code, "footprint_id": "", "source": source, "source_key": k}
            rows.append(r)
        if not r["footprint_id"]:
            r["footprint_id"] = f"{prefix}{next_num:03d}"
            next_num += 1
            changed = True
            print(f"new footprint ID {r['footprint_id']} ({source} {k})")
        out[k] = r["footprint_id"]
    if changed:
        write_pins(rows)
    return out
