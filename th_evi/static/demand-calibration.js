/* Same legacy comparison in the site popup and the executive scenario editor. */
window.THEVICalibration = (curve, kw) => {
  if (!curve || !(kw >= curve.min_kw && kw <= curve.max_kw)) return null;
  const value = curve.legacy * Math.exp(curve.intercept + curve.slope * Math.log(kw / curve.reference_kw));
  if (!Number.isFinite(value)) return null;
  const sessions = Number(value.toFixed(2));
  return {sessions, text: "โมเดลพิกัดเชียงใหม่ · DC " + kw + " kW รวม · จาก " + curve.legacy +
    " เป็น " + sessions + " ครั้ง/วัน หลังปรับเทียบจาก 3 สถานี (ทดลอง ปี 2569 ก่อนจำกัดกำลังให้บริการ)"};
};
