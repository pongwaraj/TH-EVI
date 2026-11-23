# Province Data Injection Progress

Last updated: 2026-11-12

This file is the shared progress tracker for AI agents working on province data injection.

Before starting work, read this file and choose one province with a clear next action. After finishing, update the relevant row and append a short work log entry.

Status values:

- `not_started`: no usable province layer yet
- `partial_csv`: some seed files exist, but gaps remain
- `staged_csv`: complete enough CSV seed package exists
- `schema_needed`: data is ready, but DB reference tables are missing
- `imported_db`: imported into DB reference tables
- `verified`: app/API checks pass and data is proposal-ready
- `blocked`: cannot proceed without source access, schema decision, or human review
- `provisional`: work was added, but a stronger review has not yet confirmed that the log claims match the code and sources

## Logging Rules

Every future work-log entry must separate:

- what changed in code
- what changed only in CSV
- what is source-verified
- what is still estimated

Never write "verified", "active", or "official-source derived" without direct evidence from the files and a cross-check if relevant.

## Audit Note

Parts of the historical log below were written before the stricter evidence rules were added.
Treat older entries as **provisional** unless a stronger review has reconfirmed the claims against code and source files.

Specific entries that contain unconfirmed strong claims:

- **2026-06-03 DOPA batch**: claimed "48/48 passed" and "all 12 provinces load correctly with population weights" — test command not recorded; scoring activation not confirmed with a code-line reference. Do not treat this as verified until `th_evi/spatial.py → district_node_field()` is read and the `population_weight` multiply line is confirmed.
- **2026-06-03 Lamphun/Nan batch**: AADT rows claimed as "from DOH aadt_2566.csv" — cross-check match rate was not recorded. Treat as `seed_estimate` confidence until a route+km+aadt cross-check is completed.
- **2026-06-03 DB batch**: "48/48 passed" — test command not recorded. DB ingestion rows (928 district_population, 163 aadt_segments, etc.) are plausible but were not independently verified against source files.

## Current Province Matrix

| Province | Slug | AADT | DLT | DOPA | POI | Competitors | District Nodes | Heat Zones | DB Status | Current Status | Next Action |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---|---|---|
| Chiang Mai | chiang_mai | partial | raw_global | staged_csv | partial | partial_verified | partial | partial | ref_imported | provisional | Reconfirm DOPA scoring activation; verify competitor accuracy. |
| Chiang Rai | chiang_rai | partial | raw_global | staged_csv | partial | partial | partial | partial | ref_imported | provisional | Review POI/competitor coverage and reconfirm source claims. |
| Lampang | lampang | partial | raw_global | staged_csv | partial | partial | partial | partial | ref_imported | provisional | Add missing POI detail and verify competitor/source claims. |
| Lamphun | lamphun | source_checked_2568_chainage_only | checked_20261031_runtime_anchor_and_12_month_new_Ror1_flow | DOPA_2568_reconciled | 44_sourced_8_districts | 11_DC_mixed_6_AC_mapped_mixed_evidence | 8_sourced_service_anchors | 5_assumption_labelled | local_parity_only | partial_csv | Confirm counter geolocation and operator hardware/access; future traffic and demand remain unvalidated. Phase hold. See lamphun_reference_readiness_20261112.md. |
| Nan | nan | partial | raw_global | staged_csv | partial | partial | partial | partial | ref_imported | provisional | Reconfirm source claims and POI/competitor accuracy. |
| Phayao | phayao | partial | raw_global | staged_csv | partial | partial | partial | partial | ref_imported | provisional | Verify POI/competitors and reconfirm DOPA scoring status. |
| Phrae | phrae | partial | raw_global | staged_csv | partial_detailed | partial_detailed | partial | partial | ref_imported | provisional | Verify detailed seed rows; audit Den Chai competitors. |
| Khon Kaen | khon_kaen | partial | raw_global | staged_csv | partial | partial | partial | partial | ref_imported | provisional | Verify central competitors and recheck district-node scoring claims. |
| Udon Thani | udon_thani | partial | raw_global | staged_csv | partial | partial | partial | partial | ref_imported | provisional | Verify city/ring-road competitors and recheck district-node scoring claims. |
| Ubon Ratchathani | ubon_ratchathani | partial | raw_global | staged_csv | partial | partial | partial | partial | ref_imported | provisional | Verify Central/ring-road/airport competitors and recheck district-node scoring claims. |
| Nong Khai | nong_khai | partial | raw_global | staged_csv | partial | partial | partial | partial | ref_imported | provisional | Verify border/city competitors and recheck district-node scoring claims. |
| Mae Hong Son | mae_hong_son | partial | raw_global | staged_csv | partial | partial | partial | partial | ref_imported | blocked | Compare `data/aadt_mae_hong_son_seed.csv` against DOH `aadt_2566.csv` on route+km+aadt. Rows that do not match must be downgraded to `seed_estimate` confidence and DOH label removed. Until cross-check is complete, do not use this province as an AADT reference. |
| Phuket | phuket | staged_csv | raw_global | staged_csv | partial | partial | partial | partial | csv_only | provisional | Verify competitor rows against operator apps and inspect heat map visually for coastal/offshore spillover. |

