const projectForm = $("project-form");
function addAssumptions(group, fields) {
  for (const [name, title, value, min, max, step = 1] of fields) {
    const label = document.createElement("label");
    label.textContent = title;
    const input = document.createElement("input");
    Object.assign(input, {name, type:"number", defaultValue:value, min, max, step, required:true});
    label.append(input);
    $(group).append(label);
  }
}
addAssumptions("project-equipment", [
  ["kw","กำลังต่อตู้ (kW)",120,1,1000], ["cabinets","จำนวนตู้",2,1,99],
  ["bays","ช่องจอดรวม",4,1,200], ["cars","เป้าหมายปีแรก (คัน/วัน)","",.01,1000,.01],
  ["growth","เติบโตต่อปี (%)",15,0,50,.01], ["energy","หน่วยไฟต่อคัน (kWh)",35,.01,300,.01],
  ["days","วันเปิดต่อปี",365,1,366], ["hours","ชั่วโมงเปิดต่อวัน",24,1,24],
  ["minutes","นาทีจอดต่อคัน",45,1,1440]
]);
addAssumptions("project-finance", [
  ["investment","เงินลงทุน (บาท)","",.01,1000000000,.01],
  ["price","ราคาขาย (บาท/หน่วย)",7.90,.01,100,.01],
  ["cost","ค่าไฟ (บาท/หน่วย)",4,0,100,.01],
  ["fee","แพลตฟอร์ม (% รายรับ)",5,0,100,.01],
  ["upkeep","ค่าดูแล (บาท/ปี)",36000,0,100000000,.01],
  ["rent","ค่าเช่า (บาท/ปี)",0,0,100000000,.01]
]);
function resetProject(point) {
  projectForm.reset();
  clearTimeout(summaryTimer);
  clearTimeout(estimateTimer);
  ++summaryVersion;
  ++estimateVersion;
  edited.clear();
  suggestedTarget = null;
  $("target-warning").textContent = "";
  $("project-extra").open = $("project-audit").open = false;
  for (const id of ["project-summary","price-source","visit-source"]) $(id).textContent = "";
  const coords = Number(point.lat).toFixed(7)+", "+Number(point.lon).toFixed(7);
  field("address").value = (point.address || $("province").value+" • พิกัด "+coords).slice(0,85);
  const area = point.districts?.[0] || "";
  const district = area === "Phayao city and lakefront" ? "เมืองพะเยาและริมกว๊าน" :
    (/[ก-๙]/.test(area) ? area : "");
  field("location").value = ("จุดติดตั้งใน"+(district ? "ย่าน"+district+" " : "")+"จังหวัด"+$("province").value+
    (point.category ? " ประเภท"+point.category : "")+
    " กลุ่มเป้าหมายคือผู้มาติดต่อในพื้นที่และผู้ใช้รถไฟฟ้าที่เดินทางผ่าน").slice(0,175);
  field("rationale").value = "แผนนี้อาศัยการเปิดให้บุคคลทั่วไปเข้าชาร์จ การติดป้ายทางเข้า และการแสดงตำแหน่งสถานีในแอปค้นหาจุดชาร์จ";
  projectForm.elements.namedItem("name").value =
    (/^[-0-9., ]+$/.test(point.pinName) ? "" : point.pinName || reportSiteName(point)).slice(0,48);
  $("project-status").textContent = "";
  for (const id of ["project-preview","project-map"]) {
    $(id).hidden = true;
    $(id).removeAttribute("src");
  }
}

function projectMap() {
  if (!coordinateHeatmapData() || !heatmapLayer.getLayers().length)
    throw new Error("โหลด Heat Map ของพื้นที่นี้ก่อนสร้างรายงาน");
  const data = ProposalHeatmap.capture(map,heatmapLayer,reportSelectionPoint,{},true).png_base64;
  $("project-map").src = "data:image/jpeg;base64," + data;
  $("project-map").hidden = false;
  return data;
}

