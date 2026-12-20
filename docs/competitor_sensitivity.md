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
