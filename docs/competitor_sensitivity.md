# Site-level DC competition sensitivity

In Planning or Analysis, open a traffic-based station estimate, then expand
"จำลองการแข่งขัน". For each contributing DC station set its relative pressure
to 100%, 50% or 0%. Every new pin or change of station assumptions starts at
100%. The comparison is local to this output. Nothing changes in the base
estimate, saved inventory, heat map or exported forecasts.

The site-preview endpoint accepts competitor_weights keyed by contributing
station IDs. Values are in [0,1]. Missing keys retain 100%. Unknown IDs and
weights for observed sales transfer scenarios are rejected. A counterfactual
is a separate request so that choice share, calendar allocation, capacity
limits and energy all follow the original calculation.

For each rival, multiply its original DC pressure by its trial weight.
The new station's share equals its appeal divided by the sum of its appeal,
the outside option and all adjusted rival pressures. Distance remains radial.
A 50% setting halves a rival's modeled pressure. It does not represent verified
opening hours, accessibility, utilization or market share.

## Phayao example

Use the 2026 settings in visitor_scenarios.md. Adjust only BYD Hornbill Motor
Phayao and MG Lanna Phayao together. Both carry unknown hours and pending
operator verification in the bundled inventory. Their actual access requires
confirmation. No change to eligibility was made.

| Pin | Both 100% | Both 50% | Both 0% |
|---|---:|---:|---:|
| Lakefront 19.170000, 99.900000 | 1.26 | 1.44 | 1.67 |
| Cooperative 19.166897, 99.910588 | 1.41 | 1.64 | 1.95 |

Values are served sessions/day, not counts of distinct cars. The lakefront
uses the road type default of 20,000 vehicles/day. The cooperative uses the
15,385 passenger vehicle proxy for highway section 1301. Neither is a count
of EVs entering the site. Do not infer measured demand from these tests.

## Directional road pilot

In the competition panel choose straight line (default), outbound from the
pin, inbound from the rival, or balanced. The main estimate is unchanged.
The optional comparison uses the OSRM driving table stored in
data/phayao_dc_driving.json. That file includes the source query, retrieval
date, coordinates, road snap offsets, distances and durations. Routing by
[OSRM](https://project-osrm.org/), map data
[© OpenStreetMap contributors](https://www.openstreetmap.org/copyright).
Times are routing estimates without live traffic.

For this pilot, the pin must be within 50 m of either reference point and
a rival must match by ID and be within 25 m of its routing coordinate. These
tolerances are scenario assumptions. A moved rival or missing route retains
its straight-line contribution. Without any matches, the selector is hidden
and API requests for a driving mode fail explicitly. The existing radial
candidate filter still applies. The bundled 3 km kernel includes 9 rivals
at the lake and 10 at the cooperative, all matched.

For each direction replace the direct distance d with max(d, routed km) in
the existing Gaussian pressure kernel. The floor prevents snapping to a
nearby road from inflating pressure. Balanced averages the two pressures
with equal weights before applying manual weights and calculating share.
It is a sensitivity analysis. The routes represent travel between two pins,
not a driver's actual diversion from an origin. Direction mix, U-turns,
driveway permissions and pricing need independent validation. Travel times
are displayed only. No changes to AADT, vehicle mix or heat scores.

| Pin | 2026 settings | Direct | Outbound | Inbound | Balanced |
|---|---|---:|---:|---:|---:|
| Lakefront | Phase 2 example | 1.26 | 1.86 | 1.73 | 1.79 |
| Cooperative | Phase 2 example | 1.41 | 2.05 | 2.10 | 2.07 |
| Lakefront | Default | 1.15 | — | — | 1.63 |
| Cooperative | Default | 1.35 | — | — | 1.98 |

All rows show modeled served sessions per day with 100% rival weights.
