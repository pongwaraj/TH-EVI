# TH-EVI: Thailand Electric Vehicle Infrastructure Projection Model

TH-EVI estimates EV charging demand for Thailand locations, with a Chiang Mai
pilot dataset. The project combines EV adoption forecasting, location demand,
station-level demand, hourly load shaping, queue sizing, and validation reports.

## Quick Start

```powershell
pip install -r requirements.txt
python tests\run_demo.py
```

Run the API and local map:

```powershell
python -m th_evi.api
```

Then open `http://localhost:8000`.

### TH-EVI Executive

Open `/executive` from Planning or link directly with
`/executive?coords=16.822570,100.250233`. Choose either starting point.

- Paste coordinates or a full Google Maps link to start automatically.
  When typing coordinates, press Enter or select **วิเคราะห์พื้นที่**.
  Verify the suggested province, based on nearby reference points within
  20 km. To override it, select the province and click **วิเคราะห์พื้นที่**.
- Select a province and click **โหลด Heat Map** without coordinates.
  Zoom in and click the map to analyze a location. Subsequent clicks
  reuse the same province layer. Loading the province overview clears
  the current pin and site results. Word export requires a selected pin.

The **ลองตัวอย่าง R7F2** button loads the reference site on demand.

The map shares Planning's 500 m and 250 m Demand layers, palette and snapshot renderer.
The daily estimate uses the legacy point model after competition. Pilot map
scores are relative and do not provide daily sessions. Hardware suggestions
use `recommend_station_spec`. The editable target and the selected station
feed both the preview and the in-memory Word export.

Review the fixed investment and operating assumptions for each project.
The reference budget is THB 4.9 million for R7F2, independent of edits to
station hardware. Revenue is capped by default using station capacity.
For comparison with the original R7F2 report, set the target to 35 cars/day
and turn off the capacity limit. Simple payback uses the cumulative
operating surplus before financing and tax. The exported map requires
OpenStreetMap tiles and the browser's Leaflet assets.

## Project Structure

```text
th_evi/
  adoption.py      EV adoption S-curve and fleet accumulation
  location.py      Location and station demand models
  site.py          Site readiness, competitor capture, ramp-up, power sharing
  temporal.py      Hourly arrivals and Erlang-C queue sizing
  validation.py    Adoption and station validation report
  db.py            SQLAlchemy schema for reports and EV fleet mix data
  constants.py     Thailand and Chiang Mai model assumptions
  data.py          Data loading utilities for DLT, DOH, OSM, population
  api.py           FastAPI endpoints and local static frontend
  static/index.html

data/              Chiang Mai AADT, population, and charger datasets
notebooks/         Analysis notebooks and scripts
tests/             Lightweight model tests and demo runner
```

## Validation

Generate the current validation report:

```powershell
python -m th_evi.validation
```

Current validation coverage:

- Adoption layer is compared against FTI/Autolife annual BEV new passenger-car
  shares for 2023, 2024, and 2025.
- Station layer currently has one confirmed station-day. This is enough to fit
  the single `calibration_factor`, but not enough to estimate out-of-sample
  station error. Collect at least four more station-days before treating station
  validation as robust.

## Tests

Run all tests with pytest:

```powershell
python -m pytest -q
```

The tests can also be run directly if pytest is not installed:

```powershell
python tests\test_adoption.py
python tests\test_location.py
python tests\test_temporal.py
```

## Model Overview

The location model estimates daily charging demand:

```text
EV visits/day = AADT * fleet EV share(year) * charge probability
```

The station model estimates daily sessions from resident, ride-hail, tourist,
and transit components, then optionally applies a single calibrated multiplier.

The site layer converts raw area demand into site-captured sessions using:

- site readiness: visibility, access, parking capacity, signage, tenant strength
- competitive capture: nearby charger distance, guns, power, brand/access quality
- ramp-up: early-opening demand vs mature demand
- power sharing: effective kW per active gun for distributed systems
- charger recommendation: standalone cabinets vs distributed systems based on
  sessions/day, kWh/port/day, and preferred port count

The temporal layer converts daily sessions into hourly arrivals and uses
Erlang-C queueing to size plugs against explicit service levels such as
`P(wait) <= 10%` and average wait under 10 minutes.

The database schema is prepared for later EV fleet-mix enrichment: EV model
specs, monthly registrations, booking signals, and province-level fleet mix can
be stored before feeding weighted battery size, kWh/session, and charging speed
back into the demand and queueing layers.

## Data Notes

Tracked datasets include Chiang Mai AADT files, population tables, OSM charging
station data, and `Fuel_NewCar_Apr69.xls`. Large derived datasets and notebook
HTML outputs are ignored, except for `th_evi/static/index.html`, which is kept
as the local frontend for the API.

### Production database initialization

Vercel production requests use the existing PostgreSQL schema. Provision a new
database and apply schema upgrades before deployment via the database setup
process using `th_evi.db.create_session_factory()`. The web request handler
does not run DDL or reset sequences. Local SQLite initialization is unchanged.
