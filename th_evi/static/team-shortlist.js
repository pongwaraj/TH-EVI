// Planning page: private selections stay local, shared points come from the server.
const selectedKeys = new Set();
const teamPins = L.layerGroup().addTo(map);
const surveyStates = {
  shortlisted: ["รอสำรวจ", "#1263bb"],
  surveying: ["กำลังสำรวจ", "#bf6100"],
  surveyed: ["สำรวจแล้ว", "#087458"],
  rejected: ["ไม่ดำเนินการต่อ", "#64748b"]
};
let sendingPoints = false;
let teamRequest = 0;
let teamProvince = null;

function teamElement(tag, text, className = "") {
  const node = document.createElement(tag);
  node.className = className;
  node.textContent = text;
  return node;
}

function pointRow(title, detail, action) {
  const row = teamElement("div", "", "list-item point-row");
  const link = teamElement("button", "", "point-link");
  link.type = "button";
  link.append(teamElement("strong", title), teamElement("span", detail));
  link.onclick = action;
  row.append(link);
  return row;
}

function updateSendButtons() {
  $("short-count").textContent = "(" + shortlist.length + "/20)";
  $("send-selected").textContent = "ส่งจุดที่เลือก (" + selectedKeys.size + ")";
  $("send-all").textContent = "ส่งทั้งหมด (" + shortlist.length + ")";
  $("send-selected").disabled = sendingPoints || !selectedKeys.size;
  $("send-all").disabled = $("clear-shortlist").disabled = sendingPoints || !shortlist.length;
}

function renderShortlist() {
  const root = $("shortlist");
  root.replaceChildren();
  if (!shortlist.length) root.append(teamElement("p", "เลือกจุดบน Heat Map แล้วกดเพิ่มลง Shortlist"));
  for (const item of shortlist) {
    const coords = item.lat.toFixed(4) + ", " + item.lon.toFixed(4);
    const row = pointRow(item.province + " · " + coords,
      [item.name, item.spec].filter(Boolean).join(" · ") + (item.dailyKwh == null ? "" : " · " + fmt(item.dailyKwh) + " kWh/วัน"),
      () => map.setView([item.lat, item.lon], 15));
    const check = document.createElement("input");
    check.type = "checkbox";
    check.setAttribute("aria-label", "เลือก " + item.province + " " + coords);
    check.checked = selectedKeys.has(item.key);
    check.onchange = () => {
      if (check.checked) selectedKeys.add(item.key);
      else selectedKeys.delete(item.key);
      updateSendButtons();
    };
    const remove = teamElement("button", "ลบ", "plain-action");
    remove.onclick = () => {
      selectedKeys.delete(item.key);
      shortlist = shortlist.filter(entry => entry !== item);
      saveShortlist();
      renderShortlist();
    };
    check.disabled = remove.disabled = sendingPoints;
    row.prepend(check);
    row.append(remove);
    root.append(row);
  }
  updateSendButtons();
}

function planningSnapshot(point) {
  const { label, spec } = recommendationForPoint(point);
  const province = point.planningProvince || $("province").value;
  const lat = Number(point.lat), lon = Number(point.lon);
  return {
    key: [lat, lon, spec].join(":"), province, lat, lon, label, spec,
    name: (point.pois?.[0] || point.business_areas?.[0] || "").slice(0, 160),
    dailyKwh: point.daily_kwh == null ? null : Number(point.daily_kwh),
    metricLabel: metricLabel(), metricValue: pointMetricValue(point),
    note: evidenceText(point).replace(/<br>/g, " | ").slice(0, 1000)
  };
}

function addToShortlist(point) {
  const item = planningSnapshot(point);
  let message = "บันทึกลง Shortlist แล้ว";
  if (shortlist.some(entry => entry.key === item.key)) message = "จุดนี้อยู่ใน Shortlist แล้ว";
  else if (shortlist.length >= 20) message = "ครบ 20 จุดแล้ว กรุณาลบจุดที่ไม่ใช้ก่อนเพิ่มจุดใหม่";
  else {
    shortlist.unshift(item);
    saveShortlist();
    renderShortlist();
  }
  $("status").textContent = message;
  $("status").className = "status";
}

async function sendTeamPoints(items) {
  if (!items.length || sendingPoints) return;
  const who = recorderName();
  if (!who) {
    $("send-result").textContent = $("status").textContent = "กรุณาใส่ชื่อผู้บันทึกก่อน";
    $("recorded-by").focus();
    return;
  }
  sendingPoints = true;
  renderShortlist();
  $("send-result").textContent = "กำลังส่งให้ทีม…";
  const payload = items.map(item => ({
    province: item.province, lat: item.lat, lon: item.lon, recorded_by: who,
    site_name: item.name || item.province + " " + item.lat.toFixed(4) + ", " + item.lon.toFixed(4),
    recommendation_spec: item.spec, daily_kwh: item.dailyKwh,
    metric_label: item.metricLabel, metric_value: item.metricValue, note: item.note
  }));
  try {
    const resp = await fetch("/api/planning-shortlist/batch", {
      method: "POST", headers: {"Content-Type": "application/json"}, body: JSON.stringify(payload)
    });
    if (!resp.ok) throw new Error();
    const { results } = await resp.json();
    const saved = results.filter(result => result.saved).length;
    items.forEach(item => selectedKeys.delete(item.key));
    const provinces = [...new Set(items.map(item => item.province))];
    $("send-result").textContent = $("status").textContent =
      "เพิ่มให้ทีม " + saved + " จุด · มีอยู่แล้ว " + (results.length - saved) + " จุด · " + provinces.join(", ");
    $("status").className = "status";
    await loadTeamShortlist();
  } catch {
    $("send-result").textContent = $("status").textContent = "ยืนยันผลไม่ได้ ลองส่งอีกครั้งได้ ระบบจะข้ามจุดซ้ำ";
    $("status").className = "status error";
  } finally {
    sendingPoints = false;
    renderShortlist();
  }
}

