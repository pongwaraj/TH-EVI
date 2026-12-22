import numpy as np
import pytest
from th_evi.market import activity_weights, activity_grid, read, grid, PILOT_AREAS, calibration
from test_market import estimate


def test_overlap_and_boundary():
    area=dict(area_type="urban_fringe",center_lat=19,center_lon=100,radius_km=2)
    w=activity_weights(np.array([100,101]),np.array([19,19]),[area,area])
    assert w.tolist()==[1.5,1.]


@pytest.mark.parametrize("name", PILOT_AREAS)
def test_conservation(name):
    x,y,z,raw,f,_=grid()
    code,norm=activity_grid(name)
    iy,ix=np.nonzero((z==code)&(raw>0))
    base=raw[iy,ix].astype(float)*f[code,2]
    adj=base*activity_weights(x[ix],y[iy],read(f"business_areas_{PILOT_AREAS[name]}.csv"))/norm
    assert np.all(adj>=0) and np.any(adj>base) and np.any(adj<base)
    assert adj.sum()==pytest.approx(base.sum(),abs=1e-7)


def test_trial_keeps_nonresident_streams():
    m=estimate(public_dc_share=0)
    alt=m["activity_comparison"]
    assert not alt["validated"]
    assert alt["market_visits"]==pytest.approx(m["through_visits"]+m["visitor_visits"])
    assert alt["station_visits"]==pytest.approx(m["station_visits"])
    assert calibration(True)["multiplier"]!=calibration()["multiplier"]
