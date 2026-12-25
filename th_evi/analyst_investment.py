"""Ten-year Analyst investment cash flows, in THB before financing and taxes."""
from decimal import Decimal as D, ROUND_HALF_UP

from .site import StationSpec, service_capacity_for_demand


def whole(value):
    return int(value.to_integral_value(rounding=ROUND_HALF_UP))


def investment(pin, proposal):
    if not pin.invest_capex or proposal.demand is None:
        raise ValueError("กรอกเงินลงทุนและดีมานด์ Base ก่อนออกข้อเสนอ")
    if any((pin.invest_kw, pin.invest_units, pin.invest_ports)) and not all(
        (pin.invest_kw, pin.invest_units, pin.invest_ports)
    ):
        raise ValueError("ระบุกำลัง จำนวนตู้ และช่องต่อตู้ให้ครบ หรือเว้นว่างทั้งสามช่อง")
    units = pin.invest_units or proposal.cabinets
    kw = pin.invest_kw or proposal.power
    ports = pin.invest_ports or proposal.bays // proposal.cabinets
    bays = units * ports
    scenario = ("low", "base", "best").index(pin.invest_case)
    first = proposal.cases[scenario][1]
    cap = service_capacity_for_demand(float(first), StationSpec(bays, units * kw, kw), float(pin.session_kwh))
    ceiling = min(D(str(cap["connector_session_capacity"])),
                  D(str(cap["daily_energy_capacity_kwh"])) / pin.session_kwh)
    rent = pin.rent * bays * 12 if pin.invest_land == "rent" else D(0)
    gp = pin.share if pin.invest_land == "share" else D(0)
    rows = []
    cumulative = D(0)
    months = limited = payback_year = None
    for year in range(1, 11):
        target = first * (1 + pin.invest_growth / 100) ** (year - 1)
        if target > ceiling and limited is None:
            limited = year
        served = min(target, ceiling)
        energy = served * pin.session_kwh * 365
        revenue = energy * pin.sale
        electricity = energy * pin.energy_cost
        platform = revenue * pin.fee / 100
        gross = revenue - electricity - platform
        land = rent + gp * energy
        cost = electricity + platform + land + pin.annual_cost
        cash = revenue - cost
        if months is None and cumulative < pin.invest_capex <= cumulative + cash:
            payback_year = year
            months = max(1, whole(12 * (year - 1 + (pin.invest_capex - cumulative) / cash)))
        cumulative += cash
        rows.append(dict(year=year, target=target, served=served, energy=energy, revenue=revenue,
                         electricity=electricity, platform=platform, gross=gross, cost=cost, land=land,
                         cash=cash, balance=cumulative-pin.invest_capex))
    totals = {key: sum(r[key] for r in rows) for key in
              ("energy", "revenue", "electricity", "platform", "gross", "cost", "land", "cash")}
    target_kwh = sum(r["target"] for r in rows) * pin.session_kwh * 365
    target_sales = target_kwh * pin.sale
    target_gross = target_sales * (1 - pin.fee/100) - target_kwh * pin.energy_cost
    payback = "ยังไม่คืนทุนใน 10 ปี"
    if months is not None:
        years, rem = divmod(months, 12)
        duration = " ".join(s for s in (f"{years} ปี" if years else "", f"{rem} เดือน" if rem else "") if s)
        payback = f"คืนทุนปีที่ {payback_year} (ประมาณ {duration})"
    return dict(units=units, kw=kw, ports=ports, bays=bays, first=first, ceiling=ceiling, limited=limited,
                rows=rows, totals=totals, months=months, payback=payback.strip(), target_kwh=target_kwh,
                target_sales=target_sales, target_gross=target_gross)


def summary(pin, proposal):
    try:
        result = investment(pin, proposal)
    except ValueError as exc:
        return str(exc)
    total = result["totals"]
    limit = f" • เริ่มเกินกำลังบริการปีที่ {result['limited']}" if result["limited"] else ""
    return (f"DC {result['kw']} kW × {result['units']} ตู้ • {result['bays']} ช่อง • "
            f"รายได้ 10 ปี {whole(total['revenue']):,} บาท • ต้นทุน {whole(total['cost']):,} บาท • "
            f"เงินสดจากการดำเนินงาน {whole(total['cash']):,} บาท • {result['payback']}{limit}")
