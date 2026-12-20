# Chiang Mai public DC point calibration, version cm-dc-20261105

Use this comparison only for 2026 Chiang Mai public DC sites with 30–720 kW total installed power. Planning shows it for 24-hour operation next to the independent energy transfer estimate. Executive requires an explicit click to use it as the first-year target. A later equipment change preserves the entered target and refreshes the comparison. The correction is pre-capacity. The financial preview retains its own service limits. No changes to area scores, competitor weights, or defaults in other provinces.

## Replay

From the repository root with openpyxl installed, run
`python -m scripts.audit_chiang_mai_heatmap --orders-dir "<local directory containing the three original exports>"`.
Only aggregate results are retained. The audit checks the source hashes, calendar windows, unique orders and legacy baselines. It excludes the candidate itself from the retrospective competitor set where present.

Include Normal sessions of at least 300 seconds and 1 kWh. Count starts on local calendar days including zeros. Exclude the partial export day Nov 13. Use the existing 0/14/42 day run-in rules. The original windows were selected retrospectively. This is a historical backtest, not a prospective trial.

Fit log(observed mean / legacy net) against log(total kW / 120), one observation per station, with a unit L2 penalty on slope and intercept to shrink corrections toward identity. The correction does not identify a causal effect of adding chargers. Location, dwell, operating reliability, adoption and power are confounded. Do not optimize hardware by maximizing this estimate.

| Station | Training through Nov 5 | Orders / days | Nov 6–12 mean | Legacy | Corrected | Retrained without this station |
|---|---|---:|---:|---:|---:|---:|
| TCE Office | May 4 | 230 / 186 | 0.57 | 11.00 | 2.39 | 6.82 |
| Grand Siri | Oct 23 | 227 / 14 | 17.57 | 21.70 | 12.76 | 11.77 |
| Meta Mall | Jun 29 | 4875 / 130 | 48.14 | 19.70 | 41.88 | 55.57 |

Mean absolute error across three station weekly averages in sessions/day is 14.33 before, 4.30 after and 6.49 with each station excluded from fitting its own correction. Grand Siri worsens. This test does not measure daily fluctuations, validate the separate energy-transfer model or establish accuracy for new sites. Freeze this version before collecting a later validation period.

## Venue comparison cm-dc-venue-20261105

The original power curve is frozen. For each of the three observed groups we
compare mean sessions from Oct 23 to Nov 5 inclusive with the unrounded
power estimate at the reference station. The additional log multiplier is
the sum of those log ratios divided by (number of stations + 1). With one
station per group this halves the residual on the log scale. The common
14-day window is the longest shared post-run-in training period. The
difference includes both recency and venue effects. It cannot identify
their separate contributions.

| Group | Training orders in 14 days | Power only | With venue | Nov 6–12 mean |
|---|---:|---:|---:|---:|
| Office / retail | 24 | 2.39 | 2.03 | 0.57 |
| Apartment / condo | 227 | 12.76 | 14.38 | 17.57 |
| Community mall | 690 | 41.88 | 45.43 | 48.14 |

MAE across station averages falls from 4.30 to 2.45 visits/day. The same
week was inspected during earlier development. This is a retrospective
comparison. When each station is omitted from both fitting steps its group
has no peer, so the result reverts to the refitted power model (MAE 6.49).
Collect new stations and later complete weeks before claiming transfer.

Planning and Executive suggest the known venue within 50 m of a reference
pin, otherwise one unambiguous recognized category from the point model's
top POIs within 35 m. Users can override the suggestion. Tourism and road
hubs have no reference yet, so use power only, as do ambiguous sites.
