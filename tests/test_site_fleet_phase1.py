import unittest
from types import SimpleNamespace
from unittest.mock import patch

from th_evi.site_fleet import registry, site_fleet
from th_evi.tourism import apply_mix
from th_evi.visitor_travel import travel

OPTIONS = dict(start_soc=.9, kwh_per_km=.18, battery_kwh=60, charge_probability=.2,
               origin_weights={}, access_mode="auto", detour_scale_km=3, area_share=None,
               car_share=.7, occupancy=2.5, festival_dates=["01-01"], holiday_weight=1.5,
               festival_weight=3, overlap=1.)


class SiteFleetTests(unittest.TestCase):
    def test_registry(self):
        stocks, aliases = registry()
        self.assertEqual(len(stocks), 77)
        self.assertEqual(tuple(map(sum, zip(*stocks.values()))), (12893267, 451875))
        for en, name in aliases.items():
            for year in (2025, 2026, 2030, 2050):
                share, source = site_fleet(year, name)
                self.assertEqual(site_fleet(year, en), (share, source))
                self.assertTrue(0 <= share <= 1)
            cars, bev = stocks[name]
            if name not in {"เชียงใหม่", "พิษณุโลก", "พะเยา"}:
                self.assertEqual(site_fleet(2026, name)[0], bev / cars)

    def test_phayao(self):
        self.assertEqual(site_fleet(2026, "Phayao")[0], 610 / 51745)
        self.assertGreater(site_fleet(2030, "พะเยา")[0], 610 / 51745)
        self.assertEqual(site_fleet(2026, "เชียงใหม่")[0], 18190 / 462249)

    def test_origin_year(self):
        for year in (2026, 2030):
            mix = travel("Phayao", 19.17, 99.9, OPTIONS, year)
            self.assertEqual(len(mix["origins"]), 76)
            self.assertAlmostEqual(sum(x["weight"] for x in mix["origins"]), 1)
            for x in mix["origins"]:
                self.assertNotEqual(x["province"], "พะเยา")
                self.assertEqual(x["bev_share"], site_fleet(year, x["province"])[0])

    def test_overlap_and_capacity(self):
        site = dict(name="Kwan", tier="landmark", lat=19.17, lon=99.9, radius_km=1.6)
        station = SimpleNamespace(connector_capacity=lambda k: .5*k, availability=1,
                                  demand_in_open_hours_share=1)
        values = dict(province="พะเยา", lat=19.17, lon=99.9, year=2026, station=station,
                      scenarios=[dict(market_multiplier=1)])
        for overlap in (0, .25, 1):
            a = dict(flow=100, direction=.5, fleet_share=.02, probability=.1,
                     pool=.1, average_session_kwh=30)
            row = dict(estimated_charging_visits_per_day=.1, choice_share=1)
            result = dict(method="traffic_scenario", assumptions=a, scenarios=[row])
            with patch("th_evi.tourism.catchments", return_value=[site]):
                apply_mix(result, values, dict(OPTIONS, overlap=overlap))
            m = a["tourism"]
            removed = min(100, overlap * m["visitor_cars_daily"])
            self.assertAlmostEqual(m["remaining_road_cars"], 100-removed)
            self.assertAlmostEqual(a["pool"], (100-removed)*.001 + m["visitor_pool"])
            self.assertAlmostEqual(row["site_served_connector_kwh_per_day"], 15)
            self.assertAlmostEqual(row["estimated_charging_visits_per_day"] +
                                   row["unserved_charging_visits_per_day"], a["pool"])