function saveTeamShortlistPoint(point) {
  return sendTeamPoints([planningSnapshot(point)]);
}

$("send-selected").onclick = () => sendTeamPoints(shortlist.filter(item => selectedKeys.has(item.key)));
$("send-all").onclick = () => sendTeamPoints([...shortlist]);
$("clear-shortlist").onclick = () => {
  if (!confirm("ล้างรายการส่วนตัวทั้งหมด? จุดที่ทีมติดตามจะยังอยู่")) return;
  selectedKeys.clear();
  shortlist = [];
  saveShortlist();
  renderShortlist();
};

function renderTeamShortlist() {
  const root = $("team-shortlist");
  root.replaceChildren();
  teamPins.clearLayers();
  $("team-count").textContent = "(" + teamShortlist.length + ")";
  for (const item of teamShortlist) {
    const [state, color] = surveyStates[item.status] || surveyStates.shortlisted;
    const coords = item.lat.toFixed(5) + ", " + item.lon.toFixed(5);
    const summary = state + " · " + (item.assigned_to || "ยังไม่มอบหมาย");
    const popup = teamElement("div", "");
    const edit = teamElement("button", "มอบหมาย / อัปเดตสถานะ", "plain-action");
    edit.onclick = () => editSurvey(item);
    const date = new Date(item.created_at +
      (/(Z|[+-]\d\d:\d\d)$/.test(item.created_at) ? "" : "Z"));
    const by = "บันทึกโดย " + (item.created_by || "ทีม") + " · " + date.toLocaleDateString("th-TH");
    popup.append(teamElement("strong", item.name), teamElement("div", coords),
      teamElement("div", summary), teamElement("div", by), teamElement("div", item.zone || ""), edit);
    const icon = L.divIcon({className:"team-marker", iconSize:[24,24], iconAnchor:[12,28],
      popupAnchor:[0,-28], html:'<div class="team-pin" style="--pin:' + color + '"></div>'});
    const marker = L.marker([item.lat, item.lon], {icon, title: item.name + " · " + summary})
      .bindPopup(popup).addTo(teamPins);
    const row = pointRow(item.name, summary, () => {
      $("show-team").checked = true;
      teamPins.addTo(map);
      map.setView([item.lat,item.lon], 16, {animate:false});
      marker.openPopup();
    });
    row.firstChild.append(teamElement("span", coords), teamElement("span", by));
    const assign = teamElement("button", "แก้ไข", "plain-action");
    assign.onclick = edit.onclick;
    row.append(assign);
    row.style.borderLeft = "4px solid " + color;
    root.append(row);
  }
}

async function loadTeamShortlist() {
  const province = $("province").value;
  const request = ++teamRequest;
  if (province !== teamProvince) {
    teamProvince = province;
    teamShortlist = [];
    renderTeamShortlist();
    $("team-state").textContent = "กำลังโหลดจุดของทีม…";
  }
  try {
    const resp = await fetch("/api/planning-shortlist?province=" + encodeURIComponent(province), {cache:"no-store"});
    if (!resp.ok) throw new Error();
    const { sites } = await resp.json();
    if (request !== teamRequest || province !== $("province").value) return;
    if (JSON.stringify(teamShortlist) !== JSON.stringify(sites)) {
      teamShortlist = sites;
      renderTeamShortlist();
    }
    $("team-state").textContent = province + (sites.length ? " · อัปเดตทุก 30 วินาที" : " · ยังไม่มีจุดที่ติดตาม");
  } catch {
    if (request === teamRequest) $("team-state").textContent = "โหลดข้อมูลล่าสุดไม่ได้ กรุณาโหลดรายการทีมใหม่";
  }
}

function editSurvey(item) {
  $("survey-form").dataset.id = item.id;
  $("survey-title").textContent = item.name;
  $("survey-owner").value = item.assigned_to || "";
  $("survey-status").value = item.status;
  $("survey-error").textContent = "";
  $("survey-editor").showModal();
}

for (const [key,[label]] of Object.entries(surveyStates)) $("survey-status").add(new Option(label,key));
$("survey-cancel").onclick = () => $("survey-editor").close();
$("survey-form").onsubmit = async event => {
  event.preventDefault();
  const dialog = $("survey-editor");
  $("survey-save").disabled = true;
  $("survey-cancel").disabled = true;
  try {
    const response = await fetch("/api/planning-shortlist/" + $("survey-form").dataset.id, {
      method:"PATCH", headers:{"Content-Type":"application/json"},
      body: JSON.stringify({assigned_to:$("survey-owner").value.trim(), status:$("survey-status").value})
    });
    if (!response.ok) throw new Error();
    dialog.close();
    await loadTeamShortlist();
  } catch {
    $("survey-error").textContent = "บันทึกไม่สำเร็จ กรุณาลองอีกครั้ง";
  } finally {
    $("survey-save").disabled = $("survey-cancel").disabled = false;
  }
};
$("show-team").onchange = () => $("show-team").checked ? teamPins.addTo(map) : map.removeLayer(teamPins);
$("refresh-team").onclick = loadTeamShortlist;
window.setInterval(() => { if (!document.hidden) loadTeamShortlist(); }, 30000);
document.addEventListener("visibilitychange", () => { if (!document.hidden) loadTeamShortlist(); });
