from concurrent.futures import ThreadPoolExecutor

import pytest
from fastapi import HTTPException

from th_evi import api, db


@pytest.fixture
def team_db(tmp_path, monkeypatch):
    url = "sqlite:///" + (tmp_path / "team.db").as_posix()
    factory = db.create_session_factory(url)
    monkeypatch.setattr(db, "SessionLocal", factory)
    yield factory
    factory.kw["bind"].dispose()


def point(province="เชียงใหม่"):
    return api.PlanningShortlistRequest(
        province=province, lat=18.8, lon=99.0, recorded_by="Ning"
    )


def test_concurrent_sharing_and_survey(team_db):
    with ThreadPoolExecutor(max_workers=2) as pool:
        results = list(pool.map(api.create_planning_shortlist_entry, [point(), point()]))
    assert sum(row["saved"] for row in results) == 1
    site = results[0]["site"]
    api.update_team_survey(site["id"], api.SurveyUpdate(assigned_to="Aom", status="surveying"))
    batch = api.save_planning_batch([point(), point("ลำปาง")])["results"]
    assert [row["duplicate"] for row in batch] == [True, False]
    assert len(api.list_planning_shortlist()["sites"]) == 2
    shared, = api.list_planning_shortlist("เชียงใหม่")["sites"]
    assert (shared["created_by"], shared["assigned_to"], shared["status"]) == (
        "Ning", "Aom", "surveying"
    )


def test_old_database_keeps_sites_and_protects_analysis(team_db):
    engine = team_db.kw["bind"]
    with db.session_scope() as session:
        session.add(db.CandidateSite(name="Original", lat=18, lon=99))
    with engine.begin() as connection:
        connection.exec_driver_sql("ALTER TABLE candidate_sites DROP COLUMN assigned_to")
    db._apply_sqlite_reference_column_patches(engine)
    with pytest.raises(HTTPException) as failure:
        api.update_team_survey(1, api.SurveyUpdate(assigned_to="Aom", status="surveyed"))
    assert failure.value.status_code == 404
    assert api.list_candidate_sites()["sites"][0]["name"] == "Original"
