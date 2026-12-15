// Only mark known gaps. A temporary status failure must leave map loading usable.
window.HeatCoverage = (() => {
  const missing = new Set();
  const controller = new AbortController();
  const timeout = setTimeout(() => controller.abort(), 8000);
  const ready = fetch("/api/heatmap/coverage", {cache:"no-store",signal:controller.signal})
    .then(response => response.ok ? response.json() : null)
    .then(data => {
      for (const name of data?.missing || []) missing.add(name);
    })
    .catch(() => {})
    .finally(() => clearTimeout(timeout));
  const unavailable = province => missing.has(province);
  const notice = name => name + " ยังไม่มีข้อมูล Heat Map จึงยังประเมินดีมานด์ไม่ได้ กรุณาเลือกจังหวัดอื่น";
  const noAnchors = detail => typeof detail === "string" && detail.startsWith("No POI, hot-zone");
  return {ready, unavailable, notice, noAnchors};
})();
