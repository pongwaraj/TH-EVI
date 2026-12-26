"""Pin-based A4 analysis, rendered locally without a browser or text generation."""

import json
from threading import Lock
from datetime import date, timedelta
from decimal import Decimal
from functools import cached_property
from math import cos, radians
from pathlib import Path
from statistics import mean
from typing import Literal

from . import analyst_data, analyst_auth
from fastapi import Depends, APIRouter, HTTPException, Response
from fpdf import FPDF
from pydantic import AliasChoices, BaseModel, Field, model_validator
from .analyst_context import Business, PROFILES, station_rows

from . import area_engine, spatial, traffic
from .area_maps import competition_pages, heat_page
from .competition import competitor_evidence, distance_km
from .constants import canonical_province_name
from .owner_proposal import HeatmapSnapshot

router = APIRouter()
HERE = Path(__file__).parent
DATA = HERE.parent / "data"
NAVY = (12, 37, 60)
TEAL = (0, 112, 107)
MINT = (92, 227, 198)
PALE = (232, 244, 243)
WHITE = (255, 255, 255)
GREY = (76, 99, 116)
GOLD = (248, 177, 72)
META = "tce_ev_meta_mall"


class Pin(BaseModel):
    brief_pdf: bool = False
    archive_project: int | None = Field(None, gt=0)
    lat: float = Field(ge=-90, le=90, allow_inf_nan=False)
    lon: float = Field(ge=-180, le=180, allow_inf_nan=False)
    province: str = Field(max_length=80)
    site: str = Field(default="", max_length=64)
    year: int = Field(default=2026, ge=2025, le=2050)
    scenario: str = Field(default="base", pattern="^(base|conservative|upside)$")
    mode: str = Field(default="urban", pattern="^(urban|community|district)$")

    visits: Decimal | None = Field(default=None, ge=0, le=4000, decimal_places=2)
    visits_low: Decimal | None = Field(default=None, ge=0, le=5000, decimal_places=2)
    visits_best: Decimal | None = Field(default=None, ge=0, le=5000, decimal_places=2)
    business: Business = "general"
    site_address: str = Field(default="", max_length=120)
    demand_note: str = Field(default="", max_length=155)
    invest_capex: Decimal | None = Field(default=None, gt=0, le=10**9, decimal_places=2)
    invest_growth: Decimal = Field(default=Decimal(10), ge=0, le=100, decimal_places=2)
    invest_case: Literal["low", "base", "best"] = "base"
    invest_land: Literal["none", "rent", "share"] = "none"
    invest_kw: int | None = Field(default=None, ge=10, le=1000)
    invest_units: int | None = Field(default=None, ge=1, le=12)
    invest_ports: int | None = Field(default=None, ge=1, le=2)

    @model_validator(mode="after")
    def ordered_visits(self):
        if self.visits_low is not None or self.visits_best is not None:
            if self.visits is None or not (self.visits_low or 0) <= self.visits <= (
                self.visits_best if self.visits_best is not None else 5000
            ):
                raise ValueError("ระบุ Base และเรียง Low ≤ Base ≤ Best")
        return self
    sale: Decimal = Field(default=Decimal("7.90"), gt=0, le=100, decimal_places=2)
    energy_cost: Decimal = Field(default=Decimal(3), ge=0, le=100, decimal_places=2)
    fee: Decimal = Field(default=Decimal(5), ge=0, le=100, decimal_places=2)
    share: Decimal = Field(
        default=Decimal("0.20"),
        ge=0,
        le=100,
        decimal_places=4,
        validation_alias=AliasChoices("rate", "share"),
    )
    rent: Decimal = Field(default=Decimal(1500), ge=0, le=1000000, decimal_places=2)
    payment: Literal["share", "rent"] = "share"
    annual_cost: Decimal = Field(
        default=Decimal(0), ge=0, le=100000000, decimal_places=2
    )
    session_kwh: Decimal = Field(default=Decimal(32), ge=1, le=200, decimal_places=2)

    heatmap: HeatmapSnapshot | None = None
    competition_map: str | None = Field(default=None, max_length=3800000)

    def nearby(self, records, radius=3):
        result = []
        for row in records:
            # Some directory entries have no confirmed coordinates yet.
            try:
                lat, lon = float(row.get("lat")), float(row.get("lon"))
            except (TypeError, ValueError):
                continue
            if not (-90 <= lat <= 90 and -180 <= lon <= 180):
                continue
            km = distance_km(self.lat, self.lon, lat, lon)
            if km <= radius:
                result.append((km, row))
        return sorted(result, key=lambda pair: pair[0])


