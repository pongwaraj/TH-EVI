# Chiang Mai observed station session energy

Updated 13 November 2026 from the three Order List exports supplied by the user. The local reference remains **27 kWh per meaningful charging order**, rounded from 26.804294 kWh/order across 6,611 orders. This is connector energy per charging event, not power in kW, a unique vehicle count, or daily site demand.

| Station | Rated power provided | Observation window | Meaningful orders | Connector kWh | kWh/order | Orders/calendar day in observed range |
| --- | ---: | --- | ---: | ---: | ---: | ---: |
| Meta Mall | 240 kW × 3 | 18 May–13 Nov 2026 | 5,888 | 160,898.60 | 27.33 | 32.71 |
| Grand Siri Apartment | 120 kW | 9 Oct–13 Nov 2026 | 489 | 11,865.35 | 24.26 | 13.58 |
| TCE office | 30 kW | 4 May–12 Nov 2026 | 234 | 4,439.24 | 18.97 | 1.21* |
| **Pooled** | Mixed contexts | Volume weighted | **6,611** | **177,203.19** | **26.80** | — |

\*For TCE office this is orders divided by 193 calendar days between the first and last observed order. The export has orders on only 131 of those dates; without an operating calendar and uptime/import-completeness logs, unobserved days cannot be called zero demand.

## Method and interpretation

- Count only `Normal` records with duration at least 300 seconds and connector energy at least 1 kWh. The daily figures use the start date and inclusive calendar days from first through last observed order. No zero-order days were imputed.
- The order-weighted average is total connector kWh divided by total meaningful orders. The 27 kWh runtime default is unchanged after refresh; the underlying average shifted from 27.35 to 26.80 kWh/order.
- The three stations differ in power, opening period, and likely access context. The pooled figure is a practical energy-per-event divisor, dominated by Meta Mall (about 89% of included orders). The individual stations should stay visible for sensitivity analysis; their orders/day must not be transferred straight to a new site.
- The October–November Grand Siri data expands the earlier opening-period sample (71 meaningful orders, 9–18 October) to 489 meaningful orders through 13 November. The Meta Mall May–November export reproduces its prior July–September aggregate exactly: 3,147 orders and 86,285.97 kWh.
- Each source workbook is recorded by file name and SHA-256 in `data/chiang_mai_dc_session_energy.json`. Customer names, account IDs, order IDs, VINs, and raw session records are not stored in the repository.

## Runtime behaviour and limits

- The shared province registry resolves the 27 kWh value from `data/chiang_mai_dc_session_energy.json` and checks the station totals, pooled mean, rounding, and profile provenance. Missing or inconsistent evidence fails closed.
- `/api/charging-demand/preview` and `/api/charging-demand/site-preview` may use this reference when no explicit session energy is supplied. A caller-specified positive value still overrides it and is labelled as such.
- Session energy converts a fixed energy amount into charging-event equivalents; it does not scale the underlying energy demand. The Heat Map remains a screening score and is not calibrated by this refresh.
- The observed daily rates are descriptive for these station records only. Uptime, complete export coverage, public access, connector availability, unique vehicles, and constrained/unserved demand have not been verified. This data does not create an out-of-sample forecast or justify changing Low/Base/Best cases for a different site.
- The earlier Meta Mall temporal check remains limited to kWh/order conditional on the known order count in a held-out month. It does not validate visit frequency, station capture, daily demand, or the Heat Map.
