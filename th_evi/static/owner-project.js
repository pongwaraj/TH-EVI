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
  ["bays","ช่องจอดรวม",4,1,200], ["cars","เป้าหมายปีแรก (คัน/วัน)",30,.01,1000,.01],
  ["growth","เติบโตต่อปี (%)",15,0,50,.01], ["energy","หน่วยไฟต่อคัน (kWh)",35,.01,300,.01],
  ["days","วันเปิดต่อปี",365,1,366], ["hours","ชั่วโมงเปิดต่อวัน",24,1,24],
  ["minutes","นาทีจอดต่อคัน",45,1,1440]
]);
addAssumptions("project-finance", [
  ["investment","เงินลงทุน (บาท)",3800000,.01,1000000000,.01],
  ["price","ราคาขาย (บาท/หน่วย)",7.90,.01,100,.01],
  ["cost","ค่าไฟ (บาท/หน่วย)",4,0,100,.01],
  ["fee","แพลตฟอร์ม (% รายรับ)",5,0,100,.01],
  ["upkeep","ค่าดูแล (บาท/ปี)",36000,0,100000000,.01],
  ["rent","ค่าเช่า (บาท/ปี)",0,0,100000000,.01]
]);
function resetProject(point) {
  projectForm.reset();
  $("project-toggle").checked = false;
  projectForm.elements.namedItem("name").value =
    (point.pinName || $("report-site-name").value || reportSiteName(point)).slice(0,48);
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

function updateProjectMode() {
  const active = !$("project-choice").hidden && $("project-toggle").checked;
  projectForm.hidden = !active;
  $("pin-options").hidden = active || !reportSelectionPoint?.pinName;
  if (active) {
    try { projectMap(); }
    catch (e) { $("project-status").textContent = e.message; }
  }
}
$("project-toggle").addEventListener("change", updateProjectMode);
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
  if (!projectForm.reportValidity()) return;
  const status = $("project-status");
  const buttons = [$("report-modal-word"),$("report-modal-pdf")];
  buttons.forEach(b => b.disabled = true);
  try {
    if ($("project-preview").hidden) throw new Error("รอให้ภาพจำลองแสดงก่อนดาวน์โหลด");
    const plan = Object.fromEntries(new FormData(projectForm));
    plan.photo = $("project-preview").src.split(",")[1];
    plan.heatmap = projectMap();
    plan.layer = currentMetric();
    const {lat,lon} = reportSelectionPoint;
    const {province,year,mode,resolution_km} = coordinateHeatmapData();
    const point = {lat,lon,province,year,mode,resolution_km,
      method:new URLSearchParams(location.search).get("method") || "auto"};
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
