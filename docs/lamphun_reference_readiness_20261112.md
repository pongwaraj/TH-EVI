# ลำพูน: ผลปรับฐานข้อมูลประกอบ TH-EVI

ตรวจและจัดเตรียมข้อมูล 11–12 พฤศจิกายน 2569

สถานะ: ปรับฐานข้อมูลอ้างอิงและตรวจ local integration แล้ว แต่ยังไม่ปิดเป็นข้อมูลสมบูรณ์สำหรับ Traffic รายทำเลหรือพยากรณ์การลงทุน และยังไม่เผยแพร่ขึ้น production

## ผลที่ทำแล้ว

| ชั้น | ก่อนตรวจ | หลังตรวจ | ขอบเขตหลักฐาน |
|---|---|---|---|
| AADT | 25 seed rows ปี 2566 ชื่อช่วงถนนบางรายการแปลผิด | 25 จุดสำรวจ 17 สายทาง ปี 2568 ชื่อไทย รหัสตอนควบคุม กม. ค่า AADT URL และ hash ครบ | ตรงต้นฉบับกรมทางหลวงทุกแถว; ต้นฉบับไม่มี lat/lon |
| DLT | มีไฟล์ ต.ค.2569 แต่ legacy fleet model ไม่มี Lamphun anchor | ตรวจ workbook แล้ว รย.1 รวม 42,138 คัน BEV 380 คัน และผูกเข้าค่าปี 2026 ของ runtime | รถสะสม ณ 31 ต.ค.2569; ไม่ใช่จำนวนรถผ่านหรือความต้องการชาร์จ |
| POI | 18 แห่ง ผสมพิกัดประมาณและจุดสมมติ | 44 แห่ง ครบทั้ง 8 อำเภอ มีหมวด บทบาท URL พิกัด อำเภอ วันตรวจ และระดับหลักฐาน | 40 public-map references และ 4 official-location references; ยังไม่ใช่การสำรวจทางเข้า/ปริมาณคน |
| Competitors | 4 จุดสมมติใน seed; มี KML อีกชุดหนึ่ง | DC/mixed 11 แห่ง + AC-only 6 แห่ง รวม 17 แห่งที่ผ่านขอบเขตลำพูน | 4 แห่งยืนยันพิกัดและกำลังจากผู้ให้บริการ, 2 partial, 11 public listings; ไม่อ้างว่าสถานีทุกแห่งยังเปิดจริง |
| District nodes | 4 อำเภอ | 8 อำเภอ ใช้โรงพยาบาล/บริการที่มีพิกัดเป็นจุดอ้างอิง | เป็น service anchor ไม่ใช่จุดกึ่งกลางเขตปกครอง; radius/multiplier ยังเป็น screening assumptions |

ตัวเลข DLT แยกประเภท: `all_vehicle_law` มี BEV 501 คัน ส่วน รย.1–3 มี BEV 383 คัน ทั้งสองจำนวนไม่ถูกนำไปแทน รย.1 BEV 380 คันใน passenger-fleet share

## จุดที่แก้เพื่อไม่ให้แผนที่ชี้ผิดพื้นที่

- Big C: จาก seed 18.5550,99.0200 เป็น mapped feature centre 18.5911002,99.0408689; ไม่ได้อ้างว่าเป็นพิกัดทางเข้ารถ
- โรงพยาบาลลำพูน: จาก 18.5650,99.0050 เป็น mapped centre 18.5823145,98.9941026
- โรงพยาบาลบ้านธิอยู่ 18.6555668,99.1267452; ไม่ใช้จุดสมมติบ้านธิเดิมที่อยู่ฝั่งใต้
- แจ่มฟ้าและตลาดจตุจักรใช้พิกัดที่ตรวจแล้ว ปรับศูนย์กลาง business-area ให้สอดคล้องกับสองสถานที่
- แม่ทาแก้จากจุด Route 106 ฝั่งตะวันตก เป็นกลุ่มบริการที่โรงพยาบาลแม่ทา/ทล.1033 ฝั่ง 99.1294E
- PEA ลำพูนและลี้ใช้ค่า connector rating 26 kW ตาม feed ปัจจุบัน แทน KML เดิม 25 kW
- ปลดจุดสมมติคู่แข่งเดิม 4 แห่งด้วยรายการ retirement และเก็บ CSV ก่อนแก้ไว้ตรวจย้อนหลัง
- เก็บ KML natural IDs เดิม 10 รายการไว้ ไม่สร้างสถานีซ้ำเมื่อเปิดชั้นข้อมูลแผนที่
- ตรวจ directory ที่ระบุลำพูน 18 รายการ พบ Tesla Central Lampang อยู่นอกขอบเขตลำพูน จึงเหลือ 17 รายการ ไม่เติมสถานีผิดจังหวัดเพื่อให้ยอดเท่ากัน
- AC-only 6 แห่งแสดงใน inventory แผนที่ แต่ไม่ส่งเข้าการหักคู่แข่ง DC ของ legacy engine