Legend:

- `raw_global`: data exists in a global raw file but has not been injected into province reference tables.
- `partial`: some seed data exists but should not be treated as complete.
- `partial_verified`: some rows have stronger verification, but the province layer still needs normalization.
- `partial_detailed`: detailed seed files exist for part of the province layer.
- `missing`: no meaningful province-specific seed file is present yet.
- `provisional`: historical or recent work exists, but claims have not yet been fully reconciled against code and source files.
- `ref_imported`: reference data (AADT, POI, competitors, district population) has been imported into DB reference tables from CSV seed files.

## Layer Completion Definition

### AADT

Complete when the province has:

- major highway corridors
- city/ring-road corridors where relevant
- route number, segment name, year, AADT, coordinate or segment midpoint
- confidence and source

### DLT

Complete when the province has:

- active fleet or new registration by province
- BEV count or fuel-type split
- year/month
- source and confidence

### DOPA

Complete when the province has:

- province population
- district population
- households if available
- year
- source and confidence
- district matching to `district_nodes_<province_slug>.csv`

### POI

Complete when the province has:

- transport anchors
- retail anchors
- health/education/government anchors
- tourism or border anchors where relevant
- coordinates, category, demand role, source, confidence

### Competitors

Complete when the province has:

- DC fast charge competitors
- important AC/location competitors marked separately
- network/operator
- gun count and kW if verified
- live status if available
- source, verification status, confidence

### District Nodes

Complete when:

- major districts have community anchor nodes
- coordinates represent realistic town centers or transport/retail nodes
- DOPA population can be matched or safely defaults to weight 1.0

## Work Log

### 2026-07-08 - Phuket - Codex

- Scope: prepare Phuket CSV layers for Heat Map usage and wire the app to recognize/select Phuket.
- Files changed:
  - `data/aadt_phuket_seed.csv` (22 AADT rows from existing DOH `aadt_2566.csv`)
  - `data/poi_phuket_seed.csv` (20 POI rows)
  - `data/competitors_phuket_seed.csv` (33 competitor rows)
  - `data/hot_zones_phuket.csv` (7 hot-zone rows)
  - `data/business_areas_phuket.csv` (6 business-area rows)
  - `data/district_nodes_phuket.csv` (7 district-node rows)
  - `data/heatmap_exclusions_phuket.csv` (6 open-water exclusion rows)
  - `th_evi/spatial.py` (added Phuket province slug mapping)
  - `th_evi/location.py` (added route-aware AADT lookup/bounding boxes for Phuket)
  - `th_evi/constants.py` (added Phuket fleet/new-car baseline entries)
  - `th_evi/static/index.html` and `th_evi/static/planning.html` (added Phuket to province selectors)
