"""Compose the original orthographic models for a variable-size charging site.

The artwork is illustrative. Power bands choose a visual preset only. They
do not size electrical equipment or assert a compliant installation.
"""
from dataclasses import dataclass
from functools import lru_cache
from io import BytesIO
from pathlib import Path
from typing import Literal

from PIL import Image

ASSETS = Path(__file__).parent / "static" / "station"
Mount = Literal["single", "pair", "ground"]
MOUNTS = {
    "single": "หม้อแปลงแบบแขวนเสาเดี่ยว",
    "pair": "หม้อแปลงบนคานเสาคู่",
    "ground": "หม้อแปลงแบบตั้งพื้นพร้อมเสารับไฟ",
}
# Projected displacement between adjacent parking spaces in render_station_parts.py.
DX, DY = 420, -58


@dataclass(frozen=True)
class Layout:
    cabinets: int
    bays_per_unit: int
    mount: Mount

    def __post_init__(self):
        if not (1 <= self.cabinets <= 12 and 1 <= self.bays_per_unit <= 12 and
                self.cabinets * self.bays_per_unit <= 24 and self.mount in MOUNTS):
            raise ValueError("Invalid station layout")

    @property
    def fire_count(self):
        return (self.cabinets + 1) // 2

    def parts(self):
        # A second bank keeps the hardware legible on the printed page.
        across = self.cabinets
        if self.cabinets * self.bays_per_unit > 12:
            across = self.fire_count
        yield self.mount, -515, 99
        for start in range(0, self.cabinets, across):
            count = min(across, self.cabinets - start)
            offset = 0 if not start else -1030
            for bay in reversed(range(count * self.bays_per_unit)):
                yield "bay", bay * DX, offset + bay * DY
            for idx in reversed(range(count)):
                pos = (idx + .5) * self.bays_per_unit - .5
                x, y = round(pos * DX), offset + round(pos * DY)
                yield "charger", x, y
                if (start + idx) % 2 == 0:
                    yield "fire", x + 166, y - 23


def layout_for(plan):
    power = plan.cabinets * plan.kw
    style = plan.mount
    if style == "auto":
        style = "single" if power <= 120 else "pair" if power <= 500 else "ground"
    return Layout(plan.cabinets, plan.bays_per_unit, style)


def illustration_info(plan):
    layout = layout_for(plan)
    label = MOUNTS[layout.mount]
    if plan.transformer_kva:
        label += f" ขนาด {plan.transformer_kva:,} kVA"
    return {
        "mount": layout.mount,
        "fire_cabinets": layout.fire_count,
        "transformer": label,
        # Do not present a visual preset as a confirmed equipment specification.
        "reported_transformer": (label if plan.mount != "auto" else
                                 f"หม้อแปลงขนาด {plan.transformer_kva:,} kVA" if plan.transformer_kva else ""),
        "url": f"/api/executive/station.png?cabinets={layout.cabinets}"
               f"&bays_per_unit={layout.bays_per_unit}&mount={layout.mount}",
    }


@lru_cache(maxsize=6)
def _part(name):
    # Crop unused film while retaining the component's common origin.
    with Image.open(ASSETS / f"{name}.png") as sprite:
        left, top, right, bottom = sprite.getbbox()
        return (sprite.crop((left, top, right, bottom)), left - sprite.width//2, top - sprite.height//2)


@lru_cache(maxsize=12)
def station_png(layout: Layout) -> bytes:
    """Bound output size before drawing, including the 24-space configuration."""
    items = []
    for name, x, y in layout.parts():
        sprite, ox, oy = _part(name)
        items.append((sprite, x+ox, y+oy))
    x0 = min(x for _, x, _ in items)
    y0 = min(y for _, _, y in items)
    width = max(x+s.width for s, x, _ in items) - x0
    height = max(y+s.height for s, _, y in items) - y0
    scale = min(1, 2048 / width, 1344 / height)
    image = Image.new("RGBA", (round(width*scale)+12, round(height*scale)+12))
    for sprite, x, y in items:
        if scale < 1:
            sprite = sprite.resize((round(sprite.width*scale), round(sprite.height*scale)),
                                   Image.Resampling.LANCZOS)
        image.alpha_composite(sprite, (6 + round((x-x0)*scale), 6 + round((y-y0)*scale)))
    png = BytesIO()
    image.save(png, "PNG")
    return png.getvalue()
