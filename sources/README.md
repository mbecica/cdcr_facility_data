# Sources

Raw inputs to the tables in `data/`, as published. Most are large PDFs and aren't stored in this repository; each topic README in `data/` links to the source and names the folder it goes in.

[`powerbi_query_api.md`](powerbi_query_api.md) describes how to read CDCR's Power BI dashboards through their query endpoint, without a browser.

`sb601_open_data/` is kept here: the SB 601 data download, data dictionary, and counting rules from [data.ca.gov](https://data.ca.gov/dataset/sb601-reporting).

`imagery/naip_2024_rgb/` has the 2024 USDA NAIP aerial images of the 34 adult institutions, each clipped to the prison boundary plus 300 m and compressed, used by [`scrapers/buildings/heights/`](../scrapers/buildings/heights/README.md).

`openstreetmap/osm_cdcr_buildings.csv` has the OpenStreetMap buildings inside the prison boundaries, as downloaded; their names link footprints to places in `data/buildings/locations/`.