const field = name => projectForm.elements.namedItem(name);
const edited = new Set();
let suggestedTarget=null;
let summaryVersion=0, estimateVersion=0, summaryTimer, estimateTimer, packages;
const powerMenu = document.createElement("select");
powerMenu.name = "kw";
for (const kw of [30,60,80,120,150,180,240,360,480]) {
  powerMenu.add(new Option(kw+" kW",kw,kw===120,kw===120));
}
field("kw").replaceWith(powerMenu);
for (const name of ["kw","cabinets","cars","investment"]) {
  $("project-main").append(field(name).closest("label"));
}
function planValues() {
  return Object.fromEntries(new FormData(projectForm));
}
function planPoint() {
  const {lat,lon} = reportSelectionPoint;
  const {province,year,mode,resolution_km} = coordinateHeatmapData();
  return {lat,lon,province,year,mode,resolution_km,
    method:new URLSearchParams(location.search).get("method") || "auto"};
}
async function jsonPost(path, body) {
  const response = await fetch(path, {method:"POST",headers:{"Content-Type":"application/json"},body:JSON.stringify(body)});
  const result = await response.json();
  if (!response.ok) throw new Error(typeof result.detail==="string" ? result.detail : "ตรวจสอบข้อมูลเพิ่มเติม");
  return result;
}
async function suggestPrice() {
  packages ??= fetch("/api/owner-project/packages").then(r=>r.ok?r.json():[]).catch(()=>[]);
  const list = await packages;
  const p = planValues();
  const match = list.find(r=>r.kw===+p.kw && r.bays===+p.bays &&
    r.bays===+p.cabinets*(r.kw===30?1:2));
  if (!edited.has("investment")) field("investment").value = match?.investment ?? "";
  $("price-source").textContent = p.bays+" ช่องจอด · "+(match ?
    "ราคาอ้างอิง SINEXCEL "+match.code+" "+match.investment.toLocaleString()+" บาท ตรวจสอบกับใบเสนอราคาก่อนส่ง" :
    "กรอกงบตามใบเสนอราคา ยังไม่มีแพ็กเกจตรงสเปก");
  scheduleSummary();
}
function showMarketSources(result, market) {
  const d = market?.diversion;
  if (!d) return;
  const a = result.assumptions;
  const ring = market.rings.at(-1);
  const routes = a.rival_routes;
  const lines = [
    "แบบจำลองรายจุด • รัศมี "+ring.radius+" กม. จัดสรรรถ BEV ตามประชากรประมาณ "+Math.round(ring.bev)+" คัน",
    "ฐานประชากร "+market.population_bev.toFixed(1)+" คัน · รถผ่านทางใช้ BEV "+(100*market.through_bev_share).toFixed(2)+"% "+(market.origin_mix_used?"จากสัดส่วนต้นทางจำลอง":"ตามทะเบียนจังหวัด"),
    "ผู้มาติดต่อที่เพิ่มหลังตัดซ้ำและจำกัดกำลังรองรับ "+market.destination_served.toFixed(2)+" ครั้ง/วัน",
    "รถผ่านจุดนับ "+a.flow.toLocaleString()+" คัน/วัน คิดฝั่งเข้าถึง "+(a.direction*100).toFixed(0)+"%",
    "ก่อนแบ่งสถานี • ท้องถิ่น "+ring.resident_visits.toFixed(2)+" ผ่านทาง "+market.through_visits.toFixed(2)+" ท่องเที่ยว "+market.visitor_visits.toFixed(2)+" ครั้ง/วัน",
    "คาดว่าเข้าชาร์จ • ท้องถิ่น "+d.local.toFixed(2)+" ผ่านทาง "+d.through.toFixed(2)+" ท่องเที่ยว "+d.visitor.toFixed(2)+" ครั้ง/วัน",
    routes.mode==="balanced" ? "รถผ่านทางและนักท่องเที่ยวใช้ระยะขับรถไปและกลับเฉลี่ยน้ำหนักเท่ากัน" : "การแบ่งรถผ่านทางขึ้นกับระยะที่เลือก",
    "หากไม่มีโครงการ รถกลุ่มนี้อาจเลือกสถานีต่อไปนี้ (ครั้ง/วัน ตามแบบจำลอง)"
  ];
  for (const item of [...d.stations].sort((a,b)=>b.visits-a.visits)) {
    lines.push(item.network+" • "+item.name+"  "+item.visits.toFixed(3));
  }
  lines.push("ทางเลือกอื่นรวมสถานีนอกกลุ่ม "+(d.outside+d.other_stations).toFixed(3)+" ครั้ง/วัน");
  if (market.cold_panel) {
    const panel = market.cold_panel;
    const variants = Object.values(panel.leave_one_out);
    lines.push("","กรณีทดลองจาก 3 สถานีเชียงใหม่ • ก่อนสอบเทียบ "+panel.raw.toFixed(2)+
      " หลังสอบเทียบ "+panel.candidate.toFixed(2)+" ครั้ง/วัน",
      "เมื่อเว้นทีละสถานี "+Math.min(...variants).toFixed(2)+"–"+Math.max(...variants).toFixed(2)+
      " ครั้ง/วัน ยังไม่มีผลตรวจจากยอดจริงในพะเยา จึงแสดงแยกจากเป้าหมาย");
  }
  $("source-audit").textContent = lines.join("\n");
  $("project-audit").hidden = false;
}
function suggestVisits() {
  $("customer-mix").textContent = "";
  $("project-audit").hidden = true;
  clearTimeout(estimateTimer);
  suggestedTarget = null;
  if (!edited.has("rationale")) field("rationale").value = "แผนนี้อาศัยการเปิดให้บุคคลทั่วไปเข้าชาร์จ การติดป้ายทางเข้า และการแสดงตำแหน่งสถานีในแอปค้นหาจุดชาร์จ";
  const version = ++estimateVersion;
  if (!edited.has("cars")) field("cars").value = "";
  $("visit-source").textContent = "กำลังประเมินรถเข้าชาร์จจากหมุด…";
  $("visit-source").setAttribute("aria-busy","true");
  estimateTimer = setTimeout(async()=>{
    try {
      const p = planValues();
      const req = THEVISiteForecast.payload(planPoint());
      if (!req.public_access_assumed) throw new Error();
      Object.assign(req.station, {guns:+p.bays, total_site_kw:p.kw*p.cabinets,
        max_kw_per_gun:+p.kw, operating_hours:+p.hours,
        mean_active_kw:Math.min(req.station.mean_active_kw,+p.kw),
        demand_in_open_hours_share:p.hours/24});
      req.average_session_kwh = +p.energy;
      if (req.market && !req.road_groups) Object.assign(req.market, {
        venue:$("survey-venue").value,
        members:Number($("survey-members").value),
        monthly_visits:Number($("survey-monthly").value),
        member_overlap:$("survey-member-overlap").value===""?1:Number($("survey-member-overlap").value)/100,
        venue_hint:(p.name+" "+(reportSelectionPoint.category||"")).slice(0,200),
        regular_share:$("survey-regular").value===""?null:Number($("survey-regular").value)/100,
        origin_mix:$("origin-mode").value==="auto",
        local_bev:$("survey-bev").value===""?null:Number($("survey-bev").value),
        destination_cars:Number($("survey-cars").value),
        destination_rate:Number($("survey-rate").value)/100,
        destination_overlap:$("survey-duplicate").value===""?1:Number($("survey-duplicate").value)/100
      });
      const r = await jsonPost("/api/charging-demand/site-preview",req);
      if (version!==estimateVersion) return;
      const row = r.scenarios?.[0];
      const visits = row?.market && r.market_basis?.includes_traffic && !req.road_groups
        ? row.market.station_visits : row?.estimated_charging_visits_per_day;
      if (!r.estimate_available || !Number.isFinite(visits) || visits<=0) throw new Error();
      const target = Math.min(Math.round(visits*100),Math.floor(Math.min(p.bays*p.hours*60/p.minutes,p.kw*p.cabinets*p.hours/p.energy)*100))/100;
      if (target<=0) throw new Error();
      if (r.market_basis?.includes_traffic && !req.road_groups) showMarketSources(r,row.market);
      const mix = row.market?.session_mix;
      if (mix && !req.road_groups) {
        const regular = Math.round(target*100*mix.regular/mix.total)/100;
        const note = mix.basis==="manual" ? "ตามสัดส่วนที่กรอก" :
          mix.basis==="meta_mall_proxy" ? "อ้างอิง Meta Mall 706 จาก 1,210 ครั้ง" :
          "สมมติ 45% ของยอดท้องถิ่น"+(["office","cooperative","market","residential"].includes(mix.venue)?" และยอดผู้มาติดต่อสุทธิ":"");
        $("customer-mix").textContent = mix.label+" • ประมาณการชาร์จจากลูกค้าประจำ "+regular.toFixed(2)+
          " และขาจร "+(target-regular).toFixed(2)+" ครั้ง/วัน\n"+note+" • ผู้ใช้ประจำเพิ่มสุทธิ "+mix.member_served.toFixed(2)+" ครั้ง/วัน • คิดจากยอดโมเดล";
      } else {
        $("customer-mix").textContent = "ยังไม่มีข้อมูลแยกกลุ่มสำหรับโมเดลนี้";
      }
      suggestedTarget = target;
      if (!edited.has("cars")) field("cars").value = target;
      const split = row.market?.accounting && r.market_basis?.includes_traffic && !req.road_groups
        ? " จากฐานก่อนแบ่งสถานี "+row.market.accounting.gross.toFixed(2)+" ครั้ง/วัน รวมผลการแข่งขันแล้ว" : "";
      $("visit-source").textContent = "โมเดลรายจุดเสนอ "+target+" คัน/วัน"+split;
      if (!edited.has("rationale")) field("rationale").value =
        "แบบจำลองรายจุดประเมินไว้ "+target+" คันต่อวัน แผนนี้อาศัยการเปิดให้บุคคลทั่วไปเข้าชาร์จ ติดป้ายทางเข้า และแสดงสถานีในแอปค้นหาจุดชาร์จ";
      scheduleSummary();
    } catch (err) {
      if (version===estimateVersion) $("visit-source").textContent = err.message==="Regular share below the confirmed member contribution" ?
        "สัดส่วนประจำต่ำกว่ายอดสมาชิกที่เพิ่ม กรุณาแก้สมมติฐาน" :
        "ยังไม่มีค่าประเมินรายจุด กรุณากรอกเป้าหมายและตรวจเหตุผลในสมมติฐานเพิ่มเติม";
    } finally {
      if (version===estimateVersion) {
        $("visit-source").setAttribute("aria-busy","false");
        if ($("project-status").textContent==="รอผลประเมินรายจุดก่อนดาวน์โหลด") $("project-status").textContent="";
      }
    }
  },350);
}
function scheduleSummary() {
  clearTimeout(summaryTimer);
  const version = ++summaryVersion;
  const box = $("project-summary");
  $("grid-audit").textContent = "";
  const plan = planValues();
  $("target-warning").textContent = suggestedTarget && +plan.cars > suggestedTarget ?
    "เป้าหมายสูงกว่าค่าประเมินรายจุด "+(+plan.cars/suggestedTarget).toFixed(1)+" เท่า โปรดทบทวนเหตุผลในสมมติฐานเพิ่มเติมก่อนส่งลูกค้า" : "";
  if (!(+plan.cars>0 && +plan.investment>0)) {
    box.textContent = "กรอกเป้าหมายและเงินลงทุนเพื่อดูผลคำนวณ";
    return;
  }
  box.textContent = "กำลังคำนวณ…";
  summaryTimer = setTimeout(async()=>{
    try {
      const r = await jsonPost("/api/owner-project/preview", {point:planPoint(),
        plan:{...plan,name:plan.name.trim()||"ตัวอย่าง",photo:"",heatmap:"",layer:currentMetric()}});
      if (version!==summaryVersion) return;
      if (r.grid_gross != null && r.grid_penalty != null && r.net != null) {
        $("grid-audit").textContent = "แผนที่ • จราจร "+(r.grid_flow?.toLocaleString() ?? "ไม่ระบุ")+
          " คัน/วัน ฐาน "+r.grid_gross+" หักการแข่งขัน "+r.grid_penalty+" สุทธิ "+r.net+" ครั้ง/วัน ใช้คัดกรองแยกจากแบบจำลองรายจุด";
      }
      box.textContent = [
        "ฐานสุทธิจากแผนที่ "+(r.net==null?"ไม่มีข้อมูล":r.net+" ครั้ง/วัน")+
          (r.share==null?"":" · เป้าหมายเทียบฐานนี้ "+r.share+"% (ใช้เปรียบเทียบเท่านั้น)"),
        "รายรับปีแรก "+r.revenue+" บาท · เงินสดสุทธิ "+r.cash+" บาท",
        r.payoff,
        "สมมติฐาน • "+plan.energy+" หน่วย/คัน ขาย "+plan.price+" บาท ค่าไฟ "+plan.cost+" บาท/หน่วย แพลตฟอร์ม "+plan.fee+"% เติบโต "+plan.growth+"% ต่อปี",
        r.capacity
      ].join("\n");
    } catch(e) {
      if (version===summaryVersion) box.textContent = e.message;
    }
  },320);
}
function startProject() {
  try { projectMap(); } catch(e) { $("project-status").textContent = e.message; }
  suggestPrice();
  suggestVisits();
  scheduleSummary();
}
projectForm.addEventListener("input",event=>{
  if (event.target.id==="origin-mode" || event.target.id.startsWith("survey-")) {
    suggestVisits();
    scheduleSummary();
    return;
  }
  const name = event.target.name;
  if (!name) return;
  edited.add(name);
  if (name==="name") $("report-site-name").value = field("name").value;
  if (["kw","cabinets"].includes(name)) {
    field("bays").value = +field("cabinets").value*(+field("kw").value===30?1:2);
    if (!edited.has("investment")) field("investment").value = "";
  }
  if (["kw","cabinets","bays"].includes(name)) suggestPrice();
  if (["name","kw","cabinets","bays","hours","energy","minutes"].includes(name)) suggestVisits();
  scheduleSummary();
});

