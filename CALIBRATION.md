# Demand calibration checks

Run from the repository root with dependencies and httpx installed.

    python -m pytest -q tests/test_market.py tests/test_market_activity.py tests/test_market_balance.py

Use the same energy, station settings, observation dates and inventory for both models. The reference market uses Meta Mall alone. Fit its choice multiplier separately for the original and activity-weighted distributions. The later part of the same site's history measures stability. It cannot validate a transfer to another site.

For a retrospective cross-site diagnostic, exclude each station from its own competitors. Use the two other venues in demand_calibration.VENUES, their Oct 23–Nov 5 daily means, one and two outlets respectively at 30 and 120 kW, 97% uptime, 30 kWh per charge. For each activity flag evaluate capture(field(lat, lon, exclude=station_id, activity=flag), utility(kw/guns, guns) * calibration(flag)["multiplier"])[1]. Multiply effective_bev by 1.75 × 0.97 / 30 and compute mean absolute error across sites. This compares local-only predictions with total sales. The training reference is later than these observations. It is a diagnostic with mismatched periods, not a prospective accuracy claim.

Before promotion obtain matched-period observations across more station types including Phayao. Hold out entire sites and future periods. Report station-level errors, check provincial conservation and verify that calibration does not inflate total market demand. Do not publish private operational records in this repository.