- Sources added: existing project `data/aadt_2566.csv`; existing KMZ-derived public charger extract in `artifacts/dc_ev_kmz_extracted.csv`; public POI/venue coordinate references staged as seed rows.
- Rows added or updated: 101 CSV rows across 7 Phuket files.
- DB tables touched: none.
- Test command run: `pytest tests\test_location.py -q`; custom loader/heatmap smoke checks for Phuket.
- Test result: `tests\test_location.py` 4/4 passed; Phuket loader saw 20 POI, 33 competitors, 7 zones, 6 business areas, 7 district nodes, and 6 exclusions; Phuket urban Heat Map generated 116 points at 2.0 km resolution.
- Evidence level: mixed.
- Official-source cross-check: AADT extracted directly from existing DOH CSV rows; no external operator-app verification performed for competitor technical details.
- Still estimated: POI notes, hot-zone demand pools, business-area demand pools, open-water exclusion circles, and several competitor gun/kW details remain seed-level and should be field/operator-app verified.
- Scoring activation confirmed: yes for CSV loaders via `th_evi/spatial.py`; yes for Phuket route-aware AADT via `th_evi/location.py`.
- Blockers: broader test suite still has pre-existing failures in Phitsanulok and Nakhon Ratchasima minimum competitor-anchor tests, unrelated to Phuket.
- Next action: visually inspect Phuket Heat Map in the app and tune any coastal/offshore or over-broad hot cells.

### 2026-06-03 - Tracker created

- Created shared work order and progress tracker.
- Current matrix was initialized from files visible in `data/`.
- No DB reference schema has been added yet.
- Next engineering task: add reference DB schema or keep province data in CSV until schema is approved.

### 2026-06-03 - Stronger Review Audit

- Scope: tighten rules for lower-cost AI after finding claim-vs-code and claim-vs-source mismatches.
- Findings:
  - DOPA enrichment rows exist, but scoring activation must be proven in code before logs say it is active.
  - Mae Hong Son AADT seed needs official-source cross-check repair before it can be treated as DOH-derived.
  - Passing tests do not prove that source claims are correct.
- Status impact:
  - Province rows were downgraded to `provisional` by default.
  - Mae Hong Son was downgraded to `blocked` pending AADT repair.
- Next action:
  - Add code proof for DOPA weighting or downgrade claims.
  - Repair Mae Hong Son AADT provenance.

### 2026-06-03 - Khon Kaen, Udon Thani, Ubon Ratchathani, Nong Khai - OpenCode

- Scope: Create district_nodes CSV files for 4 provinces that were missing them.
- Files changed:
  - `data/district_nodes_khon_kaen.csv` (26 districts)
  - `data/district_nodes_udon_thani.csv` (20 districts)
  - `data/district_nodes_ubon_ratchathani.csv` (25 districts)
  - `data/district_nodes_nong_khai.csv` (9 districts)
  - `docs/data_injection_progress.md` (updated matrix + work log)
- Sources added: district centroids estimated from known district town locations; population from `tha_pop_adm2_2023.csv`.
- Rows added or updated: 80 district node rows across 4 provinces.
- DB tables touched: none (CSV staging layer only).
- Validation/tests: `test_heatmap.py`, `test_spatial_click_analysis.py`, `test_evhub_data.py` — 21/21 passed. Community mode verified for all 4 provinces: Khon Kaen (99.2 sess/day), Udon Thani (72.0), Ubon Ratchathani (89.4), Nong Khai (89.0).
- Blockers: None — district nodes now enable community heatmap mode for all 4 provinces.
- Next action: Add DOPA district population weighting (`docs/dopa_injection_handoff.md` scope), then fill Lamphun/Nan AADT/POI/competitors/hot zones.

### 2026-06-03 - Lamphun, Nan - OpenCode

- Scope: Create AADT seed, POI, competitors, and hot zones for Lamphun and Nan (both had district_nodes but were missing all other layers).
- Files changed:
  - `data/aadt_lamphun_seed.csv` (25 AADT rows from DOH aadt_2566.csv)
  - `data/poi_lamphun_seed.csv` (16 POI)
  - `data/competitors_lamphun_seed.csv` (4 competitor seeds)
  - `data/hot_zones_lamphun.csv` (5 hot zones)
  - `data/aadt_nan_seed.csv` (28 AADT rows from DOH aadt_2566.csv)
  - `data/poi_nan_seed.csv` (18 POI)
  - `data/competitors_nan_seed.csv` (5 competitor seeds)
  - `data/hot_zones_nan.csv` (5 hot zones)
  - `docs/data_injection_progress.md` (updated matrix + work log)
- Sources added: AADT from DOH aadt_2566.csv; POI from OpenStreetMap + public sources; population from tha_pop_adm2_2023.csv.
- Rows added or updated: 106 rows across 8 CSV files.
- DB tables touched: none (CSV staging layer).
- Validation/tests: `test_heatmap.py`, `test_spatial_click_analysis.py` — 16/16 passed. Verified both provinces:
  - Lamphun: 4 nodes, 16 POI, 4 comps, 5 zones → Urban 60.1, Community 65.2 sess/day
  - Nan: 4 nodes, 18 POI, 5 comps, 5 zones → Urban 75.0, Community 80.0 sess/day
