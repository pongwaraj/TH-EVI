# Visitor vehicles and calendar scenarios

Planning and Analysis expose two independent opt-in controls. They use the
existing tourism catchments. The existing single vehicle and annual calendar
remain active until a control is enabled. Browser settings persist across pins.

Each trip profile combines battery capacity, initial SOC, charging target at an
intermediate stop, and driving consumption. All origins use the same profile
mix. Relative weights are normalized once. Each profile is evaluated separately
per origin, including any return-leg threshold, before weighting probabilities.
Intermediate stops restore the specified SOC at 15% reserve and assume a
charger is available there. The stops are never counted as destination visits.
Zero-weight profiles are omitted by the UI.

Monthly weights multiply relative daily visitor intensity, including the
existing day type factor. Normalize by the actual days in each month and day
type, including leap days. Clip demand to station capacity for each calendar
cell before reporting month and day type averages. Monthly values are daily
rates. Weight them by calendar days to recover the annual mean. Neither the
road component nor annual visitor counts increase when a peak is specified.

## Reproduction with bundled data

Enable the return scenario with its example settings and the three illustrative
profiles below. Set December to 2 and all other months to 1. Use a 120 kW
cabinet, two bays, 24 hours, 97% availability and 30 kWh per session.

| Weight | kWh | Departure SOC | Intermediate target | kWh/100 km |
|---|---:|---:|---:|---:|
| 25 | 40 | 75% | 75% | 16 |
| 50 | 60 | 90% | 80% | 18 |
| 25 | 80 | 95% | 85% | 20 |

| Pin | Year | Annual sessions/day | December sessions/day |
|---|---:|---:|---:|
| 19.170000, 99.900000 | 2026 | 1.263 | 1.506 |
| 19.166897, 99.910588 | 2026 | 1.411 | 1.610 |
| 19.170000, 99.900000 | 2030 | 2.726 | 3.163 |
| 19.166897, 99.910588 | 2030 | 3.091 | 3.455 |

These inputs are sensitivity examples. The hotel inventory contains property
information, not verified monthly occupancy or EV driver profiles.
