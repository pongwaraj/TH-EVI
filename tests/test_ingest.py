"""Tests for reference-data ingestion behavior."""

from __future__ import annotations

import csv

from th_evi import ingest
from th_evi.db import (
    AADTSegment,
    BusinessAreaReference,
    ChargerCompetitor,
    DistrictNodeReference,
    DLTProvinceFleetSnapshot,
    HeatmapExclusionReference,
    HotZoneReference,
    POIReference,
    ProvinceIngestionRun,
    ReferenceSource,
    create_session_factory,
)


def _write_csv(path, fieldnames, rows):
    with path.open("w", encoding="utf-8", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows(rows)


def test_ingest_preserves_sources_and_rerun_status(monkeypatch, tmp_path):
    monkeypatch.setattr(ingest, "DATA_DIR", tmp_path)
    monkeypatch.setattr(ingest, "PROVINCE_SLUGS", ["test_province"])
    monkeypatch.setattr(ingest, "SLUG_TO_NAME", {"test_province": "Test Province"})
    ingest._official_aadt_keys.cache_clear()

    _write_csv(
        tmp_path / "tha_pop_adm2_2023.csv",
        ["ADM1_EN", "ADM2_EN", "T_TL", "M_TL", "F_TL", "year"],
        [{"ADM1_EN": "Test Province", "ADM2_EN": "Test District", "T_TL": "12345", "M_TL": "6000", "F_TL": "6345", "year": "2566"}],
    )
    _write_csv(
        tmp_path / "aadt_2566.csv",
        ["route", "control", "name", "km", "c1", "c2", "c3", "c4", "c5", "c6", "c7", "c8", "c9", "c10", "total", "heavy_pct", "moto", "bike", "office", "province"],
        [{"route": "1", "control": "100", "name": "Official Segment", "km": "10+000", "c1": 0, "c2": 0, "c3": 0, "c4": 0, "c5": 0, "c6": 0, "c7": 0, "c8": 0, "c9": 0, "c10": 0, "total": 12345, "heavy_pct": 12.5, "moto": 0, "bike": 0, "office": "Test", "province": "Test Province"}],
    )
    _write_csv(
        tmp_path / "aadt_test_province_seed.csv",
        ["year_be", "route", "name", "km", "aadt", "heavy_vehicle_pct", "province", "source", "notes"],
        [{"year_be": "2566", "route": "1", "name": "Official Segment", "km": "10+000", "aadt": "12345", "heavy_vehicle_pct": "12.5", "province": "Test Province", "source": "DOH aadt_2566.csv", "notes": "matched official"}],
    )
    _write_csv(
        tmp_path / "poi_test_province_seed.csv",
        ["poi_id", "name", "category", "lat", "lon", "source", "confidence", "notes"],
        [{"poi_id": "poi_1", "name": "Test Mall", "category": "shopping_mall", "lat": "18.1", "lon": "99.1", "source": "OpenStreetMap + public listing", "confidence": "high", "notes": "test"}],
    )
    _write_csv(
        tmp_path / "competitors_test_province_seed.csv",
        ["station_id", "name", "operator", "network", "lat", "lon", "source_type", "verification_status", "confidence", "notes"],
        [{"station_id": "comp_1", "name": "Test Charger", "operator": "PEA", "network": "PEA VOLTA", "lat": "18.2", "lon": "99.2", "source_type": "osm", "verification_status": "seed_needs_verification", "confidence": "low", "notes": "test"}],
    )
    _write_csv(
        tmp_path / "business_areas_test_province.csv",
        [
            "business_area_id",
            "name",
            "area_type",
            "center_lat",
            "center_lon",
            "radius_km",
            "demand_pool_conservative",
            "demand_pool_base",
            "demand_pool_upside",
            "location_type",
            "confidence",
            "notes",
            "last_verified_date",
        ],
        [
            {
                "business_area_id": "biz_1",
                "name": "Test growth area",
                "area_type": "urban_fringe",
                "center_lat": "18.3",
                "center_lon": "99.3",
                "radius_km": "3.5",
                "demand_pool_conservative": "80",
                "demand_pool_base": "110",
                "demand_pool_upside": "145",
                "location_type": "destination",
                "confidence": "medium_high",
                "notes": "test",
                "last_verified_date": "2026-06-06",
            }
        ],
    )
    _write_csv(
        tmp_path / "heatmap_exclusions_test_province.csv",
        [
            "exclusion_id",
            "name",
            "center_lat",
            "center_lon",
            "radius_km",
            "exclusion_type",
            "confidence",
            "reason",
            "last_verified_date",
        ],
        [
            {
                "exclusion_id": "exc_1",
                "name": "Test lake",
                "center_lat": "18.4",
                "center_lon": "99.4",
                "radius_km": "2.0",
                "exclusion_type": "water",
                "confidence": "high",
                "reason": "test",
                "last_verified_date": "2026-06-06",
            }
        ],
    )
    _write_csv(
        tmp_path / "hot_zones_test_province.csv",
        [
            "zone_id",
            "name",
            "center_lat",
            "center_lon",
            "radius_km",
            "heat_rank",
            "demand_pool_conservative",
            "demand_pool_base",
            "demand_pool_upside",
            "competition_pressure",
            "capture_notes",
            "confidence",
            "last_verified_date",
        ],
        [
            {
                "zone_id": "zone_1",
                "name": "Test core",
                "center_lat": "18.5",
                "center_lon": "99.5",
                "radius_km": "3.2",
                "heat_rank": "1",
                "demand_pool_conservative": "120",
                "demand_pool_base": "180",
                "demand_pool_upside": "240",
                "competition_pressure": "medium",
                "capture_notes": "test",
                "confidence": "high",
                "last_verified_date": "2026-06-06",
            }
        ],
    )
    _write_csv(
        tmp_path / "district_nodes_test_province.csv",
        [
            "node_id",
            "district_name",
            "name",
            "node_type",
            "lat",
            "lon",
            "radius_km",
            "confidence_multiplier",
            "notes",
        ],
        [
            {
                "node_id": "node_1",
                "district_name": "Test District",
                "name": "Test district center",
                "node_type": "district_center",
                "lat": "18.6",
                "lon": "99.6",
                "radius_km": "3.8",
                "confidence_multiplier": "0.95",
                "notes": "test",
            }
        ],
    )

    Session = create_session_factory(f"sqlite:///{(tmp_path / 'test.sqlite3').as_posix()}")
    with Session() as session:
        source_map = ingest.seed_reference_sources(session)
        ingest.ingest_district_population(session, source_map)
        ingest.ingest_province(session, source_map, "test_province")
        session.commit()

    with Session() as session:
        source_by_id = {row.id: row.source_name for row in session.query(ReferenceSource).all()}
        poi = session.query(POIReference).one()
        competitor = session.query(ChargerCompetitor).one()
        business_area = session.query(BusinessAreaReference).one()
        exclusion = session.query(HeatmapExclusionReference).one()
        zone = session.query(HotZoneReference).one()
        node = session.query(DistrictNodeReference).one()
        run = session.query(ProvinceIngestionRun).one()
        assert source_by_id[poi.source_id] == "OpenStreetMap"
        assert source_by_id[competitor.source_id] == "OpenStreetMap"
        assert business_area.name == "Test growth area"
        assert exclusion.exclusion_type == "water"
        assert zone.name == "Test core"
        assert node.district_name == "Test District"
        assert run.status == "imported_db"
        assert "No seed files found" not in (run.notes or "")
        assert "BusinessAreas:new=1/processed=1" in (run.notes or "")
        assert "Exclusions:new=1/processed=1" in (run.notes or "")
        assert "HotZones:new=1/processed=1" in (run.notes or "")
        assert "DistrictNodes:new=1/processed=1" in (run.notes or "")

    with Session() as session:
        source_map = ingest.seed_reference_sources(session)
        ingest.ingest_district_population(session, source_map)
        ingest.ingest_province(session, source_map, "test_province")
        session.commit()

    with Session() as session:
        runs = session.query(ProvinceIngestionRun).order_by(ProvinceIngestionRun.id).all()
        assert len(runs) == 2
        assert runs[-1].status == "imported_db"
        assert "No seed files found" not in (runs[-1].notes or "")
        assert session.query(POIReference).count() == 1
        assert session.query(ChargerCompetitor).count() == 1
        assert session.query(BusinessAreaReference).count() == 1
        assert session.query(HeatmapExclusionReference).count() == 1
        assert session.query(HotZoneReference).count() == 1
        assert session.query(DistrictNodeReference).count() == 1
        assert session.query(AADTSegment).count() == 1


def test_dlt_fleet_snapshot_import_is_upsertable(monkeypatch, tmp_path):
    monkeypatch.setattr(ingest, "DATA_DIR", tmp_path)
    _write_csv(
        tmp_path / "evhub_dlt_fleet_2569_09.csv",
        [
            "source_project", "source_file", "source_month", "source_year_be", "province",
            "vehicle_segment", "total_vehicles", "gasoline", "diesel", "bev",
            "hev_gasoline", "hev_diesel", "phev_gasoline", "phev_diesel", "bev_share",
        ],
        [{
            "source_project": "TH-EVI", "source_file": "fuel30Sep26_W.xlsx", "source_month": "2569-09",
            "source_year_be": 2569, "province": "เชียงใหม่", "vehicle_segment": "ror1_passenger_car",
            "total_vehicles": 200000, "gasoline": 100000, "diesel": 50000, "bev": 5000,
            "hev_gasoline": 2000, "hev_diesel": 10, "phev_gasoline": 800, "phev_diesel": 5,
            "bev_share": 0.025,
        }],
    )
    Session = create_session_factory(f"sqlite:///{(tmp_path / 'dlt.sqlite3').as_posix()}")
    with Session() as session:
        source_map = ingest.seed_reference_sources(session)
        stats = ingest.ingest_dlt_province_fleet(session, source_map)
        session.commit()
        assert stats == {"source_month": "2569-09", "processed_rows": 1, "new_rows": 1}

    with Session() as session:
        saved = session.query(DLTProvinceFleetSnapshot).one()
        assert saved.province == "เชียงใหม่"
        assert saved.bev == 5000
        assert saved.phev_gasoline == 800
        assert saved.source_year_be == 2569
        assert saved.source_url.startswith("https://web.dlt.go.th/")

        stats = ingest.ingest_dlt_province_fleet(session, ingest.seed_reference_sources(session))
        session.commit()
        assert stats["processed_rows"] == 1
        assert stats["new_rows"] == 0
        assert session.query(DLTProvinceFleetSnapshot).count() == 1


def test_dlt_ingest_prefers_latest_snapshot_without_touching_prior_month(monkeypatch, tmp_path):
    monkeypatch.setattr(ingest, 'DATA_DIR', tmp_path)
    columns = [
        'source_project', 'source_file', 'source_month', 'source_year_be', 'province',
        'vehicle_segment', 'total_vehicles', 'gasoline', 'diesel', 'bev',
        'hev_gasoline', 'hev_diesel', 'phev_gasoline', 'phev_diesel', 'bev_share',
    ]
    base = dict(source_project='TH-EVI', source_year_be=2569, province='เชียงใหม่',
                vehicle_segment='ror1_passenger_car', total_vehicles=20000, gasoline=10000,
                diesel=5000, bev=500, hev_gasoline=200, hev_diesel=0,
                phev_gasoline=80, phev_diesel=0, bev_share=.025)
    _write_csv(tmp_path / 'evhub_dlt_fleet_2569_09.csv', columns,
               [{**base, 'source_file': 'fuel30Sep26_W.xlsx', 'source_month': '2569-09'}])
    Session = create_session_factory(f"sqlite:///{(tmp_path / 'dlt_latest.sqlite3').as_posix()}")
    with Session() as session:
        sources = ingest.seed_reference_sources(session)
        assert ingest.ingest_dlt_province_fleet(session, sources)['source_month'] == '2569-09'
        session.commit()
    _write_csv(tmp_path / 'evhub_dlt_fleet_2569_10.csv', columns,
               [{**base, 'source_file': 'fuel31Oct26_W.xlsx', 'source_month': '2569-10', 'bev': 600}])
    with Session() as session:
        stats = ingest.ingest_dlt_province_fleet(session, ingest.seed_reference_sources(session))
        session.commit()
        assert stats == {'source_month': '2569-10', 'processed_rows': 1, 'new_rows': 1}
        rows = {row.source_month: row for row in session.query(DLTProvinceFleetSnapshot).all()}
        assert rows['2569-09'].bev == 500
        assert rows['2569-10'].bev == 600
        assert rows['2569-10'].source_url.endswith('data_file=1340')
    _write_csv(tmp_path / 'evhub_dlt_fleet_2569_11.csv', columns, [
        {**base, 'source_file': 'fuel30Nov26_W.xlsx', 'source_month': '2569-11',
         'province': 'พิษณุโลก', 'bev': 750}])
    with Session() as session:
        stats = ingest.ingest_dlt_province_fleet(session, ingest.seed_reference_sources(session))
        assert stats == {'source_month': '2569-11', 'processed_rows': 2, 'new_rows': 1}
        session.flush()
        nov = session.query(DLTProvinceFleetSnapshot).filter_by(source_month='2569-11').one()
        assert nov.bev == 750 and nov.source_url.endswith('data_file=1350')


def test_aadt_official_crosscheck_downgrades_mismatch(monkeypatch, tmp_path):
    monkeypatch.setattr(ingest, "DATA_DIR", tmp_path)
    monkeypatch.setattr(ingest, "SLUG_TO_NAME", {"test_province": "Test Province"})
    ingest._official_aadt_keys.cache_clear()

    _write_csv(
        tmp_path / "aadt_2566.csv",
        ["route", "control", "name", "km", "c1", "c2", "c3", "c4", "c5", "c6", "c7", "c8", "c9", "c10", "total", "heavy_pct", "moto", "bike", "office", "province"],
        [{"route": "1", "control": "100", "name": "Official Segment", "km": "10+000", "c1": 0, "c2": 0, "c3": 0, "c4": 0, "c5": 0, "c6": 0, "c7": 0, "c8": 0, "c9": 0, "c10": 0, "total": 12345, "heavy_pct": 12.5, "moto": 0, "bike": 0, "office": "Test", "province": "Test Province"}],
    )
    _write_csv(
        tmp_path / "aadt_test_province_seed.csv",
        ["year_be", "route", "name", "km", "aadt", "heavy_vehicle_pct", "province", "source", "notes", "confidence"],
        [{"year_be": "2566", "route": "1", "name": "Mismatch Segment", "km": "99+999", "aadt": "54321", "heavy_vehicle_pct": "8.0", "province": "Test Province", "source": "DOH aadt_2566.csv", "notes": "bad claim", "confidence": "high"}],
    )

    Session = create_session_factory(f"sqlite:///{(tmp_path / 'mismatch.sqlite3').as_posix()}")
    with Session() as session:
        source_map = ingest.seed_reference_sources(session)
        stats = ingest.ingest_aadt_segments(session, source_map, "test_province")
        session.commit()
        row = session.query(AADTSegment).one()
        source_by_id = {ref.id: ref.source_name for ref in session.query(ReferenceSource).all()}
        assert stats["crosscheck_failures"] == 1
        assert row.confidence == "low"
        assert source_by_id[row.source_id] == "seed_estimate"
        assert "cross-check failed" in (row.notes or "").lower()


def test_aadt_2568_official_source_is_crosschecked(monkeypatch, tmp_path):
    monkeypatch.setattr(ingest, "DATA_DIR", tmp_path)
    monkeypatch.setattr(ingest, "SLUG_TO_NAME", {"test_province": "Test Province"})
    ingest._official_aadt_keys.cache_clear()

    _write_csv(
        tmp_path / "aadt_2568.csv",
        ["route", "control", "name", "km", "c1", "c2", "c3", "c4", "c5", "c6", "c7", "c8", "c9", "c10", "total", "heavy_pct", "moto", "bike", "office", "province"],
        [{"route": "121", "control": "101", "name": "Official Segment", "km": "1+000", "total": 43358, "heavy_pct": 7.32, "office": "Test", "province": "Test Province"}],
    )
    _write_csv(
        tmp_path / "aadt_test_province_seed.csv",
        ["year_be", "route", "name", "km", "aadt", "heavy_vehicle_pct", "province", "source", "notes", "confidence"],
        [{"year_be": "2568", "route": "121", "name": "Official Segment", "km": "1+000", "aadt": "43358", "heavy_vehicle_pct": "7.32", "province": "Test Province", "source": "DOH aadt_2568.csv", "notes": "official 2025 data", "confidence": "high"}],
    )

    Session = create_session_factory(f"sqlite:///{(tmp_path / 'aadt-2568.sqlite3').as_posix()}")
    with Session() as session:
        source_map = ingest.seed_reference_sources(session)
        stats = ingest.ingest_aadt_segments(session, source_map, "test_province")
        session.commit()
        row = session.query(AADTSegment).one()
        source_by_id = {ref.id: ref.source_name for ref in session.query(ReferenceSource).all()}
        assert stats["processed_rows"] == 1
        assert stats["crosscheck_failures"] == 0
        assert row.year_be == 2568
        assert row.aadt == 43358
        assert row.confidence == "high"
        assert source_by_id[row.source_id] == "DOH aadt_2568"
