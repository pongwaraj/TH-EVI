async function downloadAreaPdf(button) {
  const panel = button.closest('[data-area-report]');
  const status = panel.querySelector('[data-report-status]');
  const en = panel.dataset.language === 'en';
  const word = button.dataset.word;
  const format = word ? 'Word' : 'PDF';
  const pair = button.hasAttribute('data-pair');
  const owner = button.hasAttribute('data-owner-pdf');
  const payload = JSON.parse(decodeURIComponent(panel.dataset.areaReport));
  payload.site = panel.querySelector('input').value.trim();
  for (const field of panel.querySelectorAll('input[name],select[name=business],select[name^=invest_]')) {
    if(field.name.startsWith('invest_') && word!=='investment')continue;

    if (!field.reportValidity()) {
      panel.querySelectorAll('details').forEach(d=>{if(d.contains(field))d.open=true});
      field.focus();
      return;
    }
    if (field.value !== '') payload[field.name] = field.value;
  }
  payload.payment = panel.querySelector('[name=payment]').value;
  if(word==='investment'){
    const specs=[payload.invest_kw,payload.invest_units,payload.invest_ports];
    if(!payload.invest_capex || (specs.some(Boolean)&&!specs.every(Boolean))){
      panel.querySelector('[data-investment]').open=true;
      status.textContent=!payload.invest_capex?'กรอกงบลงทุนก่อนออกข้อเสนอ':'กรอกข้อมูลตู้และช่องจอดให้ครบ หรือเว้นทั้งสามช่อง';
      panel.querySelector('[data-invest-preview]').textContent=status.textContent;
      return;
    }
  }
  button.disabled = true;
  status.textContent = en ? 'Preparing PDF…' : 'กำลังจัดทำรายงาน…';
  try {
    if (word) {
      const data = latestHeatmapData;
      if (!data || data.province !== payload.province) throw reportMapError('กรุณาเลือกหมุดใหม่');
      // Freeze the layers before loading tiles. Panning or changing filters must
      // never associate a different map with the report already being prepared.
      const layers = L.layerGroup(heatmapLayer.getLayers());
      payload.location_only = panel.dataset.locationOnly === 'true' || !layers.getLayers().length;
      const info = {layer:currentMetric(), year:data.year, resolution_km:Number(data.resolution_km)};
      await reportFrame(payload, L.latLng(payload.lat,payload.lon), {layers,info});
    } else {
      await collectReportMaps(payload, owner);
    }
    const response = await fetch(word ? '/api/analyst/'+word+'.docx' : pair ? '/api/analysis-pair.zip' : owner ? '/api/owner-analysis.pdf' : '/api/area-analysis.pdf', {
      method: 'POST', headers: {'Content-Type': 'application/json'}, body: JSON.stringify(payload)
    });
    if (response.status === 401 || response.status === 403) {
      status.textContent = response.status === 403 ? 'บัญชีนี้ไม่มีสิทธิ์ดาวน์โหลด' : 'กรุณาเข้าสู่ระบบก่อนดาวน์โหลด ';
      if (response.status === 401) {
        const link = document.createElement('a');
        link.href = '/analyst';
        link.textContent = 'เข้าสู่ระบบ';
        status.append(link);
      }
      return;
    }
    if (!response.ok || !response.headers.get('content-type')?.includes(word ? 'application/vnd.openxmlformats-officedocument.wordprocessingml.document' : pair ? 'application/zip' : 'application/pdf')) {
      if(word==='investment' && response.status===422){
        status.textContent='ตรวจสอบดีมานด์ Base งบลงทุน ขนาดตู้ และข้อมูลแผนที่';
        return;
      }
      status.textContent = response.status === 422
        ? (en ? 'Insufficient coverage. Choose a different point.' : 'ข้อมูลไม่เพียงพอ กรุณาเลือกหมุดอื่น')
        : (en ? 'PDF unavailable. Retry.' : 'สร้าง '+format+' ไม่สำเร็จ กรุณาลองอีกครั้ง');
      return;
    }
    const link = document.createElement('a');
    link.href = URL.createObjectURL(await response.blob());
    link.download = word ? 'TCE-'+word+'-'+payload.lat.toFixed(5)+'-'+payload.lon.toFixed(5)+'.docx' : (owner ? 'TH-EVI-Owner-' : 'TH-EVI-') + payload.lat.toFixed(5) + '-' + payload.lon.toFixed(5) + (pair ? '.zip' : '.pdf');
    document.body.appendChild(link);
    link.click();
    link.remove();
    setTimeout(() => URL.revokeObjectURL(link.href), 60000);
    status.textContent = pair ? 'ZIP • ส่งให้เจ้าของพื้นที่เฉพาะ Owner-Analysis.pdf' : (en ? 'PDF ready' : 'จัดทำรายงาน '+format+' แล้ว');
  } catch (error) {
    if (error.mapMessage) { status.textContent = error.mapMessage; return; }
    status.textContent = en ? 'Check your connection and retry.' : 'โปรดตรวจการเชื่อมต่อแล้วลองใหม่';
  } finally {
    button.disabled = false;
  }
}

