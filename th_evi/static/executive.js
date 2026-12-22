"use strict";
const $ = id => document.getElementById(id);
const form = $("plan"), fields = form.elements;
const fmt = number => Number(number).toLocaleString("en-US", {maximumFractionDigits: 2});
const map = L.map("map", {preferCanvas:true, zoomAnimation:false, minZoom:4, maxZoom:18})
  .setView([13.4, 101], 5);
const tiles = L.tileLayer("https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png", {
  attribution:"© OpenStreetMap contributors", crossOrigin:"anonymous", noWrap:true
}).addTo(map);
const heat = L.featureGroup().addTo(map);
const executiveLayers = THEVIMapLayers.mount({map, heatLayers:[heat], poiLayer:L.layerGroup(), competitorLayer:L.layerGroup()});
ReferenceExport.mount(map, () => $("province").value);
const pin = L.circleMarker(map.getCenter(), {radius:8, fillColor:"#167cc1", color:"white",
  weight:3, fillOpacity:1, interactive:false});
let point, result, projection, cached, analysisId = 0, previewId = 0, timer, busy = false, reportZoom = 14;
let provinceYear, showingProvince = false, energyEdited = false;
const showTraffic = TrafficLayer(map);
const accessMarks = L.layerGroup().addTo(map);
const compass = ["เหนือ","ตะวันออกเฉียงเหนือ","ตะวันออก","ตะวันออกเฉียงใต้","ใต้","ตะวันตกเฉียงใต้","ตะวันตก","ตะวันตกเฉียงเหนือ"];
let gate, pick, turns = {}, accessVersion = 0, accessValid = true;

function clearAccess() {
  accessVersion++;
  gate = pick = null;
  turns = {};
  accessValid = true;
  accessMarks.clearLayers();
  $("directions").hidden = true;
  $("direction").value = "";
  for (const side of ["a","b"]) $("access-"+side).value = "unknown";
  $("access-info").textContent = "";
  map.getContainer().style.cursor = "";
  ready();
}

function surveyData() {
  if (!gate) return null;
  const approach = side => ({kind:$("access-"+side).value,turn:turns[side] || null});
  return {gate,direction:Number($("direction").value),forward:approach("a"),reverse:approach("b")};
}

function accessMessage(text, error=false) {
  $("access-info").textContent = text;
  $("access-info").classList.toggle("error",error);
}

async function previewAccess() {
  const id = ++accessVersion;
  pick = null;
  map.getContainer().style.cursor = "";
  if (!gate || !point) return clearAccess();
  accessValid = false;
  ready();
  accessMarks.clearLayers();
  function mark(p, color, label) {
    L.circleMarker([p.lat,p.lon],{radius:7,color,fillOpacity:.3,interactive:false})
      .bindTooltip(label,{permanent:true,direction:"top"}).addTo(accessMarks);
  }
  mark(gate,"#006854","ทางเข้า");
  $("directions").hidden = false;
  const heading = $("direction").value;
  for (const side of ["a","b"]) {
    const direction = compass[(Number(heading)+(side==="b"?4:0))%8];
    $("heading-"+side).textContent = heading ? "รถมุ่งทิศ"+direction : "เลือกทิศทางก่อน";
    $("access-"+side).disabled = !heading;
    $("turn-"+side).hidden = $("access-"+side).value !== "uturn";
    if ($("turn-"+side).hidden) delete turns[side];
    if (turns[side]) mark(turns[side],"#b14f00","กลับรถ · "+direction);
  }
  if (!heading) return accessMessage("เลือกทิศทางที่ผ่านทางเข้าตามผลสำรวจ หรือล้างข้อมูลเพื่อข้ามขั้นตอนนี้");
  accessMessage("กำลังตรวจทางเข้า…");
  try {
    const data = await request("/api/traffic/chiang-mai/access",{
      site:{lat:point.lat,lon:point.lon}, access:surveyData()});
    if (id !== accessVersion) return;
    accessValid = true;
    accessMessage(data.note + " · " + data.gate_context);
    ready();
  } catch (e) { if (id === accessVersion) accessMessage(e.message,true); }
}

function chooseAccess(key) {
  accessVersion++;
  pick = key;
  accessValid = false;
  ready();
  map.getContainer().style.cursor = "crosshair";
  accessMessage("คลิกแผนที่เพื่อปัก"+(key==="gate"?"ทางเข้า":"จุดกลับรถ")+" หรือกด Esc เพื่อยกเลิก");
  $("map").scrollIntoView({block:"center"});
}

