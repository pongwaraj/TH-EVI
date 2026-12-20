# Five groups in the station preview

In Planning or Analysis, open แยกผู้ชาร์จ 5 กลุ่ม and enable the traffic
scenario. The setting is off by default and persists locally across pins.
It is separate from the pre-competition /api/demand-segments screen.
Observed station transfer estimates retain their existing energy budget
and show that the traffic split is unavailable.

Use the existing passenger traffic denominator. First remove the visitor
overlap once. Partition the remaining vehicles into local, transit and
commercial use within the counted categories. Do not add uncounted trucks
or independent fleet contracts. For each group multiply its directional
volume by its BEV fraction and DC charging probability. Blank rates inherit
the original provincial and road-type assumptions. Changing only the shares
then leaves total demand invariant. The example shares are 60%, 30%, 10%.

For visitors, use the separate day and overnight propensity contributions
when return modeling is on. Otherwise use the overnight share with equal
propensity for both visitor cohorts. Apply the existing station capture and
capacity including calendar peaks before allocating served sessions. Groups
share the same station attractiveness, average session energy and queue.
Display rounding uses largest remainders for additive totals.

## Reproduction

Use the 2026 three vehicle examples in visitor_scenarios.md, area mode with
100% destination overlap and balanced road competition with all rivals at
100%. The following are modeled sessions/day from the bundled data.

| Pin | Local | Transit | Commercial | Day | Overnight | Total | kWh/day |
|---|---:|---:|---:|---:|---:|---:|---:|
| Lakefront | 0.85 | 0.43 | 0.14 | 0.19 | 0.04 | 1.65 | 49.6 |
| Cooperative | 1.05 | 0.53 | 0.18 | 0.18 | 0.04 | 1.98 | 59.3 |

Changing only the transit BEV fraction from 610/51745 to a hypothetical
3% gives 2.31 and 2.79 respectively. Neither trip shares nor transit BEV
prevalence were measured. This is a sensitivity check, not a sales forecast.
