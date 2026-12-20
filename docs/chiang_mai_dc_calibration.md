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