function setAccessPin(p) {
  if (pick === "gate") {
    clearAccess();
    gate = p;
  } else turns[pick] = p;
  previewAccess();
}

function message(text, error=false, id="message") {
  $(id).textContent = text;
  $(id).classList.toggle("error", error);
}

function checkCoverage() {
  executiveLayers.setProvince($("province").value);
  const choice = $("province").selectedOptions[0];
  const missing = HeatCoverage.unavailable(choice.value);
  $("coverage-note").hidden = !missing;
  $("coverage-note").textContent = missing ? HeatCoverage.notice(choice.dataset.thai) : "";
  $("load-province").disabled = $("find").disabled = missing;
  return !missing;
}

async function request(url, body) {
  const response = await fetch(url, body ? {method:"POST", headers:{"Content-Type":"application/json"},
    body:JSON.stringify(body)} : {});
  if (!response.ok) {
    const error = await response.json().catch(() => ({}));
    throw Error(typeof error.detail === "string" ? error.detail : "กรุณาตรวจพิกัดและตัวเลขอีกครั้ง");
  }
  return url.endsWith(".docx") ? response.blob() : response.json();
}

function grid(id, rows) {
  $(id).replaceChildren();
  for (const values of rows) {
    const row = $(id).insertRow();
    for (const value of values) row.insertCell().textContent = typeof value === "number" ? fmt(value) : value ?? "—";
  }
}

function ready() {
  $("download").disabled = busy || !accessValid || !point || !projection || !heat.getLayers().length;
  $("reset").disabled = !result;
  $("apply").disabled = !projection;
}

const reportFields = ["site","address","customer","quotation","contact"];
const reportDetails = () => Object.fromEntries(reportFields.map(key => [key,$(key).value.trim()]));

function reviewReport() {
  $("review").hidden = !projection || !point;
  if ($("review").hidden) return;
  const meta = reportDetails(), input = plan();
  $("review-site").textContent = [meta.site || "โครงการสถานีชาร์จ จังหวัด" + result.thai, meta.address].filter(Boolean).join("  ·  ");
  $("review-customer").textContent = [meta.customer && "เสนอ " + meta.customer,
    meta.quotation && "ใบเสนอราคา " + meta.quotation, meta.contact && "ผู้ประสานงาน " + meta.contact]
    .filter(Boolean).join("  ·  ") || "รายงานทั่วไป ไม่ระบุผู้รับหรือเลขที่ใบเสนอราคา";
  const basis = Number(input.demand) === calibratedPlan()?.sessions ? "ใช้ค่าปรับเทียบจาก 3 สถานี" :
    Number(input.demand) === result.net ? "ใช้ค่าประเมิน" : "ใช้เป้าหมายที่กำหนดเอง";
  $("review-plan").textContent = [basis + " " + fmt(input.demand) + " คัน/วัน",
    "ยอดที่ใช้คำนวณปีแรก " + projection.rows[0][1] + " คัน/วัน",
    input.kw + " kW × " + input.cabinets + " ตู้ " + projection.bays + " ช่องจอด",
    "เงินลงทุน " + fmt(input.capex) + " บาท"].join("  ·  ");
  const equipment = projection.illustration;
  $("review-equipment").textContent = ["ตู้ดับเพลิง " + equipment.fire_cabinets + " ตู้",
    equipment.reported_transformer].filter(Boolean).join("  ·  ");
  const checks = [];
  if (!meta.site) checks.push("ยังไม่ได้ระบุชื่อโครงการ");
  if (+input.capex === 4900000) checks.push("กำลังใช้งบตั้งต้น 4,900,000 บาท กรุณาเทียบกับใบเสนอราคา");
  if (!input.limit_capacity) checks.push("ยอดขายยังไม่ได้จำกัดตามกำลังบริการ");
  $("review-check").textContent = checks.join("  ·  ");
}

function resetPreview() {
  previewId++;
  projection = null;
  reviewReport();
  ready();
  for (const id of ["first","total","payback","spec","investment","advice"]) $(id).textContent = "—";
  grid("rows", []);
  message("", false, "notice");
}

