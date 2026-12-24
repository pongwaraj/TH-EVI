"""Revise the retained Krudam A4 Word template using an evaluated API result."""
import argparse
import json
from pathlib import Path

from docx import Document
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Pt


def replace(paragraph, text):
    if paragraph.runs:
        paragraph.runs[0].text = text
        for run in paragraph.runs[1:]:
            run.text = ""
    else:
        paragraph.add_run(text)


def hyperlink(paragraph, text, url):
    link = OxmlElement("w:hyperlink")
    link.set(qn("r:id"), paragraph.part.relate_to(
        url, "http://schemas.openxmlformats.org/officeDocument/2006/relationships/hyperlink", is_external=True))
    run = OxmlElement("w:r")
    props = OxmlElement("w:rPr")
    fonts = OxmlElement("w:rFonts")
    for kind in ("ascii", "hAnsi", "cs"):
        fonts.set(qn("w:" + kind), "TH Sarabun New")
    props.append(fonts)
    for kind in ("sz", "szCs"):
        size = OxmlElement("w:" + kind)
        size.set(qn("w:val"), "30")
        props.append(size)
    run.append(props)
    content = OxmlElement("w:t")
    content.text = text
    run.append(content)
    link.append(run)
    paragraph._p.append(link)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--result", default="outputs/krudam_cm/two_reference_result.json")
    parser.add_argument("--template", default="outputs/krudam_cm/TCE_Krudam_Airport_A4.docx")
    parser.add_argument("--output", default="outputs/krudam_cm/TCE_Krudam_Two_Reference_Area_Analysis_A4.docx")
    args = parser.parse_args()
    data = json.loads(Path(args.result).read_text(encoding="utf-8"))
    result = data["result"]
    fit = result["reference_calibration"]
    cases = result["scenarios"]
    base = cases[1]["estimated_charging_visits_per_day"]
    doc = Document(args.template)
    for p in doc.paragraphs:
        text = p.text
        if text.startswith("กรณีฐานประมาณ"):
            replace(p, f"กรณีฐาน {base:.1f} คันต่อวัน เมื่อเปิดรับบุคคลทั่วไปตลอด 24 ชั่วโมง กลุ่มลูกค้าคือสมาชิกที่จอดรถระหว่างฝึกซ้อมและผู้ขับรถในย่านคูเมือง–สวนดอก ปรับเทียบด้วย Meta Mall และ Super EV Hub ศูนย์วัฒนธรรม")
        elif text.startswith("สีเหลืองถึง"):
            replace(p, "สีเหลืองถึงม่วงแดงแสดงความต้องการสัมพัทธ์ในชั้นข้อมูลเดิม กริดค่ายอยู่ลำดับ 110 จาก 318 กริด ขนาด 500 เมตร จุดม่วงแสดงสถานีชาร์จ แผนที่นี้ไม่ใช่ยอดรถเข้าค่ายหลังปรับเทียบ")
        elif text.startswith("เทียบฐาน Meta Mall"):
            replace(p, "ทดสอบการให้บริการพร้อมกัน 4 ช่อง เปิด 24 ชั่วโมง ความพร้อม 97% กรณีต่ำและสูงต่างจากฐาน 25%")
        elif text.startswith("สนามบินเชียงใหม่เพิ่ม"):
            replace(p, "ผลจากการใช้ข้อมูลสถานีอ้างอิงสองแห่ง")
        elif text.startswith("กรณีฐานเพิ่มจาก"):
            replace(p, f"ฐานเดิม 22.0 คันต่อวัน ปรับเป็น {base:.1f} คันต่อวัน แบบจำลองให้น้ำหนักการดึงดูดของศูนย์วัฒนธรรมเพิ่มขึ้น จึงจัดสรรรถให้สถานีใหม่ใกล้เคียงลดลง ยอด 130 คันของคู่แข่งไม่ได้ถ่ายโอนเป็นยอดของค่ายโดยตรง")
        elif text.startswith("ใช้สัดส่วน BEV"):
            replace(p, "ผลเป็นกรอบวางแผนจากข้อมูลอ้างอิงสองแห่ง ยังไม่มีผลทดสอบยอดรถเข้าชาร์จจริงที่ค่าย ดูรายละเอียดการปรับเทียบและแหล่งข้อมูลหน้าถัดไป")
    for table in doc.tables:
        if len(table.rows) == 4 and table.cell(0, 0).text == "กรณี":
            for i, case in enumerate(cases, 1):
                count = case["estimated_charging_visits_per_day"]
                values = [case["name"].title() + " Case", f"{count:.1f} คัน", f"{count*30:.0f} kWh", f"{count*30:.0f} คัน"]
                for cell, value in zip(table.rows[i].cells, values):
                    replace(cell.paragraphs[0], value)
    doc.add_page_break()

    def para(text, heading=False):
        p = doc.add_paragraph()
        p.paragraph_format.space_after = Pt(5)
        p.paragraph_format.line_spacing = Pt(21 if heading else 20)
        p.paragraph_format.keep_with_next = heading
        run = p.add_run(text)
        run.font.name = "TH Sarabun New"
        run.font.size = Pt(19 if heading else 16)
        run.bold = heading
        fonts = run._r.get_or_add_rPr().rFonts
        fonts.set(qn("w:cs"), "TH Sarabun New")
        return p

    para("รายละเอียดการปรับเทียบและข้อมูลอ้างอิง", True)
    para("Meta Mall ใช้พลังงานชาร์จที่บันทึกจริงเดือนกรกฎาคม–กันยายน 2569 รวม 86,285.97 kWh ใน 92 วัน เฉลี่ย 937.89 kWh ต่อวัน ส่วนการทดสอบแยกช่วงเวลาที่มีอยู่เป็นของ Meta Mall เพียงสถานีเดียว")
    para("Super EV Hub ศูนย์วัฒนธรรม ใช้ยอดวันปกติ 130 คันต่อวันตามข้อมูลผู้ประกอบการ/ภาคสนามที่ผู้ใช้ให้มาและบันทึกใน TH-EVI ยอดสูงสุด 300 คันเป็นข้อมูลวันพีก จึงไม่ใช้เป็นค่าเฉลี่ยตลอดปี")
    para("เว็บไซต์ผู้ให้บริการระบุสถานีขนาด 720 kW จำนวน 12 หัวชาร์จ ส่วนพลังงานเฉลี่ย 30 kWh ต่อคันใช้เป็นค่าคำนวณของรายงาน ทำให้ยอดอ้างอิงศูนย์วัฒนธรรมเท่ากับ 3,900 kWh ต่อวัน ยังไม่มีข้อมูลพลังงานรายวันจริงของสถานีนี้")
    para("ผลคำนวณย้อนกลับก่อนเปิดสถานีใหม่", True)
    para(f"Meta Mall คำนวณย้อนกลับได้ {fit['primary_reconstructed_kwh_per_day']:,.2f} kWh ต่อวัน และศูนย์วัฒนธรรม {fit['secondary_reconstructed_visits_per_day']:.1f} คันต่อวัน จากเดิมที่ใช้ Meta Mall แห่งเดียวแล้วคำนวณศูนย์วัฒนธรรมได้ {fit['single_primary_secondary_visits_per_day']:.1f} คันต่อวัน")
    para(f"ปรับขนาดตลาดร่วมกับน้ำหนักการดึงดูดเฉพาะสถานีศูนย์วัฒนธรรม {fit['secondary_utility_multiplier']:.2f} เท่าของน้ำหนักเดิม ไม่ใช่อัตราเพิ่มจำนวนรถทั่วไป ยอดรถจัดสรรให้แต่ละสถานียังคำนึงถึงระยะทาง สถานีคู่แข่ง เวลาเปิดบริการ และความสามารถรองรับ")
    para("การคำนวณตรงกับสถานีอ้างอิงเป็นผลจากการปรับเทียบ ข้อมูลสองแห่งยังแยกไม่ได้แน่ชัดว่าความแตกต่างเกิดจากขนาดตลาดเฉพาะย่าน รถรับจ้าง ราคา หรือความนิยมของสถานี กรณี Low/Base/Best เป็นการทดสอบความต้องการต่างกัน ไม่ใช่ช่วงความเชื่อมั่นทางสถิติ")
    para("ปัจจัยสนามบินและการใช้งานผลประเมิน", True)
    para(f"สนามบินเชียงใหม่อยู่ห่างจากค่ายตามเส้นทางอ้างอิงประมาณ 2.68 กม. ส่วนเพิ่มสนามบินในกรณีฐานเท่ากับ {cases[1].get('airport_increment', 0):.2f} คันต่อวัน รวมในตารางแล้ว ใช้น้ำหนักคู่แข่งหลังปรับเทียบ และหักส่วนที่อาจนับซ้ำตามวิธี Airport Demand ของ TH-EVI")
    para("จำนวนรถนับตามการเข้ารับบริการแต่ละครั้ง รวมรถคันเดิมที่กลับมาชาร์จ การทดสอบ 4 ช่องใช้เพื่อคำนวณการรองรับ มิใช่ข้อเสนอขนาดกำลังตู้ ควรใช้ผลนี้ร่วมกับการตรวจทางเข้าออก เวลาจอดของสมาชิก และเงื่อนไขราคาในการตัดสินใจ")
    para("แหล่งข้อมูล", True)
    hyperlink(para(""), "ข้อมูลสถานีจาก EV Power Energy", "https://evpowerenergy.com/en/super-ev-hub/old-chiang-mai")
    hyperlink(para(""), "สถิติผู้โดยสาร กพท. ปี 2568 หน้า 35", "https://www.caat.or.th/books/201819/")
    para("TH-EVI ใช้ข้อมูล Meta Mall ตามช่วงเวลาข้างต้น ข้อมูลยอดศูนย์วัฒนธรรมที่ผู้ใช้ให้มา และชั้นข้อมูลแหล่งกิจกรรม/สถานีคู่แข่ง ระยะทางคู่แข่งบนหน้าแรกเป็นระยะเส้นตรง")
    doc.core_properties.title = "ค่ายมวยครูดำ วิเคราะห์พื้นที่ปรับเทียบ Meta Mall และ Super EV Hub"
    doc.save(args.output)
    print(args.output)


if __name__ == "__main__":
    main()
