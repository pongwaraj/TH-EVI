# Demand calibration checks

Run from the repository root with dependencies and httpx installed.

    python -m pytest -q tests/test_market.py tests/test_market_activity.py tests/test_market_balance.py

Use the same energy, station settings, observation dates and inventory for both models. The reference market uses Meta Mall alone. Fit its choice multiplier separately for the original and activity-weighted distributions. The later part of the same site's history measures stability. It cannot validate a transfer to another site.

For a retrospective cross-site diagnostic, exclude each station from its own competitors. Use the two other venues in demand_calibration.VENUES, their Oct 23–Nov 5 daily means, one and two outlets respectively at 30 and 120 kW, 97% uptime, 30 kWh per charge. For each activity flag evaluate capture(field(lat, lon, exclude=station_id, activity=flag), utility(kw/guns, guns) * calibration(flag)["multiplier"])[1]. Multiply effective_bev by 1.75 × 0.97 / 30 and compute mean absolute error across sites. This compares local-only predictions with total sales. The training reference is later than these observations. It is a diagnostic with mismatched periods, not a prospective accuracy claim.

Before promotion obtain matched-period observations across more station types including Phayao. Hold out entire sites and future periods. Report station-level errors, check provincial conservation and verify that calibration does not inflate total market demand. Do not publish private operational records in this repository.

## Separate time and station checks

Run `python -m pytest -q tests/test_market_validation.py` alongside the checks above. The preview reports aggregate errors only.

- Time check at Meta Mall uses Nov 13–Dec 3, 2026 to predict each day of Dec 4–17 with a constant rate. Signed bias is predicted minus observed. MAE averages absolute daily differences. WAPE divides the sum of absolute differences by the total actual count and is undefined for a zero total.
- Cross-site check fits only Meta Mall's Oct 23–Nov 5 order mean using earlier energy per order. Recover Nov 6–12 means for the two other sites by subtracting counts through Nov 5 from the post-run-in cumulative totals. Verify calendar boundaries before scoring. Neither target's sales enter fitting. Use the outlet and energy assumptions above, with a separate fit for each grid. The score is the equal-weight MAE of two station means, not a daily error. These are retrospective checks with a shared inventory snapshot and no assurance of historical uptime.
- The pin sensitivity uses the current 35-day fit and applies exponents 0, 0.5 and 1 to the multiplier on local choice odds. Road and visitor inputs stay fixed and service capacity is reapplied. The new table does not select an exponent. Its three estimates are scenarios for the same pin, not a prediction interval.
- No local validation claim follows from these checks. Match Phayao observations by site, outlet configuration, opening hours and period. Exclude each evaluated site from its own rivals and reserve new sites and dates before selecting a production weight. The daytime and destination trials require separate evidence of nonresident arrivals and overlap.