function clearComparison() {
  const panel = $("planning-comparison");
  panel.hidden = true;
  panel.open = false;
  // Detach any in-flight renderer before another pin can be selected.
  $("planning-output").replaceChildren();
}
$("planning-comparison").addEventListener("toggle", () => {
  const panel = $("planning-comparison"), output = $("planning-output");
  if (!panel.open || panel.hidden || !point || !result || output.childElementCount) return;
  if (!window.THEVISiteForecast?.enabled()) {
    output.textContent = "ตรวจการเปิดใช้ประมาณการใน Planning แล้วโหลดหน้าใหม่";
    return;
  }
  const node = document.createElement("div");
  output.replaceChildren(node);
  window.THEVISiteForecast.renderInto(node, {...point,year:result.year});
});

function invalidate(keepSurface=false) {
  clearComparison();
  analysisId++;
  point = result = null;
  $("calibration").hidden = true;
  $("jd-project").hidden = true;
  clearAccess();
  $("traffic-panel").hidden = true;
  $("survey").open = false;
  if (!keepSurface) showTraffic(false);
  resetPreview();
  if (!keepSurface) {
    heat.clearLayers();
    HeatCells.describeScale(null);
    $("zoom-province").hidden = true;
    $("area").textContent = "";
  }
  $("center").hidden = true;
  checkCoverage();
  pin.remove();
  resetSupply();
  for (const id of ["net","basis","source","pois",...reportFields]) {
    if ($(id).tagName === "INPUT") $(id).value = "";
    else $(id).textContent = "";
  }
  grid("stations", []);
  for (const key of ["demand","kw","cabinets","bays_per_unit"]) fields[key].value = "";
  $("advice").textContent = "เลือกจุดเพื่อดูคำแนะนำ";
}

function resetSupply() {
  fields.mount.value = "auto";
  fields.transformer_kva.value = "";
}

function plan() {
  const values = Object.fromEntries(new FormData(form));
  values.limit_capacity = fields.limit_capacity.checked;
  if (!values.transformer_kva) delete values.transformer_kva;
  return values;
}

function calibratedPlan() {
  return window.THEVICalibration(result?.calibration, Number(fields.kw.value) * Number(fields.cabinets.value), $("venue-type").value);
}

function preview() {
  const adjusted = calibratedPlan();
  $("calibration").hidden = !adjusted;
  $("calibration-note").textContent = adjusted?.text || "";
  clearTimeout(timer);
  resetPreview();
  if (!point) return;
  if (!form.checkValidity()) return message("ตรวจตัวเลขในแบบฟอร์มและสมมติฐานให้ครบ",true,"notice");
  const id = previewId;
  const input = plan();
  timer = setTimeout(async () => {
    try {
      const data = await request("/api/executive/preview",input);
      if (id !== previewId) return;
      projection = data;
      reviewReport();
      const rec = data.recommendation;
      $("advice").textContent = "แนะนำ " + rec.cabinet_kw + " kW × " + rec.cabinet_count + " ตู้ · " + rec.recommended_ports + " ช่อง";
      $("spec").textContent = fmt(data.power) + " kW รวม  ·  " + data.bays + " ช่องจอด  ·  สูงสุด " + data.capacity + " คัน/วัน";
      $("investment").textContent = fmt(input.capex) + " บาท";
      $("first").textContent = fmt(data.rows[0][3]);
      $("total").textContent = fmt(data.totals[3]);
      $("payback").textContent = data.payback;
      grid("rows", [...data.rows, data.totals]);
      const notes = [];
      if (data.constrained_year) notes.push("ตั้งแต่ปีที่ " + data.constrained_year +
        (input.limit_capacity ? " จำกัดรายได้ตามขนาดสถานี" : " เป้าสูงกว่าความจุสถานี ยอดขายสมมติว่าขยายกำลังได้โดยไม่เพิ่มเงินลงทุน"));
      if (!input.limit_capacity) notes.push("ใช้วิธีคิดตามเป้าตลอด 10 ปี");
      message(notes.join(" · "), !input.limit_capacity, "notice");
      ready();
    } catch (e) { if (id === previewId) message(e.message,true,"notice"); }
  },150);
}

function useSpec(rec) {
  resetSupply();
  fields.kw.value = rec.cabinet_kw;
  fields.cabinets.value = rec.cabinet_count;
  fields.bays_per_unit.value = rec.recommended_ports / rec.cabinet_count;
  preview();
}

