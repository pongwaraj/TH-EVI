# Kwan Phayao shoreline and overlapping destinations

Open the station settings in Planning or Analysis. Under the annual visitor
section enable ทดลองแนวฝั่งและหลายจุด. Off retains the legacy single nearest
destination. The option persists locally. This modifies the visitor component
of a site preview. It does not change road counts or recolor the heat score.

## Geographic assumptions

Use the existing Kwan Phayao water polygon (© OpenStreetMap contributors
via OpenFreeMap, [ODbL](https://www.openstreetmap.org/copyright), source in
th_evi/kwan_phayao.geojson). Use the local scale from phayao_destination.
Intersect the outer shore with the original 1.6 km lakefront circle and take
the connected segment nearest the reference point. The result is about 4.26 km.
The dark green line is the selected segment. The dashed polygon is its 1.6 km
buffer minus the lake including islands. Drawing is simplified to 3 m.
This is a scenario boundary, not a surveyed promenade or parking inventory.

Split the segment into equal lengths of at most 50 m. Average the original
quadratic distance factor at their midpoints, using zero outside 1.6 km.
Allocate the landmark visitor share once. This assumes uniform visitor density
by shoreline length. Other attractions retain their radial distance factors.
Distance to the shore does not establish road or pedestrian access.

## Visitor accounting

Compute each candidate's provincial allocation times its distance factor.
With 100% overlap use the largest contribution. With 0% use the sum.
Intermediate settings add the non-overlapping fraction of the other contributions.
A fixed manual allocation instead uses one shared budget times the largest
distance factor. Overlap is then disabled. The visitor pool is converted to cars
once. The separate AADT overlap correction still applies. Do not sum map clicks.

## 2026 sensitivity

Use the three vehicle profiles, December weighting and return assumptions in
visitor_scenarios.md. Use all competitor weights at 100%. Values are modeled
served sessions per day. Full visitor overlap is assumed in the area columns.

| Pin | Original point, radial competition | Area, radial | Original point, balanced roads | Area, balanced roads |
|---|---:|---:|---:|---:|
| Lakefront 19.170000, 99.900000 | 1.2628 | 1.1646 | 1.7932 | 1.6538 |
| Cooperative 19.166897, 99.910588 | 1.4112 | 1.3446 | 2.0748 | 1.9769 |
| June Market 19.178148, 99.888549 | 0.8928 | 0.9294 | unavailable | unavailable |

At June Market 50% overlap yields 0.9475 sessions/day and zero overlap 0.9655.
No observed monthly attendance, destination overlap or charging transactions
were used to fit these scenarios.
