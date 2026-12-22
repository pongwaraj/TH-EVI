# TH-EVI demand models

The Planning and Analysis station preview is served by the site-preview endpoint. Executive includes an optional comparison using the same renderer. Its original coordinate estimate and financial inputs are separate. A heat-map color expresses relative screening intensity. Never sum competing pins, nested disks, or separate model estimates.

For 2026 see [market assumptions](docs/market_calibration.md). Within a cumulative 10 km disk the market combines resident energy divided by energy per visit, selected nonlocal road demand after visitor removal and visitor demand. The station competes for these streams. Proportional capacity sharing is applied before seasonal averaging. When road groups are enabled the headline uses the traffic breakdown. The market remains a comparison and excludes incremental direct visits.

## Business-area experiment

Only Chiang Mai and Phayao receive a secondary comparison. Each populated grid cell starts with its WorldPop-based share of registered passenger BEVs. Use the maximum of zero and 1 − (distance / radius)² across urban_fringe areas in the provincial business CSV. Weight by 1 + 0.5 × this score, then divide by the BEV-weighted provincial mean weight before slicing the market. The 50% peak is a test assumption. Overlapping zones do not stack. Connector areas are excluded to reduce overlap with through travel.

This reallocates resident charging opportunities, preserving the provincial stock. Population, households, rival inventory, visitor and through streams stay fixed. Refit the reference on the same weighting. The API field market.activity_comparison does not alter the headline, sizing or financial inputs. No income, daytime mobility or surveyed EV ownership by neighborhood is inferred. Zone inventories are incomplete and the two cities have different coverage.

## Weekday inbound trip sensitivity

For the 2026 traffic market only, optional market.daytime replaces part of the nonlocal road stream on weekdays. Count accessible passages after the configured visitor overlap deduction. Use transit cars in transit-only mode. Otherwise assume through_share applies equally to traffic volume and charging demand. Multiply those passages by weekday_share, bev_share and charge_probability, removing the same weekday_share of original through demand first. Apply the existing scenario multiplier, station choice and opening assumptions. Share capacity before averaging over calendar cells. Holidays and festivals keep their original demand.

The 10 km comparison uses the baseline resident grid independently of the business-area trial. The UI example percentages are illustrative. There are no measured origin-destination flows, hourly peaks or unique vehicle counts in this calculation. Trips on roads outside the traffic sample are excluded. Headline visits, sizing and financial inputs remain unchanged.

## Destination dwell comparison

The four editable parking examples (café, restaurant, leisure and lodging) compare connector energy for a single stop. Assume an available bay at opening, effective AC acceptance set by the user and simultaneous DC use of all bays. DC power per car is the lesser of mean active power and total site power divided by bays. For each option, cap parking by operating hours, subtract plug overhead once, floor usable minutes at zero and cap delivered energy at the session target. Target attainment uses unrounded energy.

The example durations are scenarios without measured parking data. Venue counts, where available, provide context only. This comparison does not estimate arrivals, queueing, battery state, unique vehicles or revenue. It does not change market demand, the separate AC calculator or the DC forecast.

## Destination capture sensitivity

The 2026 unsegmented traffic market can test one destination at a time. Enter new arrivals per day (check-ins for lodging), passenger car mode share, people per car, BEV fraction, DC need among BEVs and conditional probability of choosing this site. Capture already reflects competing alternatives. The scenario multiplier applies once to attempts. Deduct the user-specified union of overlaps with resident, road and visitor demand once, then apply opening share and availability. These inputs are assumptions, not inferred from POI counts. The browser retains applied inputs by coordinate, province and year until reload. Dwell starts from the venue example and can be changed independently.

Count additional full-target sessions only if shared DC power during the stop after overhead can deliver the target. Partial charges are excluded. Assume parking during opening hours up to the daily operating window. The baseline gets priority in each calendar cell. Bound new sessions by remaining site energy and bay minutes, assuming new vehicles occupy a bay throughout the stop. Average over days after applying both limits. This is an aggregate capacity screen without hourly queue simulation. The comparison does not stack with other trials, change the headline or feed sizing or revenue.

## Heat layer and station reconciliation

Planning and Analysis share the layer intensity selector. Prefer a layer-specific display value, then the normalized score for the selected layer. A generic display value is a fallback for older grids. Scores compare cells within the current surface. Demand and net opportunity have different normalization denominators. A percentage is neither a market capture rate nor an absolute order count. The pin label uses the containing cell, not the interpolated pixel in classic view.

For the 10 km traffic market, first allocate the pool to the proposed station, modeled rivals and the outside option. For residents, split each cell's residual probability in proportion to the existing rival and outside weights before aggregating by BEVs. For roads and visitors use the traffic model's effective rival pressure and outside weight. Rival choices are modeled preferences before rival capacity, not measured sales. Deduct closed hours and downtime from proposed-station choices, then apply capacity within calendar periods. The remainder reconciles to the unchanged station estimate. Never subtract heatmap competition scores from this estimate. A high-intensity (at least 75%) cell with fewer than one estimated visit per day triggers a screening note only. This rule is not a confidence interval or a minimum demand floor.

## Phayao pin traffic

The screening grid remains a separate area model. For DC station previews use the pin coordinates and the existing road geometry checks (within 80 m of the digitized line and 800 m of an estimated counter, enabled rows only). The co-op retains its separate 50 m same-section proxy. Join the 2568 DOH file by province, route, survey kilometre and total count, requiring one match. Only passenger car columns 1 and 2 enter the passenger BEV calculation. Counts cover both directions. Proxy access is half unless replaced by a pin survey.

When there is no match, show the nearest usable counter for context only. Use the location-type assumption instead of importing the cell centre's counter or a bounding-box total. Location type is a grid classification, not confirmation of frontage. Shore distance is straight-line distance. Attraction coverage comes from the visitor model, without a second traffic uplift.

The pin form supports either complete days or one partial-day window. For the latter divide observed vehicles by the supplied fraction of daily traffic, keeping the accessible fraction observed in that window. Use a comparable local hourly profile and day type. The sample is a scenario and may be biased by timing or directional imbalance. Do not extrapolate linearly by hours. Both options replace the default before tourist overlap, station choice and service limits. Clearing the entry or reloading restores the original estimate.

## Competition sensitivity

The rival panel compares the same measure as the headline. The unsegmented traffic market uses the outer 10 km ring after availability, opening and capacity. Segmented previews retain the traffic result. A submitted weight multiplies the rival's contribution to road choice and to each residential origin where the station ID matches. It does not change total market size, remove inventory records or refit the reference. Only the listed traffic rivals are adjustable. The residential grid can contain additional stations and uses its existing calibration inventory.

Optional trials multiply the manual access weight by the assumed open fraction for missing hours (uniform demand across 24 hours) and by 1 / compatible outlets for multi-outlet stations without known total power when testing a single shared rating. Listed hours are displayed without inferring an hourly traffic profile. These are sensitivity assumptions, not operating evidence. Do not discount access for a second time when the same restriction is already captured by hours.

Directed routes affect only road and visitor choice at matched anchors. The pin-to-rival journey cannot substitute for trips from different residential origins. The panel reports route coverage and uses straight-line distances for unmatched locations. Reset restores the baseline without changing the headline.