function areaReportPanel(pin, en = false) {
  const label = en ? 'Site name (optional)' : 'ชื่อทำเล (ถ้ามี)';
  const fields = [
    ['visits', 'ครั้งชาร์จต่อวัน กรณีฐาน', 'Base visits/day', '', 0, 4000],
    ['session_kwh', 'พลังงานต่อครั้ง (kWh)', 'kWh/session', 32, 1, 200],
    ['sale', 'ราคาขาย (บาท/kWh)', 'Price (THB/kWh)', 7.90, 0.01, 100],
    ['energy_cost', 'ต้นทุนไฟ (บาท/kWh)', 'Energy cost (THB/kWh)', 3, 0, 100],
    ['fee', 'ค่าระบบ (%)', 'Platform (%)', 5, 0, 100],
    ['annual_cost', 'ค่าใช้จ่ายอื่น ไม่รวมค่าพื้นที่ (บาท/ปี)', 'Fixed costs excluding rent (THB/year)', 0, 0, 100000000]
  ];
  const inputs = fields.map(([name, th, english, value, min, max]) =>
    `<label style="display:block;margin:5px 0">${en ? english : th}
      <input name="${name}" type="number" min="${min}" max="${max}" step="0.01" value="${value}"
        ${name === 'visits' ? '' : 'required'} style="display:block;width:100%;box-sizing:border-box;padding:6px">
    </label>`).join('');
  return `<div data-language="${en ? 'en' : 'th'}" data-area-report="${encodeURIComponent(JSON.stringify(pin))}" style="margin-top:10px;max-height:min(235px,40vh);overflow-y:auto;overscroll-behavior:contain">
    <input maxlength="64" aria-label="${label}" placeholder="${label}" style="box-sizing:border-box;width:100%;padding:8px;margin-bottom:6px">
    <details style="margin-bottom:8px">
      <summary style="cursor:pointer">${en ? 'Return assumptions' : 'สมมติฐานผลตอบแทน 3 กรณี'}</summary>
      <p>${en ? 'Enter daily visits for returns. Blank uses linked history where available. Check zero costs.' : 'กรอกยอดฐานเพื่อคำนวณผลตอบแทน หากเว้นว่างจะใช้ยอดจริงเฉพาะจุดที่มีข้อมูล โปรดตรวจค่าใช้จ่ายที่ตั้งไว้เป็นศูนย์'}</p>
      ${inputs}
    </details>
    <details style="margin:10px 0">
      <summary style="cursor:pointer">${en ? 'Owner terms · example only' : 'เงื่อนไขเจ้าของพื้นที่ · ค่าตัวอย่าง'}</summary>
      <p>${en ? 'Size follows demand. Choose one payment method.' : 'เลือกขนาดตามยอดฐาน • เลือกวิธีจ่ายเจ้าของพื้นที่หนึ่งแบบ'}</p>
      <select name="payment" aria-label="วิธีจ่ายเจ้าของพื้นที่" style="width:100%;padding:6px">
        <option value="share">ส่วนแบ่งตามหน่วยไฟ / Revenue share</option>
        <option value="rent">ค่าเช่าคงที่ / Fixed rent</option>
      </select>
      <label>${en ? 'THB per bay/month' : 'ค่าเช่า บาท/ช่อง/เดือน'}
        <input data-owner name="rent" type="number" value="1500" min="0" max="1000000" step=".01" required style="display:block;width:100%;box-sizing:border-box;padding:6px">
      </label>
      <label>${en ? 'Owner share THB/kWh' : 'ส่วนแบ่ง บาท/kWh'}
        <input data-owner name="rate" type="number" value="0.20" min="0" max="100" step=".0001" required style="display:block;width:100%;box-sizing:border-box;padding:6px">
      </label>
    </details>
    <button data-pair type="button" onclick="downloadAreaPdf(this)" style="width:100%;padding:10px;background:#0c253c;color:white;border:0;border-radius:6px;cursor:pointer;margin-bottom:6px">
      ${en ? 'Both reports · Internal ZIP' : 'สร้างทั้ง 2 ฉบับ · ZIP สำหรับทีมภายใน'}</button>
    <button type="button"  onclick="downloadAreaPdf(this)" style="width:100%;padding:10px;background:#006962;color:white;border:0;border-radius:6px;font-weight:bold;cursor:pointer">
    ${en ? 'Download Area Analysis · Thai PDF' : 'ดาวน์โหลด Area Analysis · PDF'}</button>
    <button data-owner-pdf type="button" onclick="downloadAreaPdf(this)" style="width:100%;padding:10px;background:#0c253c;color:white;border:0;border-radius:6px;font-weight:bold;cursor:pointer">
      ${en ? 'Download Owner Analysis · Thai PDF' : 'ดาวน์โหลด Owner Analysis · PDF'}</button>
    <div data-report-status role="status" aria-live="polite"></div></div>`;
}

