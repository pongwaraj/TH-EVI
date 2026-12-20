/* One comparison for both workspaces. Never persist a selection across locations. */
window.THEVIVenueOptions = (select, curve, previous) => {
  select.replaceChildren();
  if (!curve?.labels) return;
  for (const [key, label] of Object.entries(curve.labels)) select.add(new Option(label, key));
  select.value = Object.hasOwn(curve.labels, previous) ? previous : curve.group;
};

window.THEVICalibration = (curve, kw, group = curve?.group) => {
  if (!curve || !(kw >= curve.min_kw && kw <= curve.max_kw)) return null;
  const value = curve.legacy * Math.exp(curve.intercept + curve.slope * Math.log(kw / curve.reference_kw));
  if (!Number.isFinite(value)) return null;
  const shift = curve.offsets?.[group];
  const sessions = Number((value * Math.exp(shift ?? 0)).toFixed(2));
  const basis = shift != null ? "ตามประเภททำเล " + sessions + " ครั้ง/วัน (อ้างอิง 1 สถานี)" :
    group && group !== "power" ? "กลุ่มนี้ยังไม่มีข้อมูลชาร์จจริง จึงใช้ค่าตามกำลังไฟ" : "";
  return {sessions, text: "เชียงใหม่ · DC " + kw + " kW รวม · โมเดลพิกัด " + curve.legacy +
    " · ตามกำลังไฟ " + value.toFixed(2) + " ครั้ง/วัน · " + basis +
    " (ทดลอง ปี 2569 ก่อนจำกัดกำลังให้บริการ)"};
};