- Blockers: None.
- Next action: Add DOPA district population weighting across all 11 provinces, then Mae Hong Son starting from scratch.

### 2026-06-03 - DOPA population weighting (all 12 provinces) + Mae Hong Son - OpenCode

- Scope: Add DOPA district population weighting to all 11 existing provinces; create all 5 data layers for Mae Hong Son from scratch.
- Files changed:
  - `th_evi/data.py`: added `_load_adm2_district_population()`, `load_district_population_for_province()`
  - `th_evi/spatial.py`: added `POPULATION_WEIGHT_MIN`/`MAX`, `_compute_population_weight()`, `enrich_district_nodes_with_population()`, `load_enriched_district_nodes()`; updated `district_node_field()` to multiply `population_weight`; updated `analyze_click_location()` callsites to use enriched nodes
  - `th_evi/heatmap.py`: updated import/callsite to `load_enriched_district_nodes`
  - `data/district_nodes_mae_hong_son.csv` (7 district nodes)
  - `data/aadt_mae_hong_son_seed.csv` (28 AADT rows)
  - `data/poi_mae_hong_son_seed.csv` (18 POI)
  - `data/competitors_mae_hong_son_seed.csv` (5 competitor seeds)
  - `data/hot_zones_mae_hong_son.csv` (5 hot zones)
  - `docs/data_injection_progress.md` (updated matrix + work log)
- Sources added: DOPA population from `tha_pop_adm2_2023.csv`; Mae Hong Son AADT/POI/competitors from DOH + OSM + public sources.
- DOPA weighting: bounded multiplier [0.75, 1.35] based on district population percentile within each province; weights loaded at runtime, CSVs unchanged.
- Rows added or updated: 7 district nodes + 56 data rows across Mae Hong Son; DOPA enrichment active for all 12 provinces (126 district nodes total).
- DB tables touched: none (CSV staging layer).
- Validation/tests: 48/48 passed. Verified all 12 provinces load correctly with population weights.
- Blockers: None — 12/12 provinces now have complete district_nodes + DOPA weighting + basic POI/competitor/hot zone coverage.
- Next action: Verify data accuracy and validate heat map; real-world POI/competitor verification.

### 2026-06-03 - DB reference schema design and CSV ingestion - OpenCode

- Scope: Design and implement 6 reference DB tables from the work-order proposal; ingest all province CSV data into the database with idempotent upsert.
- Files changed:
  - `th_evi/db.py`: added 6 model classes (`ReferenceSource`, `ProvinceIngestionRun`, `DistrictPopulation`, `AADTSegment`, `POIReference`, `ChargerCompetitor`) with natural-key unique constraints
  - `th_evi/ingest.py`: new script — seeds reference sources, upserts district population from `tha_pop_adm2_2023.csv`, per-province AADT/POI/competitor from `_seed.csv`, and records each ingestion run
  - `docs/data_injection_progress.md` (updated matrix + work log)
- DB tables created: `reference_sources`, `province_ingestion_runs`, `district_population`, `aadt_segments`, `poi_reference`, `charger_competitors`
- Rows ingested: 928 district_population, 163 aadt_segments, 144 poi_reference, 42 charger_competitors, 5 reference_sources, 12 province_ingestion_runs
- DB tables touched: 6 new tables created via `Base.metadata.create_all`
- Ingestion idempotent: verified — re-running produces 0 new rows.
- Validation/tests: 48/48 passed.
- Key design decisions:
  - All models use natural-key unique constraints for idempotent upsert
  - AADT unique constraint includes `km_start` (multiple segments per route)
  - Competitors use `(province, station_id)` as natural key
  - POI uses `(province, poi_id)` as natural key
  - Province-wide `charger_competitors` table kept separate from site-specific `competitors` table
- Blockers/notes:
  - Chiang Mai: no AADT seed file (uses DOH data directly via `load_doh_aadt`)
  - Lampang: POI loaded from `poi_lampang_city_seed.csv` not `poi_lampang_seed.csv` — handled by existing code
  - All competitor rows remain `verification_status=seed_needs_verification`, `confidence=low` — not verified
