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

## Sales follow-up review, 2026-12-20

All 64 hotel IDs have a review row in data/phayao_hotel_review.csv. The map
and exports join by poi_id. Fields with no matching public evidence are
blank. Do not treat a blank as zero or absence of equipment. A reported
parking count is for cars, not available EV bays. The notes flag disputed
figures. For inconsistent room counts the screening figure generally uses
the hotel or tourism directory over a booking channel. Confirm operating
capacity directly before using it for an offer. Rows are not phone-verified.
The daily-closure report for Phayao Ror Ter pauses outreach. It remains
in both lists for audit but is excluded from overnight density.

The AC and DC queues are separate preliminary sales priorities. They are
not forecasts of utilization, conversion or investment returns. Tiers are
editable screening assumptions. The rank within a tier gives a call order.

- AC A requires a phone, at least 40 reported rooms and on-site parking
  or at least 15 reported spaces. B considers smaller properties with
  parking evidence. Off-site, fewer than four known spaces, missing phone
  or insufficient evidence are C. Within a tier sort by phone availability,
  rooms and spaces. Reported chargers prompt a capacity review first.
- DC B requires a phone, parking evidence and either 30 spaces, public
  parking or a local counter match at 10,000 vehicles/day or above. DC A
  requires the traffic condition plus public parking or 30 spaces, and
  the nearest eligible mapped station must be at least 500 m away. Other
  cases are C, including known DC sites requiring an expansion study.
  Prefer sites without nearby mapped DC, then larger lots and a matched
  counter. Ties use the stable POI ID. Counter AADT is not hotel traffic.
  Distances use the provincial competitor inventory, exclude unreviewed
  national KML entries and never establish charger ownership.
- Source links are in the CSV, including TAT, Thai MICE Connect, property
  pages, travel directories, OpenStreetMap, Saifah and EVNav. Counts in
  the directory do not imply simultaneous charging. Confirm visitor
  access, overnight use, site rights and power before proposing a design.

Use /api/phayao/hotel-leads.csv?sort=ac or ?sort=dc. Legacy requests default
to AC. The final columns are for the sales team's own field observations.
