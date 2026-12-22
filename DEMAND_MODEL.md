# TH-EVI demand models

The Planning and Analysis station preview is served by the site-preview endpoint. Executive includes an optional comparison using the same renderer. Its original coordinate estimate and financial inputs are separate. A heat-map color expresses relative screening intensity. Never sum competing pins, nested disks, or separate model estimates.

For 2026 see [market assumptions](docs/market_calibration.md). Within a cumulative 10 km disk the market combines resident energy divided by energy per visit, selected nonlocal road demand after visitor removal and visitor demand. The station competes for these streams. Proportional capacity sharing is applied before seasonal averaging. When road groups are enabled the headline uses the traffic breakdown. The market remains a comparison and excludes incremental direct visits.

## Business-area experiment

Only Chiang Mai and Phayao receive a secondary comparison. Each populated grid cell starts with its WorldPop-based share of registered passenger BEVs. Use the maximum of zero and 1 − (distance / radius)² across urban_fringe areas in the provincial business CSV. Weight by 1 + 0.5 × this score, then divide by the BEV-weighted provincial mean weight before slicing the market. The 50% peak is a test assumption. Overlapping zones do not stack. Connector areas are excluded to reduce overlap with through travel.

This reallocates resident charging opportunities, preserving the provincial stock. Population, households, rival inventory, visitor and through streams stay fixed. Refit the reference on the same weighting. The API field market.activity_comparison does not alter the headline, sizing or financial inputs. No income, daytime mobility or surveyed EV ownership by neighborhood is inferred. Zone inventories are incomplete and the two cities have different coverage.

## Weekday inbound trip sensitivity

For the 2026 traffic market only, optional market.daytime replaces part of the nonlocal road stream on weekdays. Count accessible passages after the configured visitor overlap deduction. Use transit cars in transit-only mode. Otherwise assume through_share applies equally to traffic volume and charging demand. Multiply those passages by weekday_share, bev_share and charge_probability, removing the same weekday_share of original through demand first. Apply the existing scenario multiplier, station choice and opening assumptions. Share capacity before averaging over calendar cells. Holidays and festivals keep their original demand.

The 10 km comparison uses the baseline resident grid independently of the business-area trial. The UI example percentages are illustrative. There are no measured origin-destination flows, hourly peaks or unique vehicle counts in this calculation. Trips on roads outside the traffic sample are excluded. Headline visits, sizing and financial inputs remain unchanged.
