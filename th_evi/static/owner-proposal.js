window.OwnerProposal = (() => {
  const numericFields = [
    ["bays", "ช่องจอดชาร์จ", 10, 1, 100, 1],
    ["total_kw", "กำลังรวม (kW)", 720, .01, 10000, .01],
    ["term_years", "ระยะข้อเสนอ (ปี)", 15, 1, 30, 1],
    ["rent_per_bay_month", "ค่าเช่า (บาท/ช่อง/เดือน)", 3500, 0, 1000000, .01],
    ["rent_increase_pct", "ปรับค่าเช่าขึ้น (%)", 10, 0, 100, .01],
    ["rent_interval_years", "ปรับค่าเช่าทุก (ปี)", 3, 1, 30, 1],
    ["gp_per_kwh", "GP (บาท/kWh)", .8, 0, 100, .0001],
    ["first_year_sessions_per_day", "ปีแรก (ครั้งชาร์จ/วัน)", "", .01, 10000, .01],
    ["growth_pct", "การชาร์จเพิ่มต่อปี (%)", 10, 0, 100, .01],
    ["kwh_per_session", "พลังงาน (kWh/ครั้ง)", 27, .01, 500, .01],
    ["days_per_year", "วันให้บริการต่อปี", 365, 1, 365, 1],
  ];
  const dialog = document.createElement("dialog");
  dialog.className = "owner-proposal";
  dialog.setAttribute("aria-labelledby", "proposal-heading");
  dialog.innerHTML = `<h2 id="proposal-heading">Proposal เจ้าของพื้นที่</h2>
    <p data-location></p>
    <form>
      <div class="proposal-fields">
        <label class="proposal-site-name">ชื่อทำเล<input name="site_name" maxlength="120" required></label>
        ${numericFields.map(([name, label, value, min, max, step]) => `<label>${label}<input type="number" name="${name}" value="${value}" min="${min}" max="${max}" step="${step}" required></label>`).join("")}
      </div>
      <p>กรอกจำนวนครั้งชาร์จตามสมมติฐานของโครงการเพื่อคำนวณผลตอบแทน</p>
      <div class="proposal-actions">
        <button type="submit">ดูตัวอย่าง</button>
        <button type="button" data-download disabled>ดาวน์โหลด Word</button>
        <button type="button" data-close>ปิด</button>
      </div>
    </form>
    <p role="status"></p><div class="proposal-preview"></div>`;
  document.body.append(dialog);
  const form = dialog.querySelector("form");
  const status = dialog.querySelector('[role="status"]');
  const preview = dialog.querySelector(".proposal-preview");
  const download = dialog.querySelector("[data-download]");
  let site;
  let heatmap;
  let reviewed;
  let revision = 0;

  function invalidate() {
    revision += 1;
    reviewed = null;
    download.disabled = true;
    preview.replaceChildren();
    status.textContent = "";
  }

  async function send(path, body) {
    const response = await fetch(`/api/owner-proposals/${path}`, {
      method: "POST", headers: {"Content-Type": "application/json"}, body,
    });
    if (!response.ok) {
      const data = await response.json().catch(() => ({}));
      const field = Array.isArray(data.detail) ? data.detail[0]?.loc?.at(-1) : null;
      const label = numericFields.find(([name]) => name === field)?.[1];
      throw new Error(label ? `โปรดตรวจค่า ${label}` : "ระบบจัดทำข้อเสนอไม่สำเร็จ โปรดลองอีกครั้ง");
    }
    return response;
  }

  const money = new Intl.NumberFormat("th-TH", {minimumFractionDigits: 2, maximumFractionDigits: 2});
  function render(result) {
    const table = document.createElement("table");
    function row(section, values, tag = "td") {
      const tr = section.insertRow();
      for (const value of values) {
        const cell = document.createElement(tag);
        if (tag === "th") cell.scope = "col";
        cell.textContent = value;
        tr.append(cell);
      }
    }
    row(table.createTHead(), ["ปี", "ครั้ง/วัน", "kWh/ปี", "GP/ปี (บาท)", "ค่าเช่า/ปี (บาท)"], "th");
    const body = table.createTBody();
    for (const year of result.rows) row(body, [year.year, year.sessions_per_day,
      Number(year.annual_kwh).toLocaleString("th-TH"), money.format(year.annual_gp), money.format(year.annual_rent)]);
    row(table.createTFoot(), ["รวม", "", "", money.format(result.total_gp), money.format(result.total_rent)]);
    preview.replaceChildren(table);
  }

  form.addEventListener("input", invalidate);
  dialog.addEventListener("close", invalidate);
  dialog.querySelector("[data-close]").addEventListener("click", () => dialog.close());
  form.addEventListener("submit", async event => {
    event.preventDefault();
    invalidate();
    const current = revision;
    const body = JSON.stringify({...site, ...Object.fromEntries(new FormData(form))});
    status.textContent = "กำลังคำนวณผลตอบแทน…";
    try {
      const result = await (await send("preview", body)).json();
      if (current !== revision) return;
      render(result);
      reviewed = body;
      download.disabled = false;
      status.textContent = "ประมาณการผลตอบแทนเจ้าของพื้นที่ก่อนภาษี";
    } catch (error) {
      if (current === revision) status.textContent = error.message;
    }
  });
  download.addEventListener("click", async () => {
    if (!reviewed) return;
    const current = revision;
    download.disabled = true;
    status.textContent = "กำลังจัดทำไฟล์ Word…";
    try {
      const response = await send("download.docx", JSON.stringify({...JSON.parse(reviewed), heatmap}));
      const blob = await response.blob();
      if (current !== revision) return;
      const link = document.createElement("a");
      link.href = URL.createObjectURL(blob);
      link.download = "Proposal-" + JSON.parse(reviewed).site_name.replace(/[<>:"/\\|?*]/g, "-") + ".docx";
      link.click();
      setTimeout(() => URL.revokeObjectURL(link.href), 1000);
      status.textContent = "ไฟล์ Word พร้อมดาวน์โหลด";
    } catch (error) {
      if (current === revision) status.textContent = error.message;
    } finally {
      if (current === revision) download.disabled = false;
    }
  });

  return {open(point, snapshot) {
    const {site_name, ...location} = point;
    site = location;
    heatmap = snapshot;
    form.reset();
    invalidate();
    form.elements.site_name.value = site_name.slice(0, 120);
    dialog.querySelector("[data-location]").textContent = `${site.province} ${site.lat.toFixed(6)}, ${site.lon.toFixed(6)}`;
    dialog.showModal();
  }};
})();