function hasVisibleHeat() {
  const bounds = map.getBounds();
  return heat.getLayers().some(layer => bounds.intersects(layer.getBounds()));
}

// Both entry points share Planning's surface. Selecting a pin never converts
// the province's relative scores into a daily vehicle count.
async function showHeat(province, year, id) {
  const resolution = Number($("resolution").value);
  const key = [province,year,resolution].join("/");
  if (cached?.key !== key) {
    const url = new URLSearchParams({province,year,scenario:"base",mode:"urban",
      resolution_km:resolution,method:"auto"});
    const surface = await request("/api/heatmap?" + url);
    if (id !== analysisId) return;
    HeatCells.prepare(surface);
    heat.clearLayers();
    cached = {key,surface};
  }
  const {surface} = cached;
  HeatCells.describeScale(surface);
  showTraffic(Boolean(surface.metadata?.traffic));
  if (!heat.getLayers().length) {
    for (const cell of surface.points) {
      const style = HeatCells.style(cell,surface);
      if (!style) continue;
      for (const bounds of style.fragments) {
        HeatCells.layer(cell,bounds,{interactive:false,stroke:false,fillColor:style.fillColor,
          fillOpacity:style.fillOpacity}).addTo(heat);
      }
    }
  }
  if (!heat.getLayers().length) throw Error("ยังไม่มีข้อมูล Heat Map ที่แสดงได้ในจังหวัดนี้");
  $("zoom-province").hidden = false;
  setOverviewMode(false);
  return surface;
}

function setOverviewMode(active) {
  showingProvince = active;
  $("zoom-province").textContent = active ? "ซูมดูพื้นที่สี" : "ดูทั้งจังหวัด";
}

function fitProvince() {
  const b = cached.surface.bounds;
  map.fitBounds([[b.lat_min,b.lon_min],[b.lat_max,b.lon_max]], {
    padding:[16,16],maxZoom:13,animate:false
  });
  setOverviewMode(true);
}

async function overview() {
  if (!checkCoverage()) return;
  const province = $("province").value;
  if (!province) {
    $("province").focus();
    return message("กรุณาเลือกจังหวัดก่อนโหลด Heat Map",true);
  }
  const thai = $("province").selectedOptions[0].dataset.thai;
  invalidate();
  const id = analysisId;
  $("coords").value = "";
  $("load-province").disabled = true;
  message("กำลังโหลด Heat Map จังหวัด" + thai + "…");
  try {
    const surface = await showHeat(province,provinceYear,id);
    if (id !== analysisId) return;
    fitProvince();
    $("area").textContent = thai + " · " + (provinceYear + 543);
    $("net").textContent = "—";
    $("basis").textContent = "ซูมเข้าแล้วคลิกจุดที่ต้องการวิเคราะห์";
    $("source").textContent = "เมื่อเลือกหมุดแล้ว ระบบจะแสดงดีมานด์สุทธิและขนาดสถานีที่แนะนำ";
    message("ภาพรวม" + thai + " · " + fmt(surface.points.length) + " เซลล์ · คลิกแผนที่เพื่อเลือกทำเล");
  } catch (e) {
    if (id === analysisId) message(HeatCoverage.noAnchors(e.message) ?
      HeatCoverage.notice(thai) : e.message,true);
  } finally {
    if (id === analysisId) $("load-province").disabled = false;
  }
}