class Report(FPDF):
    footer_text = "TCE     /     สำหรับใช้ภายใน     •     ประเมินทำเลเบื้องต้น"
    heading = "TH-EVI    /    AREA ANALYSIS"

    def __init__(self, pin):
        super().__init__()
        self.set_auto_page_break(False)
        self.set_text_shaping(True)
        for style, suffix in [("", "Regular"), ("B", "Bold")]:
            self.add_font("Sarabun", style, HERE / "fonts" / f"Sarabun-{suffix}.ttf")
        self.pin = pin
        self.region = canonical_province_name(pin.province)
        self.coords = f"{pin.lat:.6f}, {pin.lon:.6f}"
        self.cm = self.region == "เชียงใหม่"
        self.road = traffic.road_context(pin.lat, pin.lon) if self.cm else {}
        self.pois = pin.nearby(spatial.load_pois_for_province(pin.province))
        stations = pin.nearby(
            spatial.load_competitors_for_province(pin.province, False),
            radius=5 if pin.competition_map else 3,
        )
        self.meta = self.cm and any(
            d <= 0.025 and r["station_id"] == META for d, r in stations
        )
        self.name = " ".join(pin.site.split()) or (
            "Meta Mall" if self.meta else self.region
        )
        self.rivals = [
            (d, r)
            for d, r in stations
            if not (self.meta and r["station_id"] == META)
            and competitor_evidence(r)["direct_dc_eligible"]
        ]
        self.dc = [(d, r) for d, r in self.rivals if d <= 3]
        self.set_title(f"TH-EVI | {self.name} | Area Analysis")

    def box(self, x, y, w, h, color):
        self.set_fill_color(*color)
        self.rect(x, y, w, h, "F")

    def label(self, x, y, value, size=12, color=NAVY, bold=False, width=175, align="L"):
        self.set_font("Sarabun", "B" if bold else "", size)
        self.set_text_color(*color)
        value = str(value)
        while self.get_string_width(value) > width - 2 and size > 9:
            size -= 1
            self.set_font_size(size)
        if self.get_string_width(value) > width - 2:
            while value and self.get_string_width(value + "…") > width - 2:
                value = value[:-1]
            value += "…"
        self.set_xy(x, y)
        self.cell(width, size * 0.46, value, align=align)

    def paragraph(self, y, text, color=NAVY):
        self.set_xy(17, y)
        self.set_font("Sarabun", "", 13)
        self.set_text_color(*color)
        self.multi_cell(176, 7.6, text, wrapmode="CHAR", align="L")

    def start(self, topic, title):
        self.add_page()
        self.box(0, 0, 210, 2, TEAL)
        self.image(HERE / "static/tce-logo.png", 17, 9, 20)
        self.label(42, 13, self.heading, 10, GREY, True)
        self.label(121, 13, topic, 10, TEAL, True, 72, "R")
        self.box(17, 26, 176, 0.35, (192, 211, 214))
        self.label(17, 32, title, 25, NAVY, True)
        self.label(
            17, 48, f"{self.name}   /   {self.region}    •    {self.coords}", 10, GREY
        )

    def footer(self):
        self.box(17, 278, 176, 0.35, (173, 199, 203))
        color = WHITE if self.page_no() == 1 and not self.pin.brief_pdf else GREY
        self.label(17, 282, self.footer_text, 10, color)
        self.label(
            155, 282, f"TH-EVI     /     {self.page_no():02}", 10, color, True, 38, "R"
        )

    def note(self, title, line1, line2):
        self.box(17, 231, 176, 38, PALE)
        self.box(17, 231, 1.3, 38, TEAL)
        self.label(22, 235, title, 14, TEAL, True, 166)
        self.label(22, 246, line1, 12, NAVY, False, 166)
        self.label(22, 255, line2, 12, NAVY, False, 166)

    def table(self, y, widths, headers, rows, height=13):
        for i, row in enumerate([headers, *rows]):
            self.box(17, y, 176, height, NAVY if not i else (WHITE if i % 2 else PALE))
            x = 17
            for w, item in zip(widths, row):
                self.label(
                    x + 2,
                    y + (height - 5) / 2,
                    item,
                    11,
                    WHITE if not i else NAVY,
                    not i,
                    w - 4,
                    "L" if x == 17 else "R",
                )
                x += w
            y += height

    def cover(self):
        self.add_page()
        self.box(0, 0, 210, 297, NAVY)
        self.box(17, 15, 32, 21, WHITE)
        self.image(HERE / "static/tce-logo.png", 20, 17, 26)
        self.label(92, 21, "TH-EVI    /    SITE INTELLIGENCE", 11, MINT, True, 101, "R")
        self.label(17, 52, "AREA ANALYSIS", 17, MINT, True)
        self.label(17, 66, self.name, 42, WHITE, True)
        self.label(
            17, 92, f"ศักยภาพทำเลสถานีชาร์จรถยนต์ไฟฟ้า    /    {self.region}", 16, WHITE
        )
        self.label(17, 106, self.coords, 11, MINT)
        if self.pin.heatmap:
            self.image(
                self.pin.heatmap.image_stream(), 0, 120, 210, 93, keep_aspect_ratio=True
            )
        else:
            self.label(17, 150, "TH-EVI    /    SITE ANALYSIS", 22, MINT, True)
        self.box(17, 215, 176, 44, TEAL)
        for i, (number, title) in enumerate(
            [
                (len(self.dc), "สถานี DC ใน 3 กม."),
                (len(self.pois), "สถานที่อ้างอิง"),
                (self.pin.year, "ปีแบบจำลอง ค.ศ."),
            ]
        ):
            self.label(22 + i * 58, 220, number, 24, WHITE, True, 49)
            self.label(22 + i * 58, 238, title, 11, WHITE, False, 51)
        self.label(
            17,
            264,
            f"จัดทำ {date.today():%d.%m.%Y}     /     {self.pin.scenario.upper()}     /     {self.pin.mode.upper()}",
            10,
            MINT,
        )

    def site_pages(self):
        if self.pin.heatmap:
            heat_page(self)
            competition_pages(self)
        self.start("SITE   /   CATCHMENT", "สถานที่และการเข้าถึง")
        self.label(17, 61, "สถานที่อ้างอิงใกล้ที่สุด", 16, TEAL, True)
        self.table(
            73,
            [94, 52, 30],
            ["สถานที่", "หลักฐานพิกัด", "กม."],
            [
                (
                    r["name"],
                    "ตรวจกรอบ OSM"
                    if r.get("verification_status") == "osm_bounds_checked"
                    else "ประมาณ"
                    if area_engine.poi_coordinate_basis(r) == "estimated"
                    else "รอตรวจ",
                    f"{d:.2f}",
                )
                for d, r in self.pois[:5]
            ]
            or [("ยังไม่มีรายการในรัศมีนี้", "—", "—")],
        )
        self.label(17, 158, "การจราจรและทางเข้า", 16, TEAL, True)
        if (
            self.road.get("status") == "section_match"
            and self.road["road_distance_m"] <= traffic.PIN_RADIUS_M
        ):
            c = self.road["counter"]
            self.paragraph(
                171,
                f"ทางหลวง {self.road['route']} จุดสำรวจ กม. {c['km']} ห่างตามแนวถนน {self.road['along_km']:.2f} กม."
                f" พบรถทุกประเภท {c['aadt']:,} คันต่อวัน รวมรถยนต์นั่ง {c['passenger_aadt']:,} คันต่อวัน ตามข้อมูลกรมทางหลวง ปี 2568",
            )
        else:
            self.paragraph(
                171,
                "ยังไม่มีจุดนับรถที่ผ่านเกณฑ์สำหรับหมุดนี้ ควรสำรวจรถยนต์นั่งแยกทิศทางในวันทำงานและวันหยุด บันทึกรถที่เลี้ยวเข้าพื้นที่ได้จริง",
            )
        self.note(
            "ตรวจทางเข้าก่อนประเมินจำนวนลูกค้า",
            "ปริมาณรถบนช่วงถนนอาจแตกต่างจากปริมาณรถหน้าทำเล",
            "ตรวจจุดกลับรถ ความชัดเจนของป้าย และระยะเดินจากช่องชาร์จถึงจุดหมาย",
        )
        if self.pin.heatmap:
            return
        self.start("03   /   COMPETITION", "สถานี DC ในรัศมี 3 กิโลเมตร")
        self.label(
            17,
            62,
            f"พบ {len(self.dc)} สถานีในรัศมี 3 กม.   •   แสดงสูงสุด 8 แห่งที่ใกล้ที่สุด",
            14,
            TEAL,
            True,
        )
        rows = []
        for i, (d, r) in enumerate(self.dc[:8], 1):
            info = competitor_evidence(r)
            rows.append(
                (
                    f"{i}   {r['name']}",
                    f"{d:.2f}",
                    int(info["guns"] or 0) or "รอตรวจ",
                    int(info["max_kw"] or 0) or "รอตรวจ",
                )
            )
        self.table(
            78,
            [97, 23, 22, 34],
            ["ชื่อสถานี", "กม.", "หัว", "สูงสุด kW"],
            rows or [("ยังไม่มีรายการเข้าเกณฑ์", "—", "—", "—")],
            14,
        )
        self.paragraph(
            209,
            "ระยะทางขับจริงขึ้นกับจุดกลับรถและทางเข้า กำลังจ่ายพร้อมกันอาจต่ำกว่ากำลังสูงสุดในรายการ",
            GREY,
        )
        self.note(
            "เกณฑ์การคัดเลือก",
            "ใช้สถานี DC ที่ผ่านเกณฑ์การเข้าถึงของ TH-EVI และวัดระยะจากหมุดที่เลือก",
            "ยืนยันเวลาเปิด ราคา และจำนวนหัวที่ใช้งานได้พร้อมกันก่อนสรุปกำลังให้บริการ",
        )

    def operations(self):
        counts = json.loads((DATA / "meta_mall_market_counts.json").read_text())
        ops = json.loads((DATA / "meta_mall_operations_20261217.json").read_text())
        dates = [str(date(2026, 11, 13) + timedelta(days=i)) for i in range(35)]
        series = [counts[k] for k in dates]
        for key, a, b in (("train", 0, 21), ("holdout", 21, 35)):
            sample = ops[key]
            if (sample["start"], sample["end"], sample["orders"]) != (
                dates[a],
                dates[b - 1],
                sum(series[a:b]),
            ):
                raise ValueError("ChargeX snapshot mismatch")
        self.start("04   /   OPERATIONS", "Meta Mall   /   การใช้งานจริง 35 วัน")
        self.box(17, 61, 176, 39, NAVY)
        for i, (value, title) in enumerate(
            [
                (f"{sum(series):,}", "ครั้งทั้งหมด"),
                (f"{mean(series):.2f}", "ครั้งต่อวัน"),
                (f"{mean(series[21:]):.2f}", "ครั้งต่อวันในช่วงทดสอบ"),
            ]
        ):
            self.label(21 + i * 57, 65, value, 23, MINT, True, 52)
            self.label(21 + i * 57, 81, title, 11, WHITE, False, 55)
        self.label(
            17, 109, "จำนวนครั้งชาร์จรายวัน   /   13 พ.ย. – 17 ธ.ค. 2569", 13, NAVY, True
        )
        for tick in range(0, 101, 25):
            y = 193 - 0.68 * tick
            self.label(16, y - 2, tick, 9, GREY, False, 11, "R")
            self.box(30, y, 162, 0.25, (185, 207, 210))
        for i, value in enumerate(series):
            self.box(
                31 + i * 4.6,
                193 - 0.68 * value,
                3.5,
                0.68 * value,
                TEAL if i >= 21 else (105, 145, 175),
            )
        for i, label in enumerate(
            ["13 พ.ย.", "20 พ.ย.", "27 พ.ย.", "4 ธ.ค.", "11 ธ.ค."]
        ):
            self.label(30 + 32 * i, 195, label, 10, GREY, False, 28)
        self.label(17, 210, "สีฟ้า   ช่วงปรับแบบจำลอง 21 วัน", 11, GREY, True, 85)
        self.label(103, 210, "สีเขียว   ช่วงทดสอบ 14 วัน", 11, TEAL, True, 87)
        self.note(
            "ยอดลดลงในสัปดาห์สุดท้าย",
            f"4–10 ธ.ค. รวม {sum(series[21:28])} ครั้ง    /    11–17 ธ.ค. รวม {sum(series[28:])} ครั้ง",
            "ตรวจชั่วโมงเปิดบริการและเหตุขัดข้องก่อนสรุปสาเหตุที่ยอดเปลี่ยน",
        )
        from math import exp, log, sqrt

        from .demand_calibration import COEFFICIENTS, TRAIN, VENUES, by_venue

        power, base, *_ = TRAIN[META]
        old = by_venue(base, power, VENUES[META][0])
        a, b = COEFFICIENTS
        trial = round(sqrt(base * exp(a + b * log(power / 120)) * mean(series[:21])), 2)
        self.start("05   /   VALIDATION", "ความแม่นยำของแบบจำลอง")
        for i, (name, v, color) in enumerate(
            [
                ("ยอดจริง", mean(series[21:]), TEAL),
                ("แบบเดิม", old, GREY),
                ("แบบทดลอง", trial, NAVY),
            ]
        ):
            y = 76 + 19 * i
            self.label(17, y, name, 12, NAVY, True, 35)
            self.box(52, y, 110, 7, PALE)
            self.box(52, y, 110 * v / max(old, trial, mean(series[21:])), 7, color)
            self.label(163, y, f"{v:.2f}", 12, color, True, 30, "R")
        self.label(17, 60, "จำนวนครั้งต่อวัน   /   4–17 ธันวาคม 2569", 13, TEAL, True)
        self.label(
            17, 139, "ความคลาดเคลื่อนเฉลี่ยรายวัน (MAE)   •   ยิ่งต่ำยิ่งดี", 13, TEAL, True
        )
        rows = []
        for label, values in [
            ("4–10 ธ.ค.", series[21:28]),
            ("11–17 ธ.ค.", series[28:]),
            ("รวม 14 วัน", series[21:]),
        ]:
            rows.append(
                (
                    label,
                    f"{mean(values):.2f}",
                    *[f"{mean(abs(v - x) for x in values):.2f}" for v in (old, trial)],
                )
            )
        self.table(
            152, [46, 44, 42, 44], ["ช่วงเวลา", "จริง/วัน", "เดิม MAE", "ทดลอง MAE"], rows
        )
        self.note(
            "ใช้ตรวจความแม่นยำเฉพาะสถานีนี้",
            "แบบทดลองมีความคลาดเคลื่อนรวมต่ำกว่า แต่แบบเดิมทำได้ดีกว่าในสัปดาห์สุดท้าย",
            "ทดสอบข้ามสถานีก่อนนำค่าไปใช้ประมาณการทำเลใหม่",
        )
        self.start("06   /   ENERGY", "ขอบเขตข้อมูลพลังงาน")
        self.table(
            65,
            [49, 39, 44, 44],
            ["ช่วง", "ครั้งทั้งหมด", "มีพลังงาน", "kWh ที่พบ"],
            [
                (
                    label,
                    r["orders"],
                    r["energy_sample_orders"],
                    f"{r['energy_sample_kwh']:,.2f}",
                )
                for label, r in [
                    ("ปรับแบบจำลอง", ops["train"]),
                    ("ทดสอบ", ops["holdout"]),
                ]
            ],
        )
        self.label(17, 125, "สัดส่วนรายการที่มีข้อมูลพลังงาน", 16, TEAL, True)
        for i, r in enumerate((ops["train"], ops["holdout"])):
            ratio = r["energy_sample_orders"] / r["orders"]
            y = 150 + i * 25
            self.label(17, y, ["ช่วงปรับค่า", "ช่วงทดสอบ"][i], 12, width=34)
            self.box(52, y, 110, 8, PALE)
            self.box(52, y, 110 * ratio, 8, TEAL)
            self.label(163, y, f"{ratio:.1%}", 12, TEAL, True, 30, "R")
        self.paragraph(
            199,
            f"ช่วงทดสอบมี {ops['holdout']['unknown_customer_orders']} รายการที่ระบบระบุตัวลูกค้าไม่ได้ ยอดพลังงานในตารางจึงครอบคลุมเพียงบางส่วนของการชาร์จจริง",
        )
        self.note(
            "ก่อนประเมินรายได้",
            "กระทบยอดพลังงานจากเครื่องกับรายการชาร์จทั้งหมดและตรวจราคาขายตามช่วงเวลา",
            "วันที่เกิน 17 ธ.ค. 2569 อยู่นอกช่วงข้อมูลของรายงานนี้",
        )

    @cached_property
    def local_stations(self):
        return station_rows(self)

    @cached_property
    def proposal(self):
        from .area_returns import compare

        if self.pin.visits is not None:
            return compare(self.pin)
        return self.system_proposal

    @cached_property
    def system_proposal(self):
        from .analyst_forecast import estimate
        from .area_returns import compare

        pin = self.pin.model_copy(update=dict(visits=None, visits_low=None, visits_best=None))

        reference = None
        if self.meta:
            sample = json.loads(
                (DATA / "meta_mall_operations_20261217.json").read_text()
            )["holdout"]
            reference = round(Decimal(sample["orders"]) / sample["days"], 2)
            return compare(pin, reference)
        values, basis, confidence = estimate(self)
        if values:
            pin = pin.model_copy(update=dict(visits_low=values[0], visits=values[1], visits_best=values[2]))
        plan = compare(pin)
        plan.confidence = confidence
        if values:
            plan.basis = (f"TH-EVI • {basis}\nLow {values[0]} • Base {values[1]} • Best {values[2]} "
                          "• จำกัดตามกำลังบริการ คิด 365 วัน ÷ 12 เดือน")
        else:
            plan.basis = basis + " • " + plan.basis
        return plan

    @cached_property
    def nearby_dc(self):
        rows = []
        for km, station in self.rivals:
            info = competitor_evidence(station)
            name = station.get("name") or "สถานี DC"
            network = info["network"]
            if network != "unknown" and network.lower() not in name.lower():
                name = f"{network} · {name}"
            rows.append((km, station, name, info))
        return rows

    @cached_property
    def brief_values(self):
        from .analyst_forecast import screen
        return screen(self)

    def market_context(self):
        kind, audience, action = PROFILES[self.pin.business]
        self.start("SITE PROFILE", "กลุ่มลูกค้าและสถานีรอบทำเล")
        self.label(17, 59, kind, 16, TEAL, True)
        self.paragraph(72, "กลุ่มเป้าหมายคือ" + audience + "\n" + action)
        self.label(17, 114, "สถานีใกล้ที่สุดในรัศมี 5 กม. ตามระยะทางตรง", 14, TEAL, True)
        rows = []
        for km, _, name, info, status in self.local_stations[:5]:
            rows.append((name, f"{km:.2f}", f"{info['max_kw']:g}" if info["max_kw"] else "—",
                         f"{info['guns']:g}" if info["guns"] else "—", status))
        self.table(128, [70, 21, 26, 20, 39], ["สถานี", "กม.", "kW สูงสุด", "หัว", "ประเภท"],
                   rows or [("ยังไม่มีข้อมูลสถานีในรัศมีนี้", "—", "—", "—", "—")])
        if self.pin.site_address:
            self.label(17, 209, self.pin.site_address, 12)
        self.note("ขอบเขตข้อมูล", "รายการรอยืนยันใช้ประกอบการสำรวจเท่านั้น ขีดหมายถึงไม่มีข้อมูล",
                  "แผนที่คู่แข่ง DC แสดงเฉพาะสถานีที่เข้าเกณฑ์ของระบบ")

    def selected_terms(self):
        plan = self.proposal
        self.start("PROJECT TERMS", "แบบสถานีที่ใช้ในข้อเสนอเจ้าของพื้นที่")
        self.label(17, 63, plan.description, 17, TEAL, True)
        self.paragraph(82, plan.reason)
        plan.income_table(self, 116)
        self.paragraph(185, plan.basis)
        if self.pin.demand_note:
            self.paragraph(204, self.pin.demand_note)
        self.note(
            "ต้นทุนพื้นที่ที่หักในผลตอบแทน",
            plan.terms,
            "รายรับเจ้าของพื้นที่เป็นค่าเฉลี่ยต่อเดือนจากยอดรายปี ก่อนภาษี • อัตราเพื่อหารือ",
        )

    def render(self):
        p = self.pin
        if bool(p.heatmap) != bool(p.competition_map) or (
            p.heatmap and p.heatmap.year != p.year
        ):
            raise ValueError("Map metadata mismatch")
        self.resolution = float(p.heatmap.resolution_km) if p.heatmap else 0.5
        if self.resolution not in (0.25, 0.5, 1, 2):
            raise ValueError("Unsupported grid")
        surface = area_engine.generate_area_surface(
            p.province, p.year, p.scenario, self.resolution, p.mode
        )
        cell = area_engine.analyze_area_cell(
            p.lat, p.lon, p.province, p.year, p.scenario, p.mode, self.resolution
        )
        if cell["eligibility_status"] == "outside_support":
            raise ValueError("Outside map coverage")
        if p.brief_pdf:
            if not self.cm or not p.heatmap or not p.site.strip():
                raise ValueError("Chiang Mai brief requires a named site and maps")
            from .area_brief import render
            return render(self)
        self.cells = [
            r
            for r in surface["points"]
            if abs(r["lat"] - p.lat) * 111.2 <= 3.65
            and abs(r["lon"] - p.lon) * 111.2 * cos(radians(p.lat)) <= 4.4
        ]
        self.cover()
        from .area_returns import add_brief

        add_brief(self, cell)
        self.selected_terms()
        self.market_context()
        self.site_pages()
        if self.meta:
            self.operations()
        self.start("EVIDENCE", "ขอบเขตการใช้และแหล่งข้อมูล")
        self.label(17, 64, "ใช้คัดกรองพื้นที่และวางแผนสำรวจ", 17, TEAL, True)
        self.paragraph(
            79,
            "แผนที่แสดงความต้องการเชิงเปรียบเทียบ ใช้เปรียบเทียบตำแหน่งภายในภาพ การคาดการณ์ยอดชาร์จและรายได้ต้องตรวจข้อมูลการเดินทาง การเข้าถึง และการใช้งานจริงเพิ่มเติม",
        )
        self.table(
            112,
            [72, 104],
            ["รายการ", "ข้อมูลที่ใช้"],
            [
                ("ปี / ฉากทัศน์ / รูปแบบ", f"{p.year}   /   {p.scenario}   /   {p.mode}"),
                ("สถานที่และคู่แข่ง", "TH-EVI • ฐานข้อมูลอ้างอิงรายจังหวัด"),
                ("แผนที่", "© OpenStreetMap contributors • TH-EVI"),
                (
                    "ถนน",
                    "กรมทางหลวง 2568 • แนวถนนเท่าที่มี"
                    if self.cm
                    else "รอตรวจข้อมูลเฉพาะพื้นที่",
                ),
                (
                    "ประวัติการชาร์จ",
                    "ChargeX • Meta Mall • 13 พ.ย. – 17 ธ.ค. 2569"
                    if self.meta
                    else "ไม่มีชุดยอดจริงที่ผูกกับหมุดนี้",
                ),
            ],
        )
        self.label(17, 202, "เปิดตำแหน่งที่เลือกใน Google Maps", 12, TEAL, True)
        self.link(
            17,
            201,
            86,
            9,
            f"https://www.google.com/maps/search/?api=1&query={p.lat},{p.lon}",
        )
        self.label(17, 213, "openstreetmap.org/copyright", 10, GREY)
        self.link(17, 212, 70, 8, "https://www.openstreetmap.org/copyright")
        self.note(
            "งานสำรวจลำดับถัดไป",
            "บันทึกจำนวนรถแยกตามทิศทางและช่วงเวลา สำรวจการใช้ช่องจอดในวันทำงานและวันหยุด",
            "ยืนยันกำลังไฟและเงื่อนไขการใช้พื้นที่ก่อนจัดทำข้อเสนอเจ้าของโครงการ",
        )
        return bytes(self.output())



