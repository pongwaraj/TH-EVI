"use strict";
// Auxiliary layer, separate from the heat raster used by Word.
window.TrafficLayer = function(map) {
  const box = document.getElementById("traffic-layer");
  const toggle = box.querySelector("input"), status = box.querySelector("small");
  const layer = L.layerGroup();
  let data, generation = 0;
  async function update() {
    const id = ++generation;
    layer.remove();
    status.textContent = "";
    if (!toggle.checked || box.hidden) return;
    try {
      if (!data) {
        status.textContent = "กำลังโหลดแนวถนน…";
        const response = await fetch("/api/traffic/chiang-mai");
        if (!response.ok) throw Error();
        data = await response.json();
      }
      if (id !== generation) return;
      layer.clearLayers();
      function label(text) {
        const node = document.createElement("span");
        node.textContent = text;
        return node;
      }
      for (const r of data.roads) {
        L.polyline(r.tracks, {color:r.agency==="DOH" ? "#0f5294" : "#146c57", weight:3,
          dashArray:"6 5", opacity:.85, interactive:false}).addTo(layer);
      }
      for (const c of data.counters) {
        L.circleMarker([c.lat,c.lon], {radius:6,color:"white",weight:2,fillColor:"#0f5294",
          fillOpacity:1,bubblingMouseEvents:false}).bindPopup(label(
          "ทล. "+c.route+" ตอน "+c.section+" กม. "+c.km+" · "+c.aadt.toLocaleString("en-US")+
          " คัน/วัน ปี "+data.year_be+" · พิกัดประมาณจากหลักกิโลเมตร")).addTo(layer);
      }
      layer.addTo(map);
      status.textContent = "เส้นประแสดงแนวถนนโดยประมาณ · น้ำเงิน ทล. · เขียว ทช. · ประมาณตำแหน่งจุดนับได้ " +
        data.counters.length + " จุด";
    } catch {
      if (id === generation) {
        toggle.checked = false;
        status.textContent = "โหลดแนวถนนไม่สำเร็จ กรุณาลองอีกครั้ง";
      }
    }
  }
  toggle.addEventListener("change",update);
  return active => {
    box.hidden = !active;
    if (!active) toggle.checked = false;
    update();
  };
};
