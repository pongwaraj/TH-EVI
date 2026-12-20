"""Conditional destination DC choice within the existing visitor pool."""


def return_trip(mix, options, station):
    # A traveller already expected to charge on arrival cannot be counted again.
    battery = options["battery_kwh"]
    consumption = options["kwh_per_km"]
    overnight = options["overnight_share"]
    hotel = options["hotel_substitution"]
    base = mix["charge_rate"]
    fleet = mix["traveller_bev_share"]
    free_minutes = max(0., options["day_dwell_minutes"] - station.plug_overhead_minutes)
    deliverable = free_minutes * station.mean_active_kw / 60
    day = night = short = 0.
    for r in mix["origins"]:
        weight = r["weight"] * r["bev_share"] / fleet if fleet else 0.
        # Limit the first leg to a feasible 100% -> 15% even on long routes.
        leg = min(r["km"], options["next_stop_km"], .85 * battery / consumption)
        gap = max(0., leg * consumption + (.15 - r["arrival_soc"]) * battery)
        needs_charge = gap > 1e-8
        r.update(return_leg_km=leg, return_gap_kwh=gap)
        short += weight * needs_charge
        additional = (1 - r["probability"]) * options["return_capture"] * needs_charge
        day += weight * additional * (gap <= deliverable + 1e-8)
        night += weight * additional
    # Hotel charging substitutes for public DC on overnight trips only.
    day_rate = (1 - overnight) * (base + day)
    night_rate = overnight * (1 - hotel) * (base + night)
    mix.update(arrival_charge_rate=base, return_shortfall_share=short,
               day_charge_contribution=day_rate, overnight_charge_contribution=night_rate,
               charge_rate=min(1., day_rate + night_rate))