_preview_lock = Lock()


def preview_bundle(pdf):
    """Rasterize the exact download bytes. PDFium is not thread safe."""
    from base64 import b64encode
    from io import BytesIO
    import pypdfium2 as pdfium

    pages = []
    with _preview_lock, pdfium.PdfDocument(pdf) as doc:
        if len(doc) != 4:
            raise ValueError("Unexpected brief length")
        for page in doc:
            try:
                bitmap = page.render(scale=1.8)
                try:
                    with BytesIO() as stream:
                        bitmap.to_pil().convert("RGB").save(stream, "JPEG", quality=86)
                        pages.append(b64encode(stream.getvalue()).decode("ascii"))
                finally:
                    bitmap.close()
            finally:
                page.close()
    return {"pdf": b64encode(pdf).decode("ascii"), "pages": pages}


@router.post("/api/area-analysis.pdf")
def download(pin: Pin, user=Depends(analyst_auth.reports), preview: bool = False):
    if not spatial._slug_for_province(pin.province):
        raise HTTPException(422, "ไม่พบจังหวัดที่เลือก")
    try:
        report = Report(pin)
        pdf = report.render()
    except ValueError as error:
        raise HTTPException(422, "ข้อมูลแผนที่ไม่เพียงพอสำหรับหมุดนี้") from error
    if preview and pin.brief_pdf:
        from fastapi.responses import JSONResponse
        bundle = preview_bundle(pdf)
        bundle["version"] = analyst_data.record(user, pin, "brief", pdf, report)
        return JSONResponse(bundle, headers={"Cache-Control": "no-store"})
    analyst_data.record(user, pin, "brief" if pin.brief_pdf else "area", pdf, report)
    return Response(
        pdf,
        media_type="application/pdf",
        headers={
            "Content-Disposition": f'attachment; filename="TH-EVI-{pin.lat:.5f}-{pin.lon:.5f}.pdf"',
            "Cache-Control": "no-store",
        },
    )
