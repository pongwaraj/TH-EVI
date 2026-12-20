# Phayao business POIs

The file data/poi_phayao_business.csv supplies the map and reference export only.
The existing 26 weighted/context records keep their original IDs and fields.
Rows keyed to those records add district and optional source metadata only when
the parent is present. The 842 additional places have phayao_osm_ or phayao_stay_ IDs and
do not influence road demand scores. Counts refer to points, not distinct premises.

Sources and scope

- © OpenStreetMap contributors, ODbL https://www.openstreetmap.org/copyright
- Overpass snapshot 2026-12-20T02:10:04Z. Named nodes, ways and relations with
  amenity, shop, tourism or leisure in (18.75,99.65,19.8,100.85). Non-point
  geometries use bounding box centres, not vehicle entrances.
- OpenFreeMap planet 20261214_190122_pt, zoom 14 around district and seed
  locations. Supplemented 67 points, including English-only names. Source
  links identify individual OSM elements. Snapshot dates are not dates of
  business verification. Business hours and contact fields are optional.
- Districts assigned by point containment in pro_code 56 from
  https://github.com/chingchai/OpenGISData-Thailand/blob/master/districts.geojson
  using the local Kwan Phayao water polygon to exclude lake points.
- Omit unnamed or generic facilities and non-target infrastructure. Merge
  reviewed duplicate anchors and close same-name records. Preserve separate
  tenants and complexes. A point can be stale, closed or incorrectly tagged.
- Tops Plaza Phayao is the complex. The separate Tops Super Store point is
  tagged department_store. No separate Robinson Phayao branch was inferred.
  https://corporate.tops.co.th/th/store-branch/tops-plaza-phayao/

## Destination Charging (Phayao only)

The shared map control loads /api/heatmap/phayao-destination and temporarily
hides the baseline surface. The separate layer covers all lodging sites in
the province, even outside the road grid. A click still analyses baseline
road demand. No lodging counts are added to DC sessions or Word forecasts.

For each 250, 500 or 1000 m cell the screening score equals the number of
properties plus the sum of min(reported rooms,100) per property times the
assumed overnight hours divided by 800. The cap and 8 h default are screening
assumptions. Unknown room counts contribute only a property point. Teal bands
use 30% and 65% of the peak for the selected grid. Tooltip room-hours use
uncapped reported rooms at full occupancy. These are neither occupied stalls
nor an EV forecast. Shoreline distance is a straight-line local approximation.
The grid excludes the lake and assigns each property to exactly one cell.

The 2026-12-20 inventory merges Hop Inn Payao into Hop Inn Phayao and the
near-coincident Yousang Resort into Yorsang Resort (provisional). UP Dorm is
housing. The four added hotels have map links from
https://www.checkinchill.com/public/content/phayao-hotel and matching hotel
listings. Each row links to its own evidence. Room counts with conflicting
sources were omitted for Win, Sabuy and Northern Lake. Parking and charging
are public reports requiring a site check. No unreported facility is assumed
absent. The export /api/phayao/hotel-leads.csv includes follow-up fields.