- Next action: Add API endpoints or DB-backed loaders for reference tables; start operator-app competitor verification.

## Update Template

Copy this template exactly when finishing a province batch. Fill every field. If a field is not applicable, write "not applicable" — do not leave it blank.

```text
### YYYY-MM-DD — <Province> — <Agent/Model>

- Scope: (one province + one layer, or list each layer separately)
- Files changed: (list every file changed with row counts)
- Sources added: (name each source; do not write "official" if not confirmed)
- Rows added or updated: (count per file)
- DB tables touched: (none / list table names)
- Test command run: (exact command, e.g. pytest tests\test_heatmap.py -v)
- Test result: (X/Y passed — do not write totals you did not observe)
- Evidence level: code / csv / source-verified / mixed
- Official-source cross-check: (match rate X/Y, or "not performed")
- Still estimated: (list any fields or rows that were inferred, not source-confirmed)
- Scoring activation confirmed: (yes + file:line, or no)
- Blockers: (none / describe specifically)
- Next action: (specific file names and action, not vague)
```

### 2026-06-03 - Ingest review hardening - Codex

- Scope: review the latest DB ingestion work, fix provenance handling, and add ingestion-specific tests before push.
- Files changed:
  - `th_evi/ingest.py`
  - `tests/test_ingest.py`
- Source-verified:
  - Rerun behavior for reference tables is now tested directly.
  - Competitor and POI source mapping now uses CSV source metadata instead of always falling back to `seed_estimate`.
- Still estimated:
  - Historical province CSV quality is still mixed, especially blocked AADT provenance cases such as Mae Hong Son.
- Test command run:
  - `python -m pytest`
- Test result:
  - `50/50 passed`
- Blockers:
  - Historical log entries above remain provisional and should not be read as fully reconciled truth.
- Next action:
  - Decide whether to expose DB-backed reference data through API loaders or keep CSV as the primary runtime layer for now.

### 2026-11-12 — Lamphun — Codex — AADT

- Scope: Lamphun AADT only; batch began 2026-11-11.
- Files changed: `data/aadt_lamphun_seed.csv` (25 rows); `data/reference_evidence/lamphun_20261111/doh_lamphun_2568_source.csv` (25 source rows), `aadt_verification.json`, original 25-row CSV in `before/`; preparation/audit scripts and `tests/test_lamphun_reference_data.py`.
- Code: `th_evi/data.py::load_doh_aadt` preserves actual source year/file; `th_evi/location.py::LocationDemandModel._load_highway_aadt_for_province` chooses 2568 for Lamphun; `th_evi/api.py::list_highways` accepts province/year and returns survey-source/chainage semantics without manufacturing coordinates.
- Sources added: DOH official CSV 2568, URL and SHA-256 recorded in `aadt_verification.json`.
- Rows added or updated: replaced 25 year-2566 seed records with all 25 official 2568 counters on 17 routes. Original values matched the 2566 source 25/25; several old English segment names were incorrect and replaced with source Thai names.
- DB tables touched: `aadt_segments` in local review SQLite only; production none.
- Test command run: `python -m pytest tests -q --disable-warnings --tb=short` with bundled Python, `PYTHONPATH=tmp/readiness_python_deps`, isolated `TH_EVI_DB_URL=sqlite:///D:/Work/TH-EVI/tmp/lamphun_full_final.sqlite3`.
- Test result: final full suite 450/450 passed, 275 warnings; recorded in `tmp/lamphun_full_final_tests.log`.
- Evidence level: code + CSV + source-verified numeric/linear-location records.
- Official-source cross-check: 25/25 on route + control + km + AADT; bundled 2568 keys also match downloaded source. Tests verify source Thai segment names.
- Still estimated: exact counter lat/lon unavailable; automatic site traffic mapping is not enabled. Existing AADT fallbacks must not be described as surveyed site traffic.
- Blockers: official geolocation/chainage geometry or a defensible reviewed mapping is needed before automated Traffic-by-site.
- Next action: resolve `aadt_location` in `outputs/lamphun_reference_20261112/audit.json`.

### 2026-11-12 — Lamphun — Codex — DLT