POI ต่ออำเภอ: เมืองลำพูน 26, แม่ทา 6, ลี้ 4, บ้านโฮ่ง 2, บ้านธิ 2, ป่าซาง 2, ทุ่งหัวช้าง 1, เวียงหนองล่อง 1
จำนวนนี้เป็นความครอบคลุมของ anchors ที่ตรวจในชุดนี้ ไม่ใช่จำนวนสถานที่ทั้งหมดในอำเภอ

## แหล่งข้อมูลและการตรวจซ้ำ

- AADT: [กรมทางหลวง CSV ปี 2568](https://opendata.doh.go.th/dataset/ed101df4-f0a1-4d7f-b9d9-76859b2ca73e/resource/f88f9c4e-b32e-4cd1-bf51-4e1f84ba7b16/download/aadt-68.csv)
- DLT: [workbook รถสะสม 31 ต.ค.2569](https://web.dlt.go.th/statistics/load_file_select_new_car.php?t=3&data_file=1340), SHA-256 `c56e3650f63a3fd64c5b5b9aff50cd2263db09f092b854a77ea2586e94a29f86`
- สถานี: [PEA locator](https://peavoltaev.pea.co.th/find-charging-station/?province=Lamphun), [EGAT locator](https://egatev.egat.co.th/ev-maps/), [MG locator](https://ex-prod.mgcars.com/th/innovation/ev/charging-station), [Evolt operator article](https://evolt.co.th/ชาว-ev-แอ่วเหนือปีนี้-สถานีชาร์จ/), [Saifah ลำพูน](https://saifah.app/province/lamphun), [directory cross-check](https://xn--82cd6a7cxdvb8g1a.com/stations/lamphun)
- POI: OSM object URL รายแถว, [โรงพยาบาลเวียงหนองล่องจาก สรพ.](https://www.ha.or.th/TH/Hospitals/สถานะการรับรอง/Details/952), [ตลาดจตุจักรจาก อบจ.](https://travel.lamphunpao.go.th/tourist-attraction/x8zs719ibwha1d0xbd4gktiw), [วัดหริภุญชัยจาก อบจ.](https://travel.lamphunpao.go.th/tourist-attraction/b6esn60ecz10p6he8ohqrsxw), [มช.หริภุญไชย](https://www.cmu.ac.th/th/Organization/chiang_mai_university_hariphunchai_centre/contact)

หลักฐานย่อที่เก็บใน repository: `data/reference_evidence/lamphun_20261111/` ส่วนชื่อโฟลเดอร์คงวันที่เริ่ม batch แต่แต่ละไฟล์ระบุวันตรวจจริง
ต้นฉบับดาวน์โหลดแบบเต็มอยู่ `data/raw/lamphun_20261111/` ซึ่ง gitignore ตามนโยบายโครงการ

## สิ่งที่นำเข้าระบบแล้วใน workspace

- CSV ทั้ง 6 ชั้นเดิมได้รับการแก้ และเพิ่ม AC inventory/retirement manifest
- `constants.py`: เพิ่ม Lamphun passenger-fleet denominator/observed BEV anchor เท่านั้น ไม่เปลี่ยน adoption curve
- `location.py`: ตัวโหลด highway reference ของลำพูนเลือกปี 2568 โดยไม่สร้าง road bounding box หรือสมมติพิกัดจุดสำรวจ
- `data.py`: เก็บปีและไฟล์ต้นทางไว้ใน DataFrame attrs
- `/api/highways?province=Lamphun&year_be=2568`: อ่าน 25 จุดสำรวจ แสดงปี/ไฟล์และขอบเขต ไม่มีการอ้างว่า count เป็น Traffic หน้าแปลง; default Chiang Mai และ fields เดิมยังใช้ได้
- `/api/chargers?province=Lamphun`: แยกประเภท AC/DC และแสดง unknown power ของ MG ตามหลักฐาน ไม่เติม 120 kW เป็น operator-confirmed
- ตัวโหลด spatial ตัด retired seed IDs ออกจากการ merge กับ DB เก่า และเพิ่ม map-only AC inventory
- ทดสอบ CSV → SQLite review DB และ independent parity แล้ว sync ซ้ำไม่สร้างแถวเพิ่ม; ฐาน production ไม่ถูกเขียน

คำสั่งตรวจหลัก:

```powershell
python scripts/prepare_lamphun_reference.py aadt
python scripts/prepare_lamphun_reference.py dlt
python scripts/prepare_lamphun_reference.py pois
python scripts/prepare_lamphun_reference.py competitors
python scripts/prepare_lamphun_reference.py context
python scripts/audit_lamphun_reference.py
python -m pytest tests/test_lamphun_reference_data.py tests/test_reference_sync.py tests/test_map_layers_api.py tests/test_chargers_api.py -q
python -m pytest tests/test_heatmap.py tests/test_spatial_click_analysis.py tests/test_evhub_data.py tests/test_db_schema.py -q
```

สภาพแวดล้อมตรวจครั้งนี้ใช้ Python bundled ของ Codex และตั้ง `PYTHONPATH=D:/Work/TH-EVI/tmp/readiness_python_deps`; คำสั่งทดสอบใช้ `TH_EVI_DB_URL` ชี้ SQLite ใน `tmp` เท่านั้น

ผลที่สังเกตแล้ว: final full suite `python -m pytest tests -q --disable-warnings --tb=short` ผ่าน **450/450** (275 warnings), integration 21/21 ผ่าน และชุดทดสอบตาม work order 105/105 ผ่าน ส่วน baseline ก่อนแก้ผ่าน 435/435
Tests ยืนยัน source consistency, ขอบเขตพิกัด, API/loader, retirement, AC/DC separation, Heat Map/click และ DB parity ตามกรณีที่ทดสอบ ไม่ได้พิสูจน์ความแม่นยำของ Traffic หน้าทำเลหรือการพยากรณ์ยอดขายสถานี

ประชากร district nodes ครบ 8 อำเภอและ reconcile กับ DOPA ปี 2568 แล้ว โดยรวมสำนักทะเบียนเทศบาลเข้ากับอำเภอที่ถูกต้อง ยอดรวม 394,944 คนเท่ากับยอดจังหวัด ใช้รายชื่ออำเภอและเทศบาลของกรมส่งเสริมการปกครองท้องถิ่นประกอบการตรวจสอบ (เป็นข้อมูลปี 2568 ไม่ใช่ยอดปีปัจจุบัน) รายละเอียดอยู่ใน `data/dopa_district_components.csv` และ https://www.dla.go.th/upload/document/type2/2022/2/26879_2_1644220912085.pdf

## รายการที่ยังต้องปิดก่อนข้ามเฟส

1. AADT มีตำแหน่งแบบ route/control/km ครบ แต่ไม่มีพิกัดจุดสำรวจ ต้องมี geometry/chainage ที่ตรวจได้ก่อนผูก Traffic อัตโนมัติกับหน้าทำเล ตอนนี้ model ยังอาจใช้ fallback AADT ในจุดที่ไม่มี mapping ห้ามเรียกค่าดังกล่าวว่าตรวจนับจริง
2. MG CNX ลำพูน: official locator ไม่ระบุ kW และเวลาเปิดวันเสาร์ผิดสังเกต Directory ระบุ 120 kW แต่ยังไม่ถือเป็น operator-confirmed
   การคำนวณ competitor penalty เดิมยังใช้ 120 kW เป็นค่า fallback เมื่อไม่ทราบกำลังจริง โดยผล contribution เพิ่ม `power_is_assumed=true` เพื่อเปิดเผยสมมติฐานนี้ ตัวเลข penalty จึงยังไม่ใช่ผลตรวจวัดหรือหลักฐานยืนยันกำลังเครื่อง
3. ตรวจผู้ให้บริการ PTT 3 แห่ง, BYD/Rever, Pepsi/Evolt และ AC-only 6 แห่ง เรื่องสถานะเปิด สิทธิ์บุคคลทั่วไป หัว/กำลัง เวลาเปิด โดยเฉพาะออฟฟิศ โรงงาน อพาร์ตเมนต์และรีสอร์ต
4. DLT 2026 anchor และฐานจำนวนรถใหม่มีข้อมูลจังหวัดแล้ว แต่การตรึงยอดย้อนหลังเป็นค่าคงที่สำหรับอนาคตยังเป็นสมมติฐาน และยังไม่ได้ตรวจสอบความแม่นยำของ forecast หรือยอดชาร์จจริง

การค้นเพิ่มเติมพบ [ไฟล์ DLT ปี 2568](https://web.dlt.go.th/statistics/load_file_select_new_car.php?t=2&data_file=10584) และ [ไฟล์ปี 2569](https://web.dlt.go.th/statistics/load_file_select_new_car.php?t=2&data_file=10708) ที่แยกจังหวัดและประเภทรถ: ลำพูน รย.1 ปี 2568 รวม 478 คัน และ ม.ค.–ต.ค. 2569 รวม 565 คัน ยอดย้อนหลังครบ 12 เดือน พ.ย. 2568–ต.ค. 2569 เท่ากับ 626 คัน ใช้แทน generic fallback 6,200 คัน/ปีเป็นฐานคงที่ของโมเดล โดยไม่อ้างว่าเป็นยอดจริงในอนาคต หลักฐานไฟล์ต้นฉบับ แฮช และยอดรายเดือนเก็บไว้ใน `data/reference_evidence/lamphun_20261111/dlt_new_car_flow_verification.json`

พบ [สถิติ AADT ทางหลวงชนบท ปีงบประมาณ 2568](https://gdcatalog.go.th/en/dataset/gdpublish-aadt1/resource/958c7723-559c-48b9-afed-16adba6fad52) อีก 64 สายรหัส ลพ. ซึ่งยอดแยกประเภทรถรวมตรงกับยอด AADT ทุกแถว เก็บ extract และแฮชไว้ใน `data/reference_evidence/lamphun_20261111/` ไฟล์นี้ไม่มีพิกัดจุดนับ และตัวเลข กม. ในชื่อสายทางอาจเป็นตำแหน่งทางแยก จึงไม่ใช้อ้างเป็นพิกัดจุดนับหรือรวมเข้ากับจุดกรมทางหลวงโดยไม่มีการจับคู่ที่ตรวจสอบได้

ค้นพบ [ชุดตำแหน่งเครื่องสำรวจปริมาณจราจรชนิดติดตั้งถาวรของกรมทางหลวง](https://gdcatalog.go.th/th/dataset/gdpublish-traffic-sensor-pnt) ซึ่งระบุว่ามีรหัสสายทาง ตอนควบคุม และตำแหน่ง รวมถึงข้อมูลปี 2568 แต่ไฟล์ปี 2568 ที่ https://drive.doh.go.th/s/BQoNtyM4fNyN9Pa ไม่สามารถดาวน์โหลดได้ในการตรวจครั้งนี้ (เซิร์ฟเวอร์ปฏิเสธการเชื่อมต่อ) ยังไม่ได้ตรวจเนื้อหา จำนวนจุดในลำพูน หรือการจับคู่กับ AADT และยังไม่สามารถสรุปว่าครอบคลุมทั้ง 25 จุด

หลักฐานรองเพิ่มเติมสำหรับ PTT ลำพูน-ดอยติ: [PlugShare](https://www.plugshare.com/location/355275) แสดง CCS2 สองหัว 120 kW เปิด 24 ชั่วโมง ตรงกับรายการสาธารณะอีกแหล่ง แต่พิกัดรายการต่างจาก seed ประมาณ 38 เมตร แหล่งนี้เป็น directory ไม่ใช่การยืนยันจากผู้ให้บริการหรือการตรวจสถานะหน้างาน จึงยังไม่ยกระดับเป็น operator-verified

ผล `advance_to_next_phase=false` ใน audit ตั้งไว้ตามรายการเหล่านี้ การเพิ่มแถวและ tests ผ่านไม่ได้ยืนยันความแม่นยำของยอดรถเข้าชาร์จ

ไฟล์ตรวจรับที่สร้างไว้: `outputs/lamphun_reference_20261112/audit.json`, `local_release.json` และ `data/reference_evidence/lamphun_20261111/competitor_verification_queue.csv`