projectForm.addEventListener("submit", event => event.preventDefault());
$("project-image").addEventListener("change", async event => {
  const field = event.target, file = field.files[0], preview = $("project-preview");
  preview.hidden = true;
  preview.removeAttribute("src");
  $("project-status").textContent = "";
  if (!file) return;
  try {
    if (!["image/png","image/jpeg"].includes(file.type) || file.size > 12*1024*1024)
      throw new Error();
    const image = await createImageBitmap(file);
    if (field.files[0] !== file) { image.close(); return; }
    const canvas = document.createElement("canvas");
    canvas.width = 1440;
    canvas.height = 810;
    const ctx = canvas.getContext("2d");
    ctx.fillStyle = "white";
    ctx.fillRect(0,0,1440,810);
    const scale = Math.min(1440/image.width,810/image.height);
    const w = image.width*scale, h = image.height*scale;
    ctx.drawImage(image,(1440-w)/2,(810-h)/2,w,h);
    image.close();
    preview.src = canvas.toDataURL("image/jpeg",.9);
    preview.hidden = false;
  } catch {
    field.value = "";
    $("project-status").textContent = "กรุณาเลือกภาพ JPG หรือ PNG ที่เปิดได้ ขนาดไม่เกิน 12 MB";
  }
});

async function exportProject(fmt) {
  if ($("project-extra").querySelector(":invalid")) $("project-extra").open = true;
  if (!projectForm.reportValidity()) return;
  if ($("visit-source").getAttribute("aria-busy")==="true") {
    $("project-status").textContent = "รอผลประเมินรายจุดก่อนดาวน์โหลด";
    return;
  }
  const status = $("project-status");
  const buttons = [$("report-modal-word"),$("report-modal-pdf")];
  buttons.forEach(b => b.disabled = true);
  try {
    if ($("project-preview").hidden) throw new Error("รอให้ภาพจำลองแสดงก่อนดาวน์โหลด");
    const plan = planValues();
    plan.photo = $("project-preview").src.split(",")[1];
    plan.heatmap = projectMap();
    plan.layer = currentMetric();
    const point = planPoint();
    status.textContent = "กำลังสร้างรายงาน…";
    const response = await fetch("/api/owner-project."+fmt, {method:"POST",
      headers:{"Content-Type":"application/json"},body:JSON.stringify({plan,point})});
    if (!response.ok) {
      const {detail} = await response.json().catch(()=>({}));
      throw new Error(typeof detail === "string" ? detail : "กรุณาตรวจสอบข้อมูลและภาพอีกครั้ง");
    }
    const a = document.createElement("a");
    a.href = URL.createObjectURL(await response.blob());
    a.download = plan.name+"-แผนลงทุน."+fmt;
    a.click();
    setTimeout(()=>URL.revokeObjectURL(a.href),30000);
    status.textContent = "สร้างรายงานเรียบร้อยแล้ว";
  } catch (e) { status.textContent = e.message; }
  finally { buttons.forEach(b => b.disabled = false); }
}