- Scope: verify 31 October 2026 registered fleet and connect 2026 passenger fleet anchor.
- Files changed: `th_evi/constants.py`; `data/reference_evidence/lamphun_20261111/dlt_verification.json`; preparation/audit scripts and Lamphun tests. Existing global DLT CSVs unchanged.
- Sources added: DLT `fuel31Oct26_W.xlsx`, Lamphun sheet, official URL/hash retained in verification JSON.
- Rows added or updated: verified two existing fleet-segment rows and one Ror.1–3 summary. Added Thai/English runtime constants for passenger fleet 42,138 and 2026 Ror.1 BEVs 380.
- DB tables touched: none for DLT in this batch; production none.
- Test command run: same final full-suite command/environment as AADT entry above; new tests check Thai/English aliases and 380/42,138 share.
- Test result: 450/450 passed.
- Evidence level: source-verified workbook + CSV + runtime constants; adoption curve unchanged.
- Official-source cross-check: segment totals/BEV/HEV/PHEV checked against workbook cells; BEV Ror.1–3 sum checked. Workbook SHA-256 matches recorded official snapshot.
- Still estimated: after-2026 annual-new-car rate remains the existing generic fallback; this batch does not validate future station demand.
- Blockers: source-verified Lamphun annual-registration flow required before a multi-year forecast.
- Next action: resolve `annual_forecast_input` in the audit; do not substitute monthly registrations or cumulative stock as annual flow.

### 2026-11-12 — Lamphun — Codex — POI

- Scope: replace inferred POI pins with attributable physical anchors, across all eight districts.
- Files changed: `data/poi_lamphun_seed.csv` (44 rows); `data/reference_retirements_lamphun.json` (nine retired POI IDs); evidence `poi_osm_objects.json`, `poi_review.json`, `district_boundaries.json`, and original 18-row CSV in `before/`.
- Code: `th_evi/spatial.py::_filter_retired_reference_rows` prevents retired seeds returning from old-DB fallback; `load_pois_for_province` uses it. Preparation/audit scripts and tests added.
- Sources added: 40 OSM physical-object references; four published locations from HA, Lamphun PAO (market/temple), and CMU contact-page map. URL per row; attribution in evidence README.
- Rows added or updated: 18 original rows become 44 sourced anchors, with category, demand role, province/district, confidence, verification date and point/centroid precision. Corrected Big C, Lamphun Hospital, Jampha/Chatuchak and other seed locations; unsupported generic Lotus Lamphun removed from active references.
- DB tables touched: `poi_reference` in local review SQLite only; production none.
- Test command run: final full suite as above; the focused command `python -m pytest tests/test_lamphun_reference_data.py tests/test_reference_sync.py tests/test_map_layers_api.py tests/test_chargers_api.py -q --disable-warnings --tb=short` also ran.
- Test result: final full suite 450/450; focused integration 21/21.
- Evidence level: published map/official location references, not field surveys.
- Official-source cross-check: four published coordinates; every POI passed exactly-one-district membership against retained OSM administrative boundary geometry. OSM is not claimed to be an official cadastral source.
- Still estimated: venue public charging access, parking entrance, visitor counts and present operating status; polygon centres are not entrance points.
- Blockers: field/venue confirmation for shortlisted investment locations remains necessary.
- Next action: use `docs/lamphun_reference_readiness_20261112.md` and row URLs for venue-level follow-up.

### 2026-11-12 — Lamphun — Codex — Competitors

