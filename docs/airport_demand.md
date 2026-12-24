# Airport Demand — public DC screening

The station preview applies an independent proximity search (10 km straight line, across provincial boundaries). Raw heat grid ranks remain unchanged. Review the returned assumptions.airport and scenarios[].airport_increment. Absence of an airport term is not evidence of zero local traffic.

## Inputs

* [CAAT 2025 industry report](https://www.caat.or.th/books/201819/), printed p. 35, figure 30. The top 15 passenger totals are rounded to 0.01 million. Other 21 airports use the [CAAT 2024 workbook](https://www.caat.or.th/publication/143166/), first sheet, sum of monthly totals, rows 8–43. Checksum across all 36 airports for 2024 is 140,595,606. Zero totals generate no trips. Historical counts are not a live service schedule.
* [OurAirports Thailand](https://ourairports.com/countries/TH/airports.csv), public domain airport reference points. CNX uses an estimated terminal road origin (18.769201, 98.968491). The road snapshot uses OSRM driving table distances from that origin to Krudam and nearby competitor pins (© OpenStreetMap contributors, ODbL). No live route requests on site evaluation. Other points use straight line × 1.35. Road distances do not verify driveways, queues or travel direction at other times.
* DLT passenger-car BEV share for the site province, via site_fleet. This is a proxy, not measured taxi adoption. Use verified operator trips and fleet data when available.

## Scenario assumptions, not measurements

Passenger movements already include departures and arrivals. Do not multiply by two. Divide by calendar days, multiply by 30% hired-car mode share and divide by 1.8 passengers per vehicle. Only empty repositioning is incremental. Occupied journeys, tourists, private transfers and rentals are retained in the existing baseline. Assume 6 empty km per hired leg, 0.18 kWh/km and 60% public DC energy. Reserve 50% for potential overlap with the reference and road traffic. The API field airport_overlap accepts 0–1 (1 removes the increment). These are planning parameters, not empirically estimated coefficients. No assumption that all air passengers need charging.

Allocate residual energy by distance decay exp(-(road_km/5)^2), station appeal, outside option and eligible DC rivals in the site province. Same-network pins within 80 m are grouped. Coverage of adjacent-province rivals may be incomplete. Apply opening, uptime and demand scenario once. At reference-based sites transfer from the outside option only, conserving total energy. In traffic scenarios add independently of the road flow and tourist mix. Only spare capacity counts toward the net gain. The nested market scenario includes the increment once. Day types retain the normal visitor seasonal weights. The airport term itself is an annual average.

Validate with pytest tests/test_airport_demand.py. Refresh passenger totals, service status and route snapshots when new data arrive.
