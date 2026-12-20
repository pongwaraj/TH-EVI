# Tourism scenarios in Planning and Analysis

These are conditional station visits. Do not use the origin weights as a survey, or sum neighboring map clicks. Each click is a separate proposed station.

## Inputs

- The Ministry of Tourism and Sports annual visitors are transcribed from NSO table 17.1, pages 159–162, 2568. https://www.nso.go.th/nsoweb/storage/file_or_link/2026/20261104110045_65657.pdf#page=191
- visitor_origins_256910.csv uses DLT October 2569 Ror.1, total and BEV, cells B8 and N8 from the provincial sheets plus the central sheet as Bangkok. Totals match the national sheet, 12,893,267 cars and 451,875 BEVs. https://web.dlt.go.th/statistics/load_file_select_new_car.php?t=3&data_file=1340
- Province proxies use median subdistrict coordinates of district 01, falling back to province medians, and a Bangkok city point. Source https://github.com/kongvut/thai-province-data (api/latest/sub_district.json, district.json, province.json).
- OSRM driving table from these proxies to 99.910588,19.166897 in km. The opposite carriageway route from 99.91020,19.16650 turns at 99.906532,19.171058 and reaches the entrance after 1.289 km. This indicates a possible approach, not permission to cross or a field-verified driveway. © OpenStreetMap contributors, https://www.openstreetmap.org/copyright and https://project-osrm.org/
- Calendar snapshots from holidays 0.111 TH, 2025–2050. Future holidays are projections. Annual visitors and vehicle mix use fixed vintage data.

## Assumptions

Default origin weights are Ror.1 stock divided by squared route km (minimum 50 km). Exclude destination province and normalize. Other sites use great-circle km times 1.25. Enter survey weights in Thai province names to replace this proxy. Estimated energy consumption is 18 kWh/100 km, initial SOC 90%, battery 60 kWh. Recharge to 80% at 15% en route. The 20% charge propensity floor rises linearly toward 100% between 55% and 15% SOC.

Landmark, ordinary attraction and local museum/market defaults are 30%, 10% and 5%, scaled down if the province sum exceeds 100%. Only the closest normalized catchment applies. Multiply by 1 minus squared normalized distance. Use car share 70% and occupancy 2.5. One side has 50% access. Opposite side contributes another 50% times exp(-detour_km/3) where a route is available. Override for verified site access.

Default overlap is 100%. Replace the overlapping AADT component before adding destination demand. Reference station models attribute visitors within their existing energy budget. Daily visitor weights 1, 1.5 and 3 are normalized by calendar day counts. Jan 1–2, Apr 13–15 and Dec 31 are editable peaks and take precedence over weekends and holidays. Capacity applies before averaging. No multipliers were calibrated to transactions.

The two map workspaces request allow_traffic_scenario. Historical API clients without this flag retain their old behavior. Personal overrides in browser storage apply across clicks until reset.
