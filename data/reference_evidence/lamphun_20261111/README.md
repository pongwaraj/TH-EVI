# Lamphun reference evidence

Batch collected/reviewed 11–12 November 2026. This directory retains compact
source records, verification results and the six original CSV files in `before/`.
The larger raw downloads remain in gitignored `data/raw/lamphun_20261111/`.

- `doh_lamphun_2568_source.csv`: the 25 Lamphun rows from the official DOH 2568 CSV; URL/hash and cross-check are in `aadt_verification.json`.
- `dlt_verification.json`: checked segment values and Ror.1–3 summary from the official 31 October 2026 workbook, including its hash.
- `poi_osm_objects.json`: original map objects selected for the POI layer.
- `district_boundaries.json`: assembled outer/inner rings of the eight OSM administrative relations used to detect wrong-province/district pins; not cadastral boundaries.
- `operator_station_records.json`: scoped PEA, EGAT and MG records. PEA transient SOC/energy/customer telemetry is excluded. A record's review date is not proof of current charger availability.
- `public_inventory_snapshot.json`: the public directory's 18 returned records, with 17 inside Lamphun and one Tesla Lampang record excluded by its coordinates.
- `competitor_verification_queue.csv`: six mapped AC-only venues requiring owner/operator access and hardware confirmation; coordinates are present and they are displayed as AC map context.
- `poi_review.json`, `competitor_review.json`, `context_review.json`: scope, retired IDs and outstanding limitations.

OpenStreetMap-derived objects and boundary geometry: © OpenStreetMap
contributors, [Open Data Commons Open Database License](https://www.openstreetmap.org/copyright).
The original Overpass query is stored with the raw snapshot. Venue map points
and polygon centres are not field-surveyed vehicle entrances.

The source standard and remaining release gates are documented in
`docs/northern_core_province_data_standard.md` and
`docs/lamphun_reference_readiness_20261112.md`. This evidence package does not
claim a complete census of all physical venues/chargers or validated demand.
