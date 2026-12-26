"""Embed the Planning snapshot and plot competitors on a separate Leaflet view."""

from math import cos, log, pi, radians, sin, tan

from PIL import Image

from .competition import competitor_evidence

NAVY = (12, 37, 60)
TEAL = (0, 112, 107)
WHITE = (255, 255, 255)
ORANGE = (228, 78, 28)


def heat_page(pdf, brief=False):
    snapshot = pdf.pin.heatmap
    image = snapshot.image_stream()
    layer = "ความต้องการในพื้นที่" if snapshot.layer == "demand" else "โอกาสหลังหักการแข่งขัน"
    pdf.start("02   /   HEATMAP" if brief else "01   /   HEATMAP", layer)
    with Image.open(image) as source:
        ratio = source.width / source.height
    image.seek(0)
    w = min(176, 143 * ratio)
    h = w / ratio
    pdf.label(
        17,
        57,
        f"ปี {snapshot.year}   •   กริด {snapshot.resolution_km:g} กม.   •   จุดสีน้ำเงินคือหมุดที่เลือก",
        11,
        TEAL,
        True,
    )
    pdf.image(image, 105 - w / 2, 66 + (143 - h) / 2, w, h)
    if brief:
        pdf.set_draw_color(*NAVY)
        pdf.set_line_width(.32)
        pdf.set_dash_pattern(1, .8)
        for km in (1, 3, 5):
            radius = km * w / 11.6
            pdf.circle(105, 137.5, radius)
            pdf.box(99 + radius, 135, 12, 5, WHITE)
            pdf.label(99 + radius, 135, f"{km} กม.", 9, NAVY, True, 12, "C")
        pdf.set_dash_pattern()
    for i, (color, text) in enumerate(
        [
            ("77bce5", "ต่ำกว่า 30%"),
            ("fff3bf", "30%"),
            ("ffd166", "45%"),
            ("f8961e", "60%"),
            ("ef476f", "75%"),
            ("b5179e", "90%"),
            ("7b2cbf", "100%"),
        ]
    ):
        pdf.box(17 + i * 25, 213, 24, 3, tuple(bytes.fromhex(color)))
        pdf.label(17 + i * 25, 218, text, 9, NAVY, False, 24, "C")
    pdf.note(
        "ระดับสีตามหน้าแผนที่ TH-EVI",
        "สีฟ้าแสดงเฉพาะพื้นที่ที่เปิดชั้นค่าต่ำ • พื้นที่ไม่มีสีอาจต่ำกว่าเกณฑ์หรือขาดข้อมูล",
        "เปอร์เซ็นต์แสดงความเข้มของชั้นข้อมูลที่เลือก • แผนที่ © OpenStreetMap contributors",
    )


