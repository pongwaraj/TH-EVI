# Destination DC sensitivity check

Planning and Analysis share the opt-in model_return setting in the station
assumptions. It is saved locally across pins. Off preserves the Phase 1 estimates.
The option only applies within a tourism catchment. For sales-anchored sites it
changes visitor attribution and seasonal allocation within the existing budget.

For each origin, use its outbound distance as a proxy for the return distance.
The first leg ends at home or the user-selected next charging stop, whichever
is nearer, capped at the battery range above 15% reserve. The cap assumes an
intermediate stop exists. No routing evidence establishes the selected distance.
Subtract arrival energy from first-leg consumption plus reserve, flooring at zero.

For a positive gap only, a conditional fraction of drivers who would skip
arrival charging choose destination DC. Day visitors need enough time for
the gap at mean active power plus plug overhead. Overnight visitors have
enough time by assumption. A user-specified fraction of overnight visitors
substitutes hotel charging for all destination DC. The two cohorts partition
the existing visitor stream. No new vehicles or second sessions are added.
The station share, availability, opening hours and capacity still apply.
The gap is a decision threshold. Energy projections retain the configured
mean session kWh and do not estimate individual metered delivery.

## Reproduction

Bundled data, 2026, one 120 kW cabinet, two bays, 24 h, 97% availability,
60 kW active, 5 min overhead, 30 kWh/session. Example settings are 150 km,
50% conditional destination choice, 60 min day dwell, 30% overnight and
50% hotel substitution. Values are total served sessions per day.

| Pin | Off | Day only | Example | Next stop 50 km |
|---|---:|---:|---:|---:|
| 19.170000, 99.900000 | 1.1484 | 1.2975 | 1.2521 | 1.1266 |
| 19.166897, 99.910588 | 1.3467 | 1.4227 | 1.3881 | 1.3244 |

These are sensitivity inputs, not surveys or measured site counts. Further
work includes observed route choices, charging time and battery distributions,
the actual lodging supply and separate local, transit and commercial cohorts.
