import pytest
from test_competitor_sensitivity import split_request,payload

@pytest.mark.parametrize("lat,lon",[(19.17,99.9),(19.166897,99.910588)])
def test_paired(lat,lon,monkeypatch):
    monkeypatch.setenv("TH_EVI_CM_120KW_BENCHMARK", "10")
    monkeypatch.setenv("TH_EVI_PAIR_MEAN", "2")
    profiles=[dict(weight=w,battery_kwh=b,start_soc=s,stop_soc=t,kwh_per_km=e)
              for w,b,s,t,e in [(25,40,.75,.75,.16),(50,60,.9,.8,.18),(25,80,.95,.85,.20)]]
    r=split_request(lat=lat,lon=lon,rival_distance="balanced",tourism=dict(
        area_mode=True,model_return=True,trip_profiles=profiles)).json()
    ref=r["evidence"]["paired_reference"]
    target = 10 * (610/51745) / (18190/462249) * r["scenarios"][0]["estimated_charging_visits_per_day"] / 2
    assert ref["sessions"]==pytest.approx(target,abs=.00001)
    assert not ref["verified"] and not r["forecast_available"]
    assert r["scenarios"][0]["estimated_charging_visits_per_day"]<2

@pytest.mark.parametrize("opt",[dict(lat=19.20),dict(station=dict(payload["station"],guns=3)),
    dict(direct_visits=dict(attempts_per_day=1,already_in_road_or_tourism=0)),
    dict(pin_traffic=dict(full_days=2,total=22000,accessible=11000))])
def test_out_of_scope(opt,monkeypatch):
    monkeypatch.setenv("TH_EVI_CM_120KW_BENCHMARK", "10")
    monkeypatch.setenv("TH_EVI_PAIR_MEAN", "2")
    r=split_request(**opt)
    assert r.status_code==200
    assert "paired_reference" not in r.json()["evidence"]

@pytest.mark.parametrize("value",[None,"nan","inf","bad","0","-1"])
def test_missing_or_invalid_anchor(monkeypatch,value):
    monkeypatch.setenv("TH_EVI_PAIR_MEAN", "2")
    key = "TH_EVI_CM_120KW_BENCHMARK"
    if value is None:
        monkeypatch.delenv(key,raising=False)
    else:
        monkeypatch.setenv(key,value)
    assert "paired_reference" not in split_request().json()["evidence"]