async function analyze(example=false, keepPlan=false) {
  if (!checkCoverage()) return;
  $("jd-project").hidden = true;
  clearComparison();
  const id = ++analysisId;
  point = result = null;
  $("calibration").hidden = true;
  if (!keepPlan) clearAccess();
  $("traffic-panel").hidden = true;
  resetPreview();
  try {
    const {lat,lon,source} = MapCoordinates.parse($("coords").value);
    if (lat < 5 || lat > 21 || lon < 97 || lon > 106) throw Error("โปรดตรวจลำดับละติจูดและลองจิจูดในประเทศไทย");
    pin.setLatLng([lat,lon]).addTo(map);
    $("center").hidden = false;
    reportZoom = 14;
    map.setView([lat,lon],14,{animate:false});
    message("กำลังวิเคราะห์พิกัดและโหลด Heat Map…");
    const resolution_km = Number($("resolution").value);
    const data = await request("/api/executive/analyze",{lat,lon,province:$("province").value,resolution_km});
    if (id !== analysisId) return;
    $("area").textContent = data.thai + " · " + (data.year + 543);
    message("กำลังโหลด Heat Map จังหวัด" + data.thai + "…");
    await showHeat(data.province,data.year,id);
    if (id !== analysisId) return;
    pin.bringToFront();
    // At the edge of a demand cluster a mobile viewport can miss every visible cell.
    reportZoom = 14;
    map.setView([lat,lon],reportZoom,{animate:false});
    while (reportZoom > 12 && !hasVisibleHeat()) map.setZoom(--reportZoom,{animate:false});
    if (!hasVisibleHeat()) {
      throw Error("ไม่มีสี Heat Map ในมุมมองนี้ กรุณาตรวจจังหวัดหรือเลือกจุดใกล้เคียง");
    }
    result = data;
    window.THEVIVenueOptions($("venue-type"), data.calibration, keepPlan ? $("venue-type").value : null);
    $("jd-project").hidden = !data.planned_project;
    if (data.planned_project) $("jd-details").textContent = "แผนร้านค้า " + data.planned_project.retail_units + " ล็อก · " + data.planned_project.scenario_basis;
    point = {lat,lon,province:data.province,resolution_km};
    $("planning-comparison").hidden = false;
    $("traffic-panel").hidden = !data.traffic_note;
    $("traffic-info").textContent = data.traffic_note || "";
    $("net").textContent = fmt(data.net);
    $("basis").textContent = "ก่อนหักคู่แข่ง " + data.gross + "  ·  ผลจากคู่แข่ง " + data.penalty + " ครั้ง/วัน";
    const notes = ["ประมาณการจากพิกัด TH-EVI"];
    if (data.status !== "eligible") notes.push("หลักฐานรอบจุดมีจำกัด");
    const cell = data.screening;
    if (cell?.semantics === "normalized_screening_share_percent") {
      notes.push("ใช้คัดกรองทำเล ควรตรวจยอดชาร์จก่อนนำไปคำนวณรายได้");
      notes.push("Heat Map ช่อง " + resolution_km * 1000 + " ม. เทียบกับคะแนนรวมทั้งพื้นที่ " +
        cell.gross.toFixed(4) + "% ก่อนหักคู่แข่ง เหลือ " + cell.net.toFixed(4) + "%");
      if (cell.unknown) notes.push("ข้อมูลคู่แข่งยังไม่ครบ " + cell.unknown + " แห่งในรัศมีประเมิน");
    }
    if (data.aadt_source === "location_type_default") notes.push("จราจรใช้ค่าตามประเภทพื้นที่ " + fmt(data.aadt) + " คัน/วัน");
    if (data.aadt_source === "highway_bbox") notes.push("จราจรอ้างอิงแนวทางหลวง " + fmt(data.aadt) + " คัน/วัน");
    if (data.aadt_source?.startsWith("doh_2568_estimated_road:")) {
      const [,route,km] = data.aadt_source.split(":");
      notes.push("อ้างอิงแนว ทล. " + route + " กม. " + km + " ปี 2568 · " + fmt(data.aadt) + " คัน/วัน");
    }
    if (data.aadt_source === "doh_section") notes.push("อ้างอิงจุดนับบนตอนทางหลวงเดียวกัน " + fmt(data.aadt) + " คัน/วัน");
    if (data.observed_energy) notes.push("ค่าอ้างอิงจากการชาร์จในจังหวัด " + data.kwh + " kWh/ครั้ง");
    $("source").textContent = notes.join(" · ");
    $("pois").textContent = data.pois.map(p => p.name + " (" + p.distance_km + " กม.)").join(" · ") || "ไม่มีจุดสนใจในรัศมีวิเคราะห์";
    grid("stations",data.stations.map(s => [s.name,s.network,s.distance,s.kw,s.site_kw,s.guns,s.price,
      s.hours === "unknown" ? null : s.hours]));
    if (!energyEdited) fields.kwh.value = data.kwh;
    if (example) $("site").value = "R7F2+23G เทศบาลนครพิษณุโลก";
    if (keepPlan) preview();
    else {
      fields.demand.value = data.net;
      useSpec(data.recommendation);
    }
    message((example ? "ตัวอย่าง R7F2 · " : "") + (source === "map_center" ? "ใช้จุดกึ่งกลางจากลิงก์ · " : "") +
      ($("province").value ? "จังหวัด" : "จังหวัดจากจุดอ้างอิงใกล้สุด โปรดตรวจสอบ · ") +
      data.thai + " · คลิกแผนที่เพื่อเปลี่ยนหมุด");
  } catch (e) {
    if (id === analysisId && HeatCoverage.noAnchors(e.message)) {
      return message(HeatCoverage.notice($("area").textContent.split(" · ")[0]),true);
    }
    if (id === analysisId) message(({invalid:"กรุณาวางพิกัด เช่น 16.822570, 100.250233",
      short_url:"กรุณาใช้พิกัดหรือลิงก์ Google Maps แบบเต็ม"})[e.message] || e.message,true);
  }
}

