import base64
from io import BytesIO

import pytest
from docx import Document
from docx.shared import Cm
from PIL import Image

from th_evi import analyst_word as word


def image(color):
    stream = BytesIO()
    Image.new("RGB", (642, 642), color).save(stream, "PNG")
    return base64.b64encode(stream.getvalue()).decode()


@pytest.mark.parametrize("owner", [False, True])
@pytest.mark.parametrize("covered", [False, True])
def test_word_maps(monkeypatch, owner, covered):
    monkeypatch.setattr(word.spatial, "load_pois_for_province", lambda *args: [])
    monkeypatch.setattr(word.spatial, "load_competitors_for_province", lambda *args: [{"lat": "", "lon": ""}])
    monkeypatch.setattr(word.area_engine, "use_pilot", lambda *args: False)
    monkeypatch.setattr(word, "generate_province_heatmap", lambda *args, **kwargs: {
        "lat_step_deg": .005, "lon_step_deg": .005,
        "points": [{"lat": 18.9, "lon": 98.95}] if covered else [],
    })
    pin = word.WordPin(lat=18.9, lon=98.95, province="Chiang Mai", site="Mae Rim",
                       year=2026, visits=27, competition_map=image("gray"),
                       heatmap=dict(layer="demand", resolution_km=.5, year=2026, png_base64=image("red")))
    doc = Document(BytesIO(word.build(pin, owner)))
    shapes = doc.inline_shapes
    assert "จุดน้ำเงิน" not in doc.element.xml
    if not owner:
        assert "ยังไม่มีข้อมูลพิกัดคู่แข่ง DC" in doc.element.xml
    assert len(shapes) == 1 + covered + owner
    if covered:
        for item in (shapes[0], shapes[1]):
            assert item.width == item.height == Cm(8.2)
    else:
        explicit = pin.model_copy(update={"location_only": True, "heatmap": None})
        assert len(Document(BytesIO(word.build(explicit, owner))).inline_shapes) == 1 + owner
