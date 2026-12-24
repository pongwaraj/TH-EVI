# Chiang Mai two-station calibration

The 2026 observed-transfer preview now fits Meta Mall and Super EV Hub Chiang Mai Cultural Center together. This applies to Chiang Mai locations supported by the existing activity surface. It does not change the raw heat-grid scores or the separate residential market comparator. Other provinces retain their existing models.

## Evidence

Meta Mall uses the existing July–September 2026 observation file, 86,285.97 connector kWh across 92 calendar days. The average is 937.890978 kWh per day. The primary observation and time holdout retain their original counting rules.

Super EV Hub uses the reported 130 typical charging visits per day already recorded in data/station_ground_truth.csv and confirmed by the user. There is no dated daily count series for this station. The reported 300 visits describes a peak day and is excluded from fitting. The operator documents a 720 kW shared-power site with 12 charging points at https://evpowerenergy.com/en/super-ev-hub/old-chiang-mai .

The hub has no supplied measured daily connector kWh. Its calibration energy is therefore a planning proxy of 130 × 30 = 3,900 kWh per day. This fixed 30 kWh does not change when a caller changes the proposed station's average session energy. Keep this source distinction visible in outputs.

## Fit and accounting

Retain the existing activity support, distance kernel, verified shared-power competition and outside option. Fit two positive quantities, the common choice-pool energy and a station-specific utility multiplier for the cultural-center hub. Use geometric bisection to match the ratio of the two reference energy targets before any proposed station enters the market. Then set the pool from measured Meta Mall energy. The multiplier applies only to the existing cultural-center station. It is carried into the airport competitor calculation too.

This reconstructs both references within the same market. Do not sum separately inferred markets, apply an uplift to every new site, or multiply the reported peak into ordinary-day demand. Candidate allocation, operating hours, availability, capacity and energy accounting continue to apply once. Energy displaced from existing stations and the outside option must reconcile with the proposed station's served and unserved energy.

The API returns reference_calibration with both reconstructions, the hub multiplier, its reported-count source, the fixed energy proxy and independent_validation=false. The old Meta-only prediction for the hub is included as single_primary_secondary_visits_per_day. Daily_demand_holdout still describes the Meta Mall time holdout only. It does not validate the second station or a new site. The legacy venue comparison is hidden in the popup when the two-reference result is present so it cannot be confused with the main estimate.

## Interpretation and limits

This version attributes the reference discrepancy to station-specific attraction after controlling for the existing activity surface. Two references alone cannot establish whether the discrepancy instead comes from local market size, taxi concentration, tariffs, dated seasonal changes, or an incorrect spatial distribution. A reconstructed reference is an in-sample fit, not an accuracy result. There is no independent multi-station holdout or confidence interval. Low/Base/Best remain user-selected input sensitivities.

Under this interpretation a busy competitor can reduce demand allocated to a nearby proposal. A higher observed competitor count does not alone establish a higher count at every neighboring site. The resulting Krudam estimate must be accompanied by this interpretation and the source distinction rather than presented as confirmed traffic.

Run python -m pytest tests/test_site_demand.py tests/test_two_station_calibration.py tests/test_airport_demand.py. Use scripts/evaluate_krudam_two_reference.py to reproduce the candidate request against a local or deployed API.