async function download() {
  if (!point || !projection || !accessValid || busy) return;
  busy = true;
  ready();
  $("download").textContent = "กำลังสร้าง Word…";
  const id = analysisId, version = previewId, surveyVersion = accessVersion;
  const details = reportDetails();
  try {
    map.setView([point.lat,point.lon],Math.max(reportZoom,map.getZoom()),{animate:false});
    if (!hasVisibleHeat()) map.setZoom(reportZoom,{animate:false});
    if (tiles.isLoading()) await new Promise(resolve => {
      tiles.once("load",resolve);
      setTimeout(resolve,9000);
    });
    if (id !== analysisId || version !== previewId || surveyVersion !== accessVersion) return;
    const images = [...$("map").querySelectorAll(".leaflet-tile")];
    if (tiles.isLoading() || !images.length || images.some(el => !el.naturalWidth) ||
        !hasVisibleHeat() || map.distance(pin.getLatLng(),map.getCenter()) > 25)
      throw Error("แผนที่ยังโหลดไม่ครบ กรุณาลองดาวน์โหลดอีกครั้ง");
    const heatmap = ProposalHeatmap.capture(map,heat,point,{layer:"demand",resolution_km:point.resolution_km,year:result.year});
    const file = await request("/api/executive/report.docx",{...point,...details,
      plan:plan(),heatmap,access:surveyData()});
    if (id !== analysisId || version !== previewId || surveyVersion !== accessVersion) return;
    if (JSON.stringify(details) !== JSON.stringify(reportDetails()))
      throw Error("ข้อมูลเอกสารเปลี่ยนระหว่างสร้างไฟล์ กรุณาดาวน์โหลดอีกครั้ง");
    const a = document.createElement("a");
    a.href = URL.createObjectURL(file);
    const name = [details.site || point.province, details.quotation].filter(Boolean).join(" - ");
    a.download = "TCE วิเคราะห์พื้นที่ " + name.replace(/[^\p{L}\p{M}\d .+-]/gu,"_") + ".docx";
    a.click();
    setTimeout(() => URL.revokeObjectURL(a.href),30000);
  } catch (e) { message(e.message,true,"notice"); }
  finally { busy = false; $("download").textContent = "↓  ดาวน์โหลด Word"; ready(); }
}

