window.HeatCells = (() => {
  const HEAT_COLORS = [
    { at: 0.30, color: "#fff3bf" },
    { at: 0.45, color: "#ffd166" },
    { at: 0.60, color: "#f8961e" },
    { at: 0.75, color: "#ef476f" },
    { at: 0.90, color: "#b5179e" },
    { at: 1.00, color: "#7b2cbf" }
  ];
  const HEATMAP_MIN_VISIBLE_INTENSITY = 0.30;
  // Display only. Keep the original palette and cutoffs above 30%.
  function minimum(data, point) {
    if (point?.corridor) return Number.EPSILON;
    if (point?.san_sai_tambon) return 0.10;
    return ["phayao", "พะเยา"].includes(String(data?.province).trim().toLowerCase())
      ? 0.10 : HEATMAP_MIN_VISIBLE_INTENSITY;
  }

  function describeScale(data) {
    const note = document.getElementById("province-scale");
    if (!note) return;
    if (data?.points?.some(p => p.corridor)) {
      note.hidden = false;
      note.textContent = "สีฟ้าอ่อนแสดงจุดพักระหว่างเมืองที่มีคะแนนต่ำกว่า 30% ของค่าสูงสุดในจังหวัด คลิกเพื่อดูข้อมูลจราจร";
      return;
    }
    if (data?.points?.some(p => p.san_sai_tambon)) {
      note.hidden = false;
      note.textContent = "สันทราย · สีฟ้าอ่อนแสดงความเข้ม 10% ถึงต่ำกว่า 30% ของค่าสูงสุดในจังหวัด ใช้คัดกรองพื้นที่";
      return;
    }
    note.hidden = minimum(data) >= HEATMAP_MIN_VISIBLE_INTENSITY;
    note.textContent = note.hidden ? "" :
      "พะเยา · สีใช้เทียบภายในพื้นที่เท่านั้น สีฟ้าอ่อนแสดงความเข้ม 10–ต่ำกว่า 30% ไม่ใช่จำนวนรถต่อวัน";
  }

  function lowBand(intensity) {
    return {fillColor: "#77bce5", fillOpacity: 0.30 + (intensity - 0.10) * 0.9};
  }

  function colorForIntensity(intensity) {
    const normalized = Math.max(HEATMAP_MIN_VISIBLE_INTENSITY, Math.min(1, Number(intensity || 0)));
    for (let i = 1; i < HEAT_COLORS.length; i += 1) {
      const prev = HEAT_COLORS[i - 1];
      const next = HEAT_COLORS[i];
      if (normalized <= next.at) {
        const ratio = (normalized - prev.at) / Math.max(next.at - prev.at, 0.0001);
        const from = hexToRgb(prev.color);
        const to = hexToRgb(next.color);
        return rgbToHex(
          from.r + (to.r - from.r) * ratio,
          from.g + (to.g - from.g) * ratio,
          from.b + (to.b - from.b) * ratio
        );
      }
    }
    return HEAT_COLORS[HEAT_COLORS.length - 1].color;
  }

  function hexToRgb(hex) {
    const value = parseInt(hex.replace("#", ""), 16);
    return { r: (value >> 16) & 255, g: (value >> 8) & 255, b: value & 255 };
  }

  function rgbToHex(r, g, b) {
    return "#" + [r, g, b].map(v => Math.round(v).toString(16).padStart(2, "0")).join("");
  }

  function pointMetricIntensity(point, metric) {
    return Number(point.display_intensity_layers?.[metric] ?? point.intensity_layers?.[metric]
      ?? point.display_intensity ?? point.intensity ?? 0);
  }

  function screening(point, data, metric) {
    const value = pointMetricIntensity(point,metric);
    if (!Number.isFinite(value) || value < minimum(data,point)) return null;
    return {metric, intensity:Math.min(1,value), resolution:Number(data.resolution_km)};
  }

  function prepare(data) {
      if (data.metadata?.production_method === "fixed_support_area_v1") {
        (data.points || []).forEach(point => {
          point.forecast_available = false;
          point.score_semantics = data.metadata.score_semantics;
          point.support_area_km2 ??= data.resolution_km ** 2;
          point.intensity_layers = {};
          for (const [layer, field] of Object.entries({demand: "demand_score", competition: "competition_score", net: "net_opportunity_score"})) {
            point.intensity_layers[layer] = Math.min(1, point[field] / point.support_area_km2 / Math.max(data.metadata.density_max_scores[layer], 1e-12));
          }
          point.heat_score = point.net_opportunity_score;
          point.display_intensity = point.intensity = point.intensity_layers.net;
          Object.assign(point, data.support_evidence?.[point.support_ids?.[0]] || {});
        });
      }
  }

  function style(point, data, metric = "demand") {
    const latHalf = Number(data.lat_step_deg || 0) / 2;
    const lonHalf = Number(data.lon_step_deg || 0) / 2;
    const intensity = pointMetricIntensity(point, metric);
    if (!Number.isFinite(intensity) || intensity < minimum(data, point)) return;
    const fillColor = colorForIntensity(intensity);
    const fillOpacity = Math.max(0.32, Math.min(0.78, 0.24 + 0.58 * intensity));
    const fragments = point.coverage_fragments || [[
      [point.lat - latHalf, point.lon - lonHalf],
      [point.lat + latHalf, point.lon + lonHalf]
    ]];
    return intensity < HEATMAP_MIN_VISIBLE_INTENSITY
      ? {...lowBand(intensity), fragments} : {fillColor, fillOpacity, fragments};
  }
  function contains(polygons, lat, lon) {
    return polygons.some(rings => {
      let inside = false;
      for (const ring of rings) {
        for (let i = 0, j = ring.length - 1; i < ring.length; j = i++) {
          const [y, x] = ring[i], [v, u] = ring[j];
          if ((y > lat) !== (v > lat) && lon < x + (u-x)*(lat-y)/(v-y)) inside = !inside;
        }
      }
      return inside;
    });
  }
  function layer(point, bounds, options) {
    return point.land_polygons
      ? L.polygon(point.land_polygons, {...options, smoothFactor:0, fillRule:"evenodd"})
      : L.rectangle(bounds, options);
  }
  function corridorInfo(c) {
    const format = value => Number(value).toLocaleString("th-TH");
    if (!c) return "";
    return '<div style="margin:6px 0;color:#125578">จุดพักระหว่างเมือง · ทล. ' + Number(c.route)
      + ' กม. ' + String(c.km).replace(/[^0-9+]/g, "") + ' ปี ' + Number(c.year_be)
      + '<br>รถทั้งสองทิศทาง ' + format(c.total_aadt) + ' คัน/วัน'
      + '<br>รถยนต์นั่ง ' + format(c.passenger_aadt) + ' คัน/วัน'
      + '<br>สมมติว่าเข้าถึงจุดพักได้ ' + format(c.direction_share * 100) + '% หรือ '
      + format(c.passenger_aadt * c.direction_share) + ' คัน/วัน'
      + '<br>ตัวเลขจากจุดนับบนเส้นทาง ยังไม่ใช่ยอดรถเข้าจุดพัก</div>';
  }

  return {pointMetricIntensity, screening, corridorInfo, prepare, style, minimum, lowBand, describeScale, layer, contains};
})();
