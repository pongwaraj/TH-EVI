(function (root) {
  'use strict';
  const storageKey = 'th-evi.map-layer-visibility.v1';
  const words = {
    th: { title: 'ชั้นข้อมูล', heat: 'Heat Map', pois: 'POI ของเรา', competitors: 'สถานีคู่แข่ง',
      candidates: 'พื้นที่ที่บันทึก', loading: 'กำลังโหลด', empty: 'ไม่มีข้อมูล', failed: 'โหลดไม่สำเร็จ',
      retry: 'ลองใหม่', maps: 'Google Maps', street: 'Street View', power: 'กำลังสูงสุด',
      unknownPower: 'ยังไม่ยืนยันกำลังสูงสุดต่อหัว', unknownType: 'ยังไม่ยืนยันชนิดหัวชาร์จ', bays: 'หัวชาร์จ',
      sitePower: 'กำลังรวมสถานี', accessUnknown: 'ยังไม่ยืนยันการใช้งานข้ามยี่ห้อ',
      referencePrice: 'ราคาอ้างอิง (บาท/kWh)',
      status: 'สถานะข้อมูล', unverified: 'ยังไม่ยืนยัน', source: 'แหล่งข้อมูล' },
    en: { title: 'Map layers', heat: 'Heat Map', pois: 'Our POIs', competitors: 'Competitors',
      candidates: 'Saved sites', loading: 'Loading', empty: 'No data', failed: 'Load failed',
      retry: 'Retry', maps: 'Google Maps', street: 'Street View', power: 'Maximum power',
      unknownPower: 'Power not confirmed', unknownType: 'Connector type not confirmed', bays: 'connectors',
      sitePower: 'Total site power', accessUnknown: 'Other-brand access not confirmed',
      referencePrice: 'Reference price (THB/kWh)',
      status: 'Data status', unverified: 'Not verified', source: 'Source' }
  };
  function mount({ map, heatLayers, poiLayer, competitorLayer, candidateLayer = null }) {
    let language = 'th', province = null;
    const visible = { heat: true, pois: false, competitors: false, candidates: true };
    try {
      const saved = JSON.parse(localStorage.getItem(storageKey) || '{}');
      for (const key of Object.keys(visible)) if (typeof saved?.[key] === 'boolean') visible[key] = saved[key];
    } catch (_) {}
    const groups = { heat: heatLayers, pois: [poiLayer], competitors: [competitorLayer] };
    if (candidateLayer) groups.candidates = [candidateLayer];
    const states = Object.fromEntries(['pois', 'competitors'].map(key => [key,
      { status: 'idle', count: 0, controller: null, generation: 0, cache: new Map() }]));
    if (!map.getPane('referenceMarkers')) map.createPane('referenceMarkers').style.zIndex = '450';
    const control = L.control({ position: 'topright' }), rows = {};
    let details, title;
    const t = key => words[language][key];
    let labels = {}, poiRows = [];
    const excluded = new Set();
    const toggle = document.createElement('button');
    toggle.type = 'button';
    toggle.className = 'map-layer-retry';
    const panel = document.createElement('div');
    panel.className = 'poi-groups';
    panel.hidden = true;
    toggle.onclick = () => {
      panel.hidden = !panel.hidden;
      updateLabels();
    };
    map.getPoiGroups = () => visible.pois && states.pois.status === 'ready' && excluded.size
      ? Object.keys(labels).filter(id => !excluded.has(id)) : null;

    const nearby = document.createElement('button');
    nearby.type = 'button';
    nearby.className = 'map-layer-retry';
    const note = document.createElement('div');
    note.setAttribute('role', 'status');
    nearby.onclick = async () => {
      const state = states.pois, version = state.generation;
      const bounds = map.getBounds();
      const query = new URLSearchParams({province, sales:'true', south:bounds.getSouth(), north:bounds.getNorth(),
        west:bounds.getWest(), east:bounds.getEast()});
      nearby.disabled = true;
      note.textContent = t('loading');
      try {
        const response = await fetch('/api/pois/nearby?' + query);
        if (!response.ok) throw Error();
        const result = await response.json();
        if (version !== state.generation) return;
        if (result.status === 'too_large') {
          note.textContent = language === 'th' ? 'ซูมเข้าแล้วลองอีกครั้ง' : 'Zoom in and retry';
          return;
        }
        if (result.status !== 'ok') throw Error();
        poiRows = [...state.cache.get(province), ...result.pois];
        note.textContent = language === 'th' ? 'OSM เพิ่ม ' + result.pois.length + ' จุด จากมุมมองล่าสุดที่ค้นหา' :
          result.pois.length + ' extra OSM points from last search';
        buildFilters();
        draw('pois', poiRows);
        updateLabels();
      } catch (_) {
        if (version === state.generation) note.textContent = t('failed');
      } finally {
        if (version === state.generation) nearby.disabled = false;
      }
    };
    function buildFilters() {
      nearby.textContent = language === 'th' ? 'ค้นหา OSM เพิ่มในมุมมองนี้' : 'Find OSM points in view';
      panel.replaceChildren(nearby, note);
      const counts = new Map();
      for (const row of poiRows) counts.set(row.business_group, (counts.get(row.business_group) || 0) + 1);
      const all = document.createElement('input');
      all.type = 'checkbox';
      const master = document.createElement('label');
      master.append(all, language === 'th' ? 'ทุกกลุ่ม · แผนที่และ CSV' : 'All groups · map & CSV');
      panel.append(master);
      function refresh() {
        all.checked = !excluded.size;
        all.indeterminate = excluded.size > 0 && excluded.size < Object.keys(labels).length;
        draw('pois', poiRows);
        updateLabels();
      }
      all.onchange = () => {
        for (const input of panel.querySelectorAll('[data-poi-group]')) {
          input.checked = all.checked;
          if (all.checked) excluded.delete(input.value);
          else excluded.add(input.value);
        }
        refresh();
      };
      for (const [id, names] of Object.entries(labels)) {
        const label = document.createElement('label');
        const input = document.createElement('input');
        input.type = 'checkbox';
        input.value = input.dataset.poiGroup = id;
        input.checked = !excluded.has(id);
        input.onchange = () => {
          if (input.checked) excluded.delete(id);
          else excluded.add(id);
          refresh();
        };
        const count = document.createElement('span');
        count.textContent = counts.get(id) || 0;
        label.append(input, names[language], count);
        panel.append(label);
      }
      all.checked = !excluded.size;
      all.indeterminate = excluded.size > 0 && excluded.size < Object.keys(labels).length;
    }
    const overnight = document.createElement('section');
    overnight.className = 'phayao-stays';
    overnight.hidden = true;
    overnight.innerHTML = `
      <label><input type="checkbox" data-map-layer="destination"> Destination Charging</label>
      <div hidden class="stay-info">
        <button type="button" class="map-layer-retry">ซูมรอบกว๊านพะเยา</button>
        <div class="stay-ramp"></div>
        <div>สีเข้ม = ที่พักและห้องพักหนาแน่น</div>
        <div>ดัชนีค้างคืน · คลิกวิเคราะห์ยังใช้โมเดลรถ/วัน</div>
        <label>เวลาจอดสมมติ <select aria-label="ชั่วโมงจอดค้างคืน">
          <option value="6">6 ชม.</option><option value="8" selected>8 ชม.</option><option value="12">12 ชม.</option>
        </select></label>
        <div role="status"></div>
      </div>
      <div>Sales Lead ที่พัก · เรียงคิวสำรวจ</div>
      <div class="stay-downloads"><a href="/api/phayao/hotel-leads.csv?sort=ac" download>โหลด AC</a>
      <a href="/api/phayao/hotel-leads.csv?sort=dc" download>โหลด DC</a></div>
      <small>A นัดสำรวจ · B โทรคัดกรอง · C เก็บข้อมูล</small>`;
    const stayCheck = overnight.querySelector('input');
    const stayInfo = overnight.querySelector('.stay-info');
    const stayStatus = overnight.querySelector('[role=status]');
    const hours = overnight.querySelector('select');
    const resolution = document.getElementById('resolution') || document.getElementById('heatmap_resolution');
    const stayCells = L.layerGroup();
    let stayRequest;
    function stopStays() {
      stayRequest?.abort();
      stayCells.clearLayers();
      map.removeLayer(stayCells);
      stayCheck.checked = false;
      stayInfo.hidden = true;
      rows.heat.input.disabled = false;
      applyVisibility('heat');
      updateLabels();
    }
    async function drawStays() {
      if (!stayCheck.checked) return;
      stayRequest?.abort();
      const controller = new AbortController();
      stayRequest = controller;
      stayCells.clearLayers();
      stayInfo.hidden = false;
      rows.heat.input.disabled = true;
      rows.heat.input.checked = false;
      groups.heat.forEach(layer => map.removeLayer(layer));
      stayStatus.textContent = t('loading');
      const size = Number(resolution?.value || 0.5);
      try {
        const response = await fetch('/api/heatmap/phayao-destination?' +
          new URLSearchParams({resolution_km:size, hours:hours.value}), {signal:controller.signal});
        if (!response.ok) throw Error();
        const data = await response.json();
        if (controller.signal.aborted) return;
        let count = 0;
        for (const cell of data.points) {
          count += cell.hotels;
          const fillColor = cell.intensity >= .65 ? '#064e65' : cell.intensity >= .3 ? '#008d91' : '#58d9c6';
          const layer = HeatCells.layer(cell,cell.bounds,{color:'#075763', weight:0.7,
            fillColor, fillOpacity:.64, bubblingMouseEvents:true});
          const tip = document.createElement('div');
          tip.style.whiteSpace = 'pre-line';
          tip.textContent = 'ที่พัก ' + cell.hotels + ' แห่ง · คะแนน ' + cell.score +
            '\nทราบจำนวนห้อง ' + cell.sites_with_rooms + ' แห่ง' +
            (cell.sites_with_rooms ? ' รวม ' + cell.known_rooms + ' ห้อง\n' +
              cell.room_hours + ' ห้อง-ชั่วโมง หากพักเต็ม ' + data.assumed_hours + ' ชม.' : '');
          layer.bindTooltip(tip).addTo(stayCells);
        }
        stayCells.addTo(map);
        stayStatus.textContent = count + ' ที่พัก · กริด ' + size*1000 + ' ม. · ชี้ช่องเพื่อดูรายละเอียด';
      } catch (_) {
        if (controller.signal.aborted) return;
        stopStays();
        stayInfo.hidden = false;
        stayStatus.textContent = 'โหลดไม่สำเร็จ ลองเลือกอีกครั้ง';
      }
    }
    const zoomLake = () => map.fitBounds([[19.14,99.85],[19.205,99.925]], {padding:[15,15]});
    overnight.querySelector('button').onclick = zoomLake;
    stayCheck.onchange = () => {
      if (!stayCheck.checked) return stopStays();
      if (!map.getBounds().intersects([[18.8,99.68],[19.74,100.63]]) || map.getZoom() < 9) zoomLake();
      drawStays();
    };
    resolution?.addEventListener('change', drawStays);
    hours.onchange = drawStays;
    function updateLabels() {
      toggle.hidden = !visible.pois || states.pois.status !== 'ready' || !Object.keys(labels).length;
      if (toggle.hidden) panel.hidden = true;
      toggle.setAttribute('aria-expanded', String(!panel.hidden));
      toggle.textContent = (language === 'th' ? 'กลุ่มธุรกิจ' : 'Business groups') +
        ' · ' + (Object.keys(labels).length - excluded.size) + '/' + Object.keys(labels).length + (panel.hidden ? ' ▾' : ' ▴');
      title.textContent = t('title');
      Object.entries(rows).forEach(([key, row]) => {
        row.name.textContent = t(key); row.input.checked = visible[key] && !(key === 'heat' && stayCheck.checked);
        const state = states[key];
        row.count.textContent = !state || !visible[key] || state.status === 'idle' ? '' :
          state.status === 'ready' ? (state.count ? String(state.count) : t('empty')) :
          t(state.status === 'loading' ? 'loading' : 'failed');
        if (key === 'pois' && map.getPoiGroups()) row.count.textContent = states.pois.count + '/' + poiRows.length;
        row.retry.textContent = t('retry');
        row.retry.hidden = !(visible[key] && state?.status === 'error');
      });
    }
    function applyVisibility(key) {
      groups[key].forEach(layer => visible[key] ? layer.addTo(map) : map.removeLayer(layer));
    }
    function save() { try { localStorage.setItem(storageKey, JSON.stringify(visible)); } catch (_) {} }
    control.onAdd = () => {
      details = L.DomUtil.create('details', 'map-layers-control'); details.open = true;
      title = document.createElement('summary'); details.append(title);
      for (const key of Object.keys(groups)) {
        const row = document.createElement('div'); row.className = 'map-layer-row';
        const label = document.createElement('label');
        const input = document.createElement('input'); input.type = 'checkbox'; input.dataset.mapLayer = key;
        const swatch = document.createElement('span'); swatch.className = `map-layer-swatch swatch-${key}`; swatch.setAttribute('aria-hidden', 'true');
        const name = document.createElement('span');
        const count = document.createElement('span'); count.className = 'map-layer-count'; count.setAttribute('aria-live', 'polite');
        const retry = document.createElement('button'); retry.type = 'button'; retry.className = 'map-layer-retry'; retry.hidden = true;
        label.append(input, swatch, name); row.append(label, count, retry); details.append(row);
        if (key === 'heat') details.append(overnight);
        if (key === 'pois') details.append(toggle, panel);
        rows[key] = { input, name, count, retry };
        input.addEventListener('change', () => {
          visible[key] = input.checked; applyVisibility(key); save(); updateLabels();
          if (states[key] && visible[key]) load(key);
          if (!visible[key]) groups[key].forEach(layer => layer.eachLayer?.(marker => marker.closePopup?.()));
        });
        retry.addEventListener('click', () => load(key, true));
      }
      L.DomEvent.disableClickPropagation(details); L.DomEvent.disableScrollPropagation(details);
      L.DomEvent.on(details, 'keydown', L.DomEvent.stopPropagation);
      return details;
    };
    control.addTo(map);
    Object.keys(groups).forEach(applyVisibility); updateLabels();

    function popup(row, key) {
      const host = document.createElement('div'); host.className = 'map-reference-popup';
      const heading = document.createElement('h3'); heading.textContent = row.name || t(key); host.append(heading);
      function line(value) { const el = document.createElement('div'); el.textContent = value; host.append(el); }
      if (key === 'pois') line(labels[row.business_group]?.[language] || row.category || 'POI');
      if (key === 'pois' && row.district) line(row.district);
      if (key === 'pois' && row.shore_m != null) {
        if (row.hold) line('พักการเสนอขาย');
        else if (row.ac_rank) line('AC ' + row.ac_tier + ' (#' + row.ac_rank + ') · DC ' + row.dc_tier + ' (#' + row.dc_rank + ')');
        if (row.address) line(row.address);
        if (row.phone) line('โทร ' + row.phone);
        if (row.rooms) line(row.rooms + ' ห้อง');
        line('ถึงขอบกว๊าน ' + row.shore_m.toLocaleString() + ' ม. (เส้นตรง)');
        if (row.parking) line(row.parking);
        if (row.parking_spaces) line('รองรับรถตามรายงาน ' + row.parking_spaces + ' คัน');
        line(row.ev_report || row.ev_status);
        if (row.sales_note) line(row.sales_note);
        if (row.dc_near) line('DC ในฐานใกล้สุด ' + row.dc_near + ' · ' + row.dc_km + ' กม.');
        if (!row.hold) line(row.dc_reason);
        line(row.next_step);
      }
      if (key === 'competitors') {
        if (row.network || row.operator) line(row.network || row.operator);
        const power = Number(row.max_kw);
        const sitePower = Number(row.total_site_kw);
        if (Number.isFinite(sitePower) && sitePower > 0) line(`${t('sitePower')}: ${sitePower} kW`);
        if (row.access_scope === 'brand_access_unconfirmed') line(t('accessUnknown'));
        line(Number.isFinite(power) && power > 0 ? `${t('power')}: ${power} kW` : t('unknownPower'));
        const guns = Number(row.guns ?? row.capacity);
        if (Number.isInteger(guns) && guns > 0) line(`${guns} ${t('bays')}` + (language==='th' ? ' · ตรวจจำนวนที่ใช้พร้อมกันได้อีกครั้ง' : ''));
        if (row.compatible_guns && row.compatible_guns < guns) line(`CCS2: ${row.compatible_guns}`);
        if (row.price_per_kwh) line(`${t('referencePrice')}: ${Number(row.price_per_kwh).toFixed(2)}`);
        if (row.opening_hours && row.opening_hours !== 'unknown') line(row.opening_hours);
        line(['dc', 'ac'].includes(row.charging_type) ? row.charging_type.toUpperCase() : t('unknownType'));
      }
      line(`${t('status')}: ${row.verification_status || t('unverified')}`);
      line(`${Number(row.lat).toFixed(6)}, ${Number(row.lon).toFixed(6)}`);
      const links = document.createElement('div'); links.className = 'map-reference-links'; host.append(links);
      function link(text, href) {
        const anchor = document.createElement('a'); anchor.textContent = text; anchor.href = href;
        anchor.target = '_blank'; anchor.rel = 'noopener noreferrer'; links.append(anchor);
      }
      link(t('maps'), `https://www.google.com/maps/search/?api=1&query=${row.lat},${row.lon}`);
      link(t('street'), `https://www.google.com/maps?layer=c&cbll=${row.lat},${row.lon}&cbp=12,0,0,0,0`);
      try { const url = new URL(row.source_url); if (['https:', 'http:'].includes(url.protocol)) link(t('source'), url.href); } catch (_) {}
      if (key === 'pois') {
        if (row.phone && row.shore_m == null) line('โทร ' + row.phone);
        if (root.reportFromPin) {
          const report = document.createElement("button");
          report.textContent = "สร้างรายงาน";
          report.onclick = () => root.reportFromPin(row);
          host.append(report);
        }
        root.salesActions?.(host, {...row, province, category:labels[row.business_group]?.[language] || row.category});
      }
      return host;
    }
    function draw(key, data) {
      const group = groups[key][0]; group.clearLayers();
      for (const row of data) {
        if (key === 'pois' && excluded.has(row.business_group)) continue;
        const lat = Number(row.lat), lon = Number(row.lon);
        if (row.lat == null || row.lon == null || !Number.isFinite(lat) || !Number.isFinite(lon) || lat < 5 || lat > 21 || lon < 97 || lon > 106) continue;
        const color = key === 'pois' ? '#087e8b' : '#7c3aed';
        const marker = L.circleMarker([lat, lon], { pane: 'referenceMarkers', radius: key === 'pois' ? 6 : 7,
          color: '#ffffff', weight: 2, fillColor: color, fillOpacity: .95 });
        const tooltip = document.createElement('span'); tooltip.textContent = row.name || t(key);
        marker.bindTooltip(tooltip, { direction: 'top' });
        marker.bindPopup(() => popup(row, key), { maxWidth: 280, maxHeight: 250 });
        marker.addTo(group);
      }
      states[key].count = group.getLayers().length;
    }
    async function load(key, force = false) {
      if (!province) return;
      const state = states[key], requestedProvince = province;
      if (!force && ['loading', 'ready'].includes(state.status)) return;
      state.controller?.abort();
      const generation = ++state.generation, controller = new AbortController(); state.controller = controller;
      state.status = 'loading'; updateLabels();
      const timer = setTimeout(() => controller.abort(), 45000);
      try {
        let data = !force && state.cache.get(requestedProvince);
        if (!data) {
          const endpoint = key === 'pois' ? 'pois' : 'chargers';
          const response = await fetch(`/api/${endpoint}?province=${encodeURIComponent(requestedProvince)}&sales=true`, { signal: controller.signal });
          if (!response.ok) throw new Error('Reference layer unavailable');
          const result = await response.json(); data = key === 'pois' ? result.pois : result.stations;
          if (!Array.isArray(data)) throw new Error('Invalid reference layer');
          if (key === 'pois') labels = result.business_groups || {};
          if (state.cache.size >= 6) state.cache.delete(state.cache.keys().next().value);
          state.cache.set(requestedProvince, data);
        }
        if (generation !== state.generation || province !== requestedProvince) return;
        if (key === 'pois') {
          poiRows = data;
          buildFilters();
        }
        draw(key, data); state.status = 'ready';
      } catch (_) {
        if (generation !== state.generation || province !== requestedProvince) return;
        groups[key][0].clearLayers(); state.status = 'error'; state.count = 0;
      } finally {
        clearTimeout(timer);
        if (generation === state.generation) { state.controller = null; updateLabels(); }
      }
    }
    return {
      setProvince(value) {
        if (province !== value) {
          if (stayCheck.checked || !stayInfo.hidden) stopStays();
          overnight.hidden = !['phayao','พะเยา'].includes(String(value).trim().toLowerCase());
          province = value;
          excluded.clear();
          nearby.disabled = false;
          note.textContent = '';
          poiRows = [];
          Object.entries(states).forEach(([key, state]) => {
            state.generation++; state.controller?.abort(); state.controller = null;
            state.status = 'idle'; state.count = 0; groups[key][0].clearLayers();
          });
          updateLabels();
        }
        return Promise.all(Object.keys(states).filter(key => visible[key]).map(key => load(key)));
      },
      setLanguage(value) { language = value === 'en' ? 'en' : 'th'; buildFilters(); updateLabels(); }
    };
  }
  root.THEVIMapLayers = { mount };
})(window);