async function init() {
  for (const key of reportFields) $(key).oninput = reviewReport;
  $("edit-recipient").onclick = () => {
    $("recipient").open = true;
    $("customer").focus();
  };
  const {defaults,provinces} = await request("/api/executive/options");
  provinceYear = Number(new Intl.DateTimeFormat("en-US",{year:"numeric",timeZone:"Asia/Bangkok"}).format(new Date()));
  await HeatCoverage.ready;
  for (const [value,label] of Object.entries(provinces)) {
    const suffix = HeatCoverage.unavailable(value) ? " — ยังไม่มี Heat Map" : "";
    const option = new Option(label + suffix,value);
    option.dataset.thai = label;
    $("province").add(option);
  }
  for (const input of $("finance").querySelectorAll("input:not([type=checkbox])")) {
    input.type="number"; input.step="0.01"; input.min ||= "0"; input.required=true;
    input.value=defaults[input.name];
  }
  $("search").onsubmit = e => {
    e.preventDefault();
    if (!$("coords").value.trim() && $("province").value) overview();
    else analyze();
  };
  $("coords").oninput = e => {
    if (heat.getLayers().length || ($("load-province").disabled && !$("find").disabled)) $("province").value = "";
    invalidate();
    if (e.inputType === "insertFromPaste" && $("coords").value.trim()) analyze();
    else message("กดวิเคราะห์พื้นที่เพื่ออัปเดตผลตามพิกัดใหม่");
  };
  $("province").onchange = () => {
    invalidate();
    message("กดโหลด Heat Map เพื่อดูภาพรวมจังหวัด หรือกดวิเคราะห์พื้นที่เพื่อใช้พิกัดที่กรอก");
  };
  $("resolution").onchange = () => {
    const hadPoint = Boolean(point);
    const hadMap = heat.getLayers().length > 0;
    heat.clearLayers();
    HeatCells.describeScale(null);
    if (hadPoint) analyze(false, true);
    else if ($("coords").value.trim()) analyze();
    else if (hadMap || $("province").value) overview();
  };
  $("jd-base").onclick = () => {
    if (!result?.planned_project) return;
    fields.demand.value = result.planned_project.demand_scenarios.base;
    preview();
  };
  $("load-province").onclick = overview;
  $("example").onclick = () => {
    $("province").value = "";
    invalidate();
    $("coords").value = "16.822570, 100.250233";
    analyze(true);
  };
  $("zoom-province").onclick = () => {
    if (!showingProvince) return fitProvince();
    // Distant isolated cells can leave the main cluster only a few pixels wide.
    const bounds = heat.getBounds();
    if (map.getBoundsZoom(bounds,false,[24,24]) < 11) {
      const hottest = heat.getLayers().reduce((a,b) =>
        a.options.fillOpacity >= b.options.fillOpacity ? a : b);
      map.setView(hottest.getBounds().getCenter(),12,{animate:false});
    } else {
      map.fitBounds(bounds,{padding:[12,12],maxZoom:14,animate:false});
    }
    setOverviewMode(false);
  };
  $("center").onclick = () => map.setView(pin.getLatLng(),reportZoom);
  map.on("zoomstart dragstart", () => setOverviewMode(false));
  $("direction").add(new Option("เลือกแนวถนนตามที่สำรวจ",""));
  compass.slice(0,4).forEach((name,i) => $("direction").add(new Option(name+" ↔ "+compass[i+4],String(i))));
  $("direction").onchange = () => {
    for (const side of ["a","b"]) $("access-"+side).value = "unknown";
    previewAccess();
  };
  for (const side of ["a","b"]) {
    for (const [key,label] of Object.entries({unknown:"รอสำรวจ",direct:"เข้าได้โดยตรง",uturn:"ต้องกลับรถ",closed:"เข้าไม่ได้"}))
      $("access-"+side).add(new Option(label,key));
    $("access-"+side).onchange = previewAccess;
    $("turn-"+side).onclick = () => chooseAccess(side);
  }
  $("gate-clear").onclick = clearAccess;
  $("gate-pick").onclick = () => chooseAccess("gate");
  $("gate-here").onclick = () => {pick="gate";setAccessPin({lat:point.lat,lon:point.lon});};
  document.addEventListener("keydown",e => { if (pick && e.key==="Escape") previewAccess(); });
  $("survey").ontoggle = () => {if (!$("survey").open && pick) previewAccess();};
  map.on("click",e => {
  if (ReferenceExport.isSelecting(map)) return;
    if (pick) return setAccessPin({lat:e.latlng.lat,lon:e.latlng.lng});
    if ($("load-province").disabled) return;
    invalidate(true);
    $("coords").value = e.latlng.lat.toFixed(6) + ", " + e.latlng.lng.toFixed(6);
    analyze();
  });
  fields.kwh.addEventListener("input", () => { energyEdited = true; });
  form.oninput = event => {
    if (["kw","cabinets"].includes(event.target.name)) resetSupply();
    preview();
  };
  form.onsubmit = e => e.preventDefault();
  $("use-calibration").onclick = () => {
    const adjusted = calibratedPlan();
    if (adjusted) {
      fields.demand.value = adjusted.sessions;
      preview();
    }
  };
  $("apply").onclick = () => projection && useSpec(projection.recommendation);
  $("reset").onclick = () => {
    if (!result) return;
    fields.demand.value=result.net;
    energyEdited=false;
    fields.kwh.value=result.kwh;
    useSpec(result.recommendation);
  };
  $("download").onclick=download;
  checkCoverage();
  const coords = new URLSearchParams(location.search).get("coords");
  ready();
  if (coords) {
    $("coords").value = coords;
    analyze();
  }
}
init().catch(e => message(e.message,true));
