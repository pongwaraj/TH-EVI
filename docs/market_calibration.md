# 2026 market comparison

The Planning and Analysis popups send market options to the site preview. The 2026 traffic model displays the 10 km market scenario as the headline. When road groups are enabled, the headline, energy, queues and daily breakdown stay on the segmented traffic scenario, including eligible direct visits. The market table remains a separate comparison without direct visits. The original traffic output remains available in the API. In observed-transfer regions the residential market is a separate comparator only. Do not add two transfers to one site. Later and earlier years retain their existing estimates.

## Spatial inputs

Rebuild with python scripts/build_market_grid.py raster.tif thailand.json data/market_2025.npz from the repository root using Pillow with BigTIFF support, Shapely 2 and NumPy. Cell centers determine inclusion. The archive contains the source grid and rasterized boundaries. Use the source attribution and applicable license when redistributing.

- WorldPop, University of Southampton, Global project R2025A 2025 Thailand constrained, UN-adjusted 1 km. https://data.worldpop.org/GIS/Population/Global_2015_2030/R2025A/2025/THA/v1/1km_ua/constrained/tha_pop_2025_CN_1km_R2025A_UA_v1.tif
- Provincial boundaries from https://github.com/apisit/thailand.json (license below).
- Normalize mapped weights separately within each province to the 2568 DOPA population and household totals. Use the same distribution to allocate DLT Ror.1 BEVs, October 2569 with November data where available. Registration and residence differ. These are fractional spatial allocations, not household or vehicle observations. No motorcycle, HEV or PHEV is treated as a BEV.
- Inventory includes eligible DC rows from intersecting provinces. Collapse repeated IDs and same-network points within 60 m. Unknown access, nearby provinces outside the intersected set, incomplete power data and road barriers remain sources of uncertainty.

## Markets and reference

Use nested disks, never sum the two. Default public DC energy per resident BEV is 35 km/day × 0.18 kWh/km × 25% public DC / 90% efficiency. These are adjustable scenario assumptions, not local trip-survey results. Only the selected nonlocal fraction of road demand remains after removing the visitor component. Add visitor demand once. The same site road flow belongs to each cumulative disk. Market volumes use 30 kWh per charge by default. Each transaction counts as a visit.

Each cell divides local demand among a proposed station, known DC sites and an outside option. Relative weights equal shared kW per outlet / 120 × sqrt(outlets) × exp(−(distance/scale)^2). The reference uses 3 km scale, outside 1 and the 10 km population disk, removing Meta Mall itself. Candidate visitor and through flows keep the separate traffic choice model. Opening, availability and service capacity apply to daily site visits before calendar averaging.

ChargeX daily totals extracted from the local aggregate outputs/chargex_20261217/daily.csv, Meta Mall only. See scripts/backtest_chargex_december.py. First 21 days fit one multiplicative choice weight to daily sales at the 720 kW six-outlet site. Use the fully matched first 21 days for energy (30,834.74 kWh / 1,210 meaningful orders). Compare to the next 14 days before refitting all 35 days. Predicting the later mean from the earlier mean tests temporal stability only. It does not validate cross-site transfer.

A single site cannot identify local customers separately from long-distance sales. Fitting all observed sales as local attraction can materially overstate the impact of a new station. The multiplier is a scenario, applied to candidate local choice odds, not to the market size. Set transfer to zero for no transfer, or interpolate in log odds. The through share is a scenario too. Values at 0 and 100% are sensitivity cases rather than confidence bounds.

## Boundary license

The MIT License (MIT)
Copyright (c) 2012 Apisit Toompakdee.

Permission is hereby granted, free of charge, to any person obtaining a copy of this software and associated documentation files (the "Software"), to deal in the Software without restriction, including without limitation the rights to use, copy, modify, merge, publish, distribute, sublicense, and/or sell copies of the Software, and to permit persons to whom the Software is furnished to do so, subject to the following conditions:

The above copyright notice and this permission notice shall be included in all copies or substantial portions of the Software.

THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR IMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF MERCHANTABILITY, FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT. IN NO EVENT SHALL THE AUTHORS OR COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER LIABILITY, WHETHER IN AN ACTION OF CONTRACT, TORT OR OTHERWISE, ARISING FROM, OUT OF OR IN CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER DEALINGS IN THE SOFTWARE.

## Meta Mall competitor reconciliation (21 December 2026)

The comparison uses the normal model inventory, without the sales overlay. Both environments returned the same 114 Chiang Mai station IDs. After excluding Meta Mall itself, screening for eligible public DC and deduplicating same-network sites within 60 metres, the local reference had 13 / 39 competitors inside 5 / 10 km. The published database had 8 / 25. Eleven October records still contained assumed power and three had ambiguous connector descriptions. Published database fields override file fields, so updating the CSV alone left those records ineligible.

Run `python -m scripts.reconcile_meta_mall --target local` or `--target cloud` for a rollback rehearsal. The one-time repair uses the existing station IDs, reviewed branch data and operator/directory links from the repository. It preserves access flags and refuses missing, displaced or subsequently edited targets. With `--apply` it saves affected originals under tmp before updating. Do not reapply this snapshot to override newer evidence. Promote new branch reviews separately. Recycle the deployed functions after a repair to refresh the cached inventory and calibration.

The endpoint now returns rivals_5km and rivals_10km under market_basis.calibration for the reference station, separate from the candidate rings. The July–September energy assumption gave 15.94510. Matching energy to the training period gives 13.88512. These are choice odds multipliers, not demand growth. The 21-day training mean of 57.62 versus the next 14 days at 51.00 gives a +12.98% holdout error in both environments. The correction aligns the competitive field and does not by itself improve predictive accuracy.


## Phase 2.1 reconciliation

Run python scripts/reconcile_market_orders.py to compare EV Station Operation partner-insights
with customer-value and the daily count archive. Only station aggregates are retained.
Count each normal charge of at least five minutes and 1 kWh, including 311 anonymous
charges in the last 14 days. Their energy is missing from customer-value. Do not
divide the identified subset's kWh by all visits. The holdout measures order counts
only. The final 35-day fit uses the first 21 days' energy intensity. A reference site
includes through traffic and local visits, so transfer to another city remains unverified.

For the Phayao cooperative, grid net sessions and the residential/road choice model
are independent. The latter starts with residential BEV energy plus passing traffic and
visitors. Its accounting reports gross, after_choice, after_opening and served per day.
The grid value is a comparison only. Both models have different traffic inputs.