def competition_pages(pdf):
    pin = pdf.pin
    base = pin.heatmap.model_copy(
        update={"png_base64": pin.competition_map}
    ).image_stream()
    with Image.open(base) as image:
        side = image.width
        if (
            side != image.height
            or abs(side - 11600 / (40075016.686 * cos(radians(pin.lat)) / 2**21)) > 2
        ):
            raise ValueError("Invalid competition map size")
    base.seek(0)
    center_x, center_y = 105, 145
    px = 170 / side
    scale = px * 2**21 / (40075.016686 * cos(radians(pin.lat)))

    def mercator(lat):
        return log(tan(pi / 4 + radians(lat) / 2))

    groups = [pdf.rivals[i : i + 12] for i in range(0, len(pdf.rivals), 12)] or [[]]
    for page, group in enumerate(groups):
        pdf.start("02   /   COMPETITION MAP", "สถานีคู่แข่งภายใน 5 กิโลเมตร")
        pdf.image(base, 20, 60, 170, 170)
        pdf.set_dash_pattern(1.2, 0.8)
        for km in (1, 3, 5):
            for color, width in [(WHITE, 0.9), (TEAL, 0.42)]:
                pdf.set_draw_color(*color)
                pdf.set_line_width(width)
                pdf.circle(center_x, center_y, km * scale)
        pdf.set_dash_pattern()

        def dot(x, y, r, color):
            pdf.set_draw_color(*WHITE)
            pdf.set_line_width(0.45)
            pdf.set_fill_color(*color)
            pdf.circle(x, y, r, "DF")

        dot(center_x, center_y, 2.65, ORANGE)
        used = [(center_x, center_y)]
        positions = []
        for i, (_, row) in enumerate(group, 1 + 12 * page):
            x = center_x + px * 2**21 * (float(row["lon"]) - pin.lon) / 360
            y = center_y + px * 2**21 * (
                mercator(pin.lat) - mercator(float(row["lat"]))
            ) / (2 * pi)
            for step in range(6):
                options = [
                    (x + step * 9 * cos(j * pi / 8), y + step * 9 * sin(j * pi / 8))
                    for j in range(16)
                ]
                place = next(
                    (
                        (a, b)
                        for a, b in options
                        if 25 < a < 185
                        and 65 < b < 225
                        and all((a - u) ** 2 + (b - v) ** 2 > 81 for u, v in used)
                    ),
                    None,
                )
                if place:
                    break
            a, b = place or (x, y)
            used.append((a, b))
            if place != (x, y):
                pdf.set_draw_color(*NAVY)
                pdf.set_line_width(0.45)
                pdf.line(x, y, a, b)
                dot(x, y, 1.25, NAVY)
            positions.append((a, b, i))
        for a, b, i in positions:
            dot(a, b, 3.7, NAVY)
            pdf.label(a - 4, b - 2.4, i, 10, WHITE, True, 8, "C")
        pdf.box(22, 62, 15, 8, WHITE)
        pdf.label(22, 63, "N ↑", 10, NAVY, True, 15, "C")
        pdf.box(22, 218, 22, 10, WHITE)
        pdf.label(23, 218, "1 km", 9, NAVY, True, 19)
        pdf.box(24, 225, scale, 0.65, NAVY)
        pdf.label(20, 232, "© OpenStreetMap contributors", 9, width=90)
        pdf.label(
            102,
            232,
            f"ชุด {page + 1}/{len(groups)}   •   ระยะเส้นตรง 1 / 3 / 5 กม.",
            10,
            TEAL,
            True,
            88,
            "R",
        )
        pdf.box(17, 243, 176, 25, (232, 244, 243))
        dot(24, 250, 2.4, ORANGE)
        pdf.label(29, 247, "ทำเลที่เลือก", 11, width=36)
        dot(73, 250, 2.4, NAVY)
        pdf.label(78, 247, "หมายเลขตรงกับตารางหน้าถัดไป", 11, width=108)
        pdf.label(21, 257, "เส้นชี้ระบุตำแหน่งจริงเมื่อหมุดอยู่ใกล้กัน • วงระยะวัดจากหมุดสีส้ม", 11)
        pdf.start("03   /   STATION INDEX", "สถานี DC แยกตามระยะจากทำเล")
        pdf.label(
            17,
            59,
            f"ภายใน 1 กม.   {sum(d <= 1 for d, _ in pdf.rivals)} แห่ง     /     3 กม.   {len(pdf.dc)} แห่ง     /     5 กม.   {len(pdf.rivals)} แห่ง",
            13,
            TEAL,
            True,
        )
        rows = []
        for i, (d, r) in enumerate(group, 1 + 12 * page):
            info = competitor_evidence(r)
            rows.append(
                (
                    f"{i}   {r['name']}",
                    f"{d:.2f}",
                    int(info["guns"] or 0) or "รอตรวจ",
                    int(info["max_kw"] or 0) or "รอตรวจ",
                )
            )
        pdf.table(
            74,
            [97, 23, 22, 34],
            ["สถานี", "กม.", "หัว", "สูงสุด kW"],
            rows or [("ไม่พบรายการเข้าเกณฑ์", "—", "—", "—")],
            11,
        )
        pdf.note(
            "การอ่านข้อมูลคู่แข่ง",
            "เรียงตามระยะเส้นตรง • ตรวจทางเข้าและจุดกลับรถเพื่อประเมินระยะทางขับจริง",
            "ควรตรวจเวลาเปิดให้บริการ ราคา และกำลังจ่ายพร้อมกันก่อนสรุปกำลังให้บริการ",
        )
