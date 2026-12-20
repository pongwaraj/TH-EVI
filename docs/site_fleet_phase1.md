# Site scenario baseline against fac51a9

Scope covers traffic_preview and tourism on site previews. Legacy point estimates,
heat scores, observed station energy anchors and Executive are unchanged.

The October 2026 passenger registry in data/visitor_origins_256910.csv has
77 distinct provinces, 12,893,267 cars and 451,875 BEVs. Totals agree with
docs/tourism_model.md. November matched pairs in constants take precedence
for Chiang Mai and Phitsanulok. Origin gravity weights retain October car counts.
2025 uses the legacy model. From 2027 apply the existing sales curve and
14-year retirement rule to a fixed fleet. Where annual registrations are missing,
scale the default 6,200 per 350,000 cars to provincial size. This scenario
assumption and the visitor overlap fraction require calibration.

Phayao road share moves from 750/65000 to 571/51599 for 2026 and from
2.3354% to 2.5950% in 2030. The following uses the seed lakefront alone,
30% allocation, default access and travel settings, 1,143,551 annual visitors.
Values are tourist charging opportunities/day before station capture.

| Latitude, longitude | Previous 2026 and 2030 | New 2026 | New 2030 |
|---|---:|---:|---:|
| 19.170000, 99.900000 | 1.0614 | 1.0775 | 1.9885 |
| 19.166897, 99.910588 | 0.9189 | 0.9332 | 1.7058 |

Subtract overlapping vehicle counts once, capped at traffic flow, before
applying direction, BEV share and charging probability. Add visitor opportunities
before station capture. Served sessions times connector kWh/session gives daily
connector energy. These are scenarios, not unique cars or observed transactions.

Run python -m unittest discover -s tests -p test_site_fleet_phase1.py