function reportMapError(message) {
  return Object.assign(new Error(message), {mapMessage: message});
}

async function collectReportMaps(pin, owner = false) {
  // Wait until Leaflet finishes both the zoom animation and tile replacement.
  let stable = 0;
  let previous = '';
  for (let attempt = 0; attempt < 80 && stable < 4; attempt++) {
    await new Promise(resolve => setTimeout(resolve, 125));
    const current = [map.getZoom(), map.getCenter().lat, map.getCenter().lng].join(',');
    let loading = map.getContainer().classList.contains('leaflet-zoom-anim');
    map.eachLayer(layer => { if (layer instanceof L.TileLayer && layer.isLoading()) loading = true; });
    stable = !loading && previous === current ? stable + 1 : 0;
    previous = current;
  }
  if (stable < 4) throw reportMapError('รอแผนที่โหลดเสร็จแล้วลองใหม่');
  const data = latestHeatmapData;
  if (!data || data.province !== pin.province || Number(data.year) !== Number(pin.year)
      || data.mode !== pin.mode || data.scenario !== pin.scenario || !heatmapLayer.getLayers().length) {
    throw reportMapError('กรุณาโหลด Heatmap ของพื้นที่นี้แล้วเลือกหมุดอีกครั้ง');
  }
  const center = L.latLng(pin.lat, pin.lon);
  const pos = map.latLngToContainerPoint(center);
  const size = map.getSize();
  if (Math.min(pos.x, pos.y, size.x-pos.x, size.y-pos.y) < 20) {
    throw reportMapError('เลื่อนหมุดให้อยู่ในภาพแผนที่ก่อนดาวน์โหลด');
  }
  const tiles = [...map.getContainer().querySelectorAll('.leaflet-tile-loaded')];
  if (!tiles.length || map.getContainer().querySelector('.leaflet-tile-error') || tiles.some(tile => !tile.naturalWidth)) {
    throw reportMapError('รอแผนที่ฐานโหลดแล้วลองอีกครั้ง');
  }
  const layer = typeof currentMetric === 'function' ? currentMetric() : currentHeatmapMetric();
  pin.heatmap = ProposalHeatmap.capture(map, heatmapLayer, pin, {
    layer, year: data.year, resolution_km: Number(data.resolution_km)
  });
  if (owner) return;
  await reportFrame(pin, center);
}

async function reportFrame(pin, center, word) {
  // Project both Word maps onto identical north-up tiles at zoom 13.
  // Keep the full 5 km ring, independent of screen size and browser zoom.
  const host = document.createElement('div');
  const zoom = 13;
  const metersPerPixel = 40075016.686 * Math.cos(pin.lat*Math.PI/180) / (256*2**zoom);
  const side = Math.ceil(11600 / metersPerPixel / 2)*2;
  host.style.cssText = `position:fixed;left:-2000px;top:0;width:${side}px;height:${side}px;pointer-events:none`;
  document.body.appendChild(host);
  const view = L.map(host, {zoomControl:false, attributionControl:false, zoomAnimation:false,
    fadeAnimation:false, dragging:false, scrollWheelZoom:false}).setView(center, zoom);
  try {
    const base = L.tileLayer('https://tile.openstreetmap.org/{z}/{x}/{y}.png',
      {crossOrigin:'anonymous', referrerPolicy:'strict-origin', maxZoom:19, noWrap:true});
    await new Promise((resolve, reject) => {
      const timer = setTimeout(() => reject(reportMapError('แผนที่คู่แข่งโหลดไม่ครบ กรุณาลองใหม่')), 20000);
      base.once('tileerror', () => {
        clearTimeout(timer);
        reject(reportMapError('โหลดแผนที่คู่แข่งไม่ครบ กรุณาลองใหม่'));
      });
      base.once('load', () => { clearTimeout(timer); resolve(); });
      base.addTo(view);
    });
    if (word && !pin.location_only) {
      pin.heatmap = ProposalHeatmap.capture(view, word.layers, pin, word.info);
    }
    const canvas = document.createElement('canvas');
    canvas.width = canvas.height = side;
    const ctx = canvas.getContext('2d');
    const frame = host.getBoundingClientRect();
    for (const tile of host.querySelectorAll('.leaflet-tile')) {
      if (!tile.naturalWidth) throw reportMapError('แผนที่ฐานโหลดไม่ครบ กรุณาลองใหม่');
      const box = tile.getBoundingClientRect();
      ctx.drawImage(tile, box.left-frame.left, box.top-frame.top, box.width, box.height);
    }
    pin.competition_map = canvas.toDataURL('image/png').split(',')[1];
  } finally {
    view.remove();
    host.remove();
  }
}
