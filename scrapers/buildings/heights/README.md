# Building heights and footprints

These scripts build `data/buildings/building_heights.csv` and `data/buildings/building_footprints.geojson`: 2,011 standing buildings and shade canopies at the 34 adult CDCR institutions, with roof heights from USGS LiDAR collected 2014–2023 and each footprint checked against 2024 NAIP aerial images.

## Scripts

| Script | What it does |
| :--- | :--- |
| [`fetch_sources.py`](fetch_sources.py) | Downloads FEMA USA Structures footprints inside each prison's boundary plus 300 m, the 2024 NAIP images and the LiDAR points; measures roof heights; draws boundary check images. |
| [`reconcile_footprints.py`](reconcile_footprints.py) | Adds standing buildings the FEMA footprints miss, from Overture Maps (`-ovt-` IDs) and from LiDAR and NAIP (`-lid-` IDs), and sorts footprints with no LiDAR roof by checking the 2024 images. |
| [`building_features.py`](building_features.py) | Measures each footprint's shape and the roof levels in its LiDAR points (`sub_tier_heights_ft`); the method is in the script's docstring. |
| [`classify_stories.py`](classify_stories.py) | Assigns each building a category, a housing design and a story count, checked against SPI's structure records. |
| [`build_building_heights.py`](build_building_heights.py) | Runs the steps, keeps standing buildings and canopies inside the boundaries, and writes the two published files. |
| [`build_footprint_places.py`](build_footprint_places.py) | Links footprints to places in `data/buildings/locations/`: by OpenStreetMap building name (`footprint_places.csv`) and, for place sets, by count (`footprint_sets.csv`). |
| [`footprint_ids.py`](footprint_ids.py) | Keeps footprint IDs fixed from run to run (see `footprint_ids.csv` below). |
| [`common.py`](common.py) | Shared paths, LiDAR and NAIP loaders, and the roof height measure: percentiles (`p10`–`p98`) of the roof points above the ground around each building. |

## Hand decisions

Every run reads these files:

- [`footprint_ids.csv`](footprint_ids.csv): the source record behind each footprint ID, so IDs don't move when a source changes. A new record gets the next free number; a record missing from its source stops the build. Its `lidar_scan` rows are the LiDAR and NAIP candidates kept as buildings.
- [`triage_overrides.json`](triage_overrides.json): footprints with no LiDAR roof that the 2024 images show standing, such as buildings put up after the LiDAR was collected.
- [`footprint_merges.json`](footprint_merges.json): LiDAR patches joined to a main footprint. `merge` joins the outlines and recomputes the roof heights; `sliver` drops a strip of the same roof.
- [`footprint_redraws.geojson`](footprint_redraws.geojson): outlines traced from LiDAR roof edges, replacing source outlines that don't match the standing buildings (`drop` lists the replaced IDs).
- [`housing_overrides.json`](housing_overrides.json): category, housing design and story count set by hand from the aerial images, LiDAR roof levels and SPI.
- [`lidar_collections.csv`](lidar_collections.csv): the LiDAR collection used for each prison, fixed because the USGS index adds newer collections over time. [`pbsp_lidar_tiles.txt`](pbsp_lidar_tiles.txt) lists the tiles for PBSP, whose collection isn't in the USGS index. `common.OVERTURE_RELEASE` fixes the Overture release.

## Running

The scripts need `laspy[lazrs]`, `rasterio`, `shapely`, `pyproj`, `numpy`, `pillow` and `overturemaps`.

The downloads (prison boundaries, the USGS LiDAR index and tiles, FEMA USA Structures, Overture and NAIP; about 2 GB) and the working tables are too big for the repository. They go in the gitignored `.cache/building_heights/` (`downloads/` and `intermediate/`); set `BUILDING_HEIGHTS_CACHE` to use another folder. On a fresh copy, run every stage once:

```bash
python3 scrapers/buildings/heights/build_building_heights.py --fetch --reconcile --triage
```

After that, the plain command applies the hand decisions, classifies and exports from the cache:

```bash
python3 scrapers/buildings/heights/build_building_heights.py
```

A fresh download reproduces the published tables while the sources stay online; Overture removes old releases after a while.

## Check images

[`qa_images/`](qa_images/) has one image per institution, with each housing building colored by story count over the 2024 NAIP image and labeled with its footprint ID and story estimate: cyan for one story, gold two, magenta three, red four or five, green non-housing and teal canopies. The NAIP images behind them, compressed to RGB GeoTIFFs that keep their georeferencing, are in [`sources/imagery/naip_2024_rgb/`](../../sources/imagery/naip_2024_rgb/). `--fetch` downloads the full four-band images (about 250 MB) used to find vegetation in the LiDAR scan.