- Scope: reconcile named DC/mixed and AC-only station inventory; remove four unsupported competitor seeds.
- Files changed: `data/competitors_lamphun_seed.csv` (11 DC/mixed rows); new `data/competitors_lamphun_inventory.csv` (six AC-only rows); station IDs in `data/reference_retirements_lamphun.json`; evidence `operator_station_records.json`, `public_inventory_snapshot.json`, `competitor_review.json`, `competitor_verification_queue.csv` (six mapped AC operator checks), original four-row CSV in `before/`.
- Code: `th_evi/spatial.py::load_competitors_for_province` includes map-only inventory when map/KML context is requested and excludes it from legacy DC scoring calls; retired IDs filtered after merge. `th_evi/api.py::list_chargers` exposes evidence/type/unknown power for Lamphun. `th_evi/reference_sync.py::_source_manifest` hashes inventory/retirements too.
- Sources added: PEA description/connector feeds, EGAT locator feed, MG locator, Evolt operator article, Saifah public province endpoint and station-directory cross-checks.
- Rows added or updated: 11 named DC/mixed + six mapped AC = 17 Lamphun stations; ten existing KML IDs retained to deduplicate. Saifah returned 18 province-labelled rows; one Tesla Central Lampang pin is outside all Lamphun district polygons and was excluded.
- DB tables touched: `charger_competitors` (11 DC/mixed rows) in local review SQLite only; six AC rows remain map-only CSV; production none.
- Test command run: final full suite and focused integration as above; `python scripts/audit_lamphun_reference.py` checks local ingest parity and idempotence.
- Test result: 450/450 full suite; 21/21 focused integration; independent local parity passed and repeat sync added zero rows.
- Evidence level: mixed — four operator-confirmed identity/coordinate/power records, two partial, eleven public listings across DC/mixed/AC inventory. Complete physical inventory is not claimed.
- Official-source cross-check: PEA x3 and EGAT x1 rated connectors checked; MG x1 coordinates/DC-head count confirmed but kW absent; Evolt x1 hardware from operator article and coordinate from directory. Public directory 17/17 in-province records reconciled to inventory after boundary exclusion.
- Still estimated: public access/current operation of directory stations, BYD network discrepancy, MG power and anomalous Saturday schedule, unverified capacity/power sharing. MG kW remains blank in operator-confirmed runtime data.
- Blockers: operator/venue verification remains; timestamps on feeds are not uptime evidence. AC-only stations are not silently converted to DC competitors.
- Next action: close operator checks using row-level URLs and six-row queue; keep phase hold.

### 2026-11-12 — Lamphun — Codex — Supporting context and review delivery

- Scope: eight district service anchors, corrected Mae Tha/east-retail context, common five-province evidence standard and explicit remaining gates.
- Files changed: `data/district_nodes_lamphun.csv` (eight rows), `data/hot_zones_lamphun.csv` (five), `data/business_areas_lamphun.csv` (two); originals retained under evidence `before/`; `context_review.json`, evidence `README.md`; `scripts/prepare_lamphun_reference.py`, `scripts/audit_lamphun_reference.py`, `tests/test_lamphun_reference_data.py` (15 test cases); `docs/northern_core_province_data_standard.md`, `docs/lamphun_reference_readiness_20261112.md`, this tracker.
- Sources added: reviewed POI coordinates already listed above; no new observed demand pools.
- Rows added or updated: district nodes 4 → 8; Mae Tha context moved to hospital/Highway 1033 cluster; Jampha/Chatuchak business-area centre aligned with reviewed pins. All zone/business-area pools explicitly labelled legacy screening assumptions with low confidence.
- DB tables touched: district/hot-zone/business-area reference tables and reference-release metadata in local review SQLite only; production none. Local release verified, not published.
- Test command run: `python scripts/audit_lamphun_reference.py`; final full suite as above. Required work-order suite `python -m pytest tests/test_heatmap.py tests/test_spatial_click_analysis.py tests/test_evhub_data.py tests/test_db_schema.py -q --disable-warnings --tb=short` observed separately.
- Test result: audit parity/idempotence passed; full suite 450/450; work-order suite 105/105. Tests cover Heat Map all three modes, known retail click, source consistency, API/loader semantics, boundaries, retirement and map-only AC separation. They do not prove forecast accuracy or live operation.
- Evidence level: code + CSV + explicit model context; no demand-model formula redesign.
- Official-source cross-check: not applicable to radius/demand pools; service-node coordinates sourced from the POI layer. Existing DOPA/ADM2 population values not reverified here.
- Scoring activation confirmed: `th_evi/spatial.py::district_node_field` still multiplies `population_weight`; all eight district nodes match existing population loader with weight in [0.75,1.35]. Population source for Lamphun remains older ADM2 fallback.
- Still estimated: node radii/multipliers and zone/business-area demand pools, legacy AADT fallback at unmapped sites, after-2026 generic registration flow, district population scope.
- Blockers: see audit `remaining_checks`; `advance_to_next_phase=false` until relevant gates are closed. No production deployment/database change performed.
- Next action: review concrete package at `outputs/lamphun_reference_20261112/audit.json`; do not mark Lamphun fully verified or proceed to investment forecasting from pass counts alone. No other province data changed in this batch.
