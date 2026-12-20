(function (root) {
  'use strict';
  const storageKey = 'th-evi.site-visit-assumptions.v1';
  const defaults = { areaShare: 10, carShare: 70, occupancy: 2.5, touristCharge: 20, enabled: true, power: 120, cabinets: 1, bays: 2, hours: 24,
    availability: 97, activeKw: 60, overhead: 5, sessionKwh: 30, acPower: 7, acMinutes: 60, acCars: "", radius: 3,
    outside: 1, access: 1, openShare: 100, publicAccess: true };
  let settings = { ...defaults }, active = null;
  const cache = new Map();
  try { settings = { ...defaults, ...JSON.parse(localStorage.getItem(storageKey) || '{}') }; } catch (_) {}

  if (!settings.sessionKwh) settings.sessionKwh = 30;

  function input(name, label, type, attributes = '') {
    return `<label>${label}<input data-sf="${name}" type="${type}" ${attributes}></label>`;
  }

  function mountSettings(container) {
    if (!container) return;
    container.classList.add('site-forecast-settings');
    container.innerHTML = `<h2>ประเมินรถเข้าชาร์จ DC</h2>
      <label class="sf-toggle"><input data-sf="enabled" type="checkbox">แสดงรถเข้าชาร์จโดยประมาณ</label>
      <div data-sf-fields><div class="sf-grid">
        <label>กำลังรวมต่อตู้ (kW)<select data-sf="power">${[30,60,120,180,240,360,720,960].map(n => `<option value="${n}">${n}</option>`).join('')}</select></label>
        ${input('cabinets','จำนวนตู้','number','min="1" max="10" step="1"')}
        ${input('bays','ช่องจอดที่ชาร์จพร้อมกันได้','number','min="1" max="40" step="1"')}
        ${input('hours','เปิดบริการ (ชั่วโมง/วัน)','number','min="1" max="24" step="1"')}
      </div><details><summary>สมมติฐานสถานี</summary><div class="sf-grid">
        ${input('availability','ความพร้อมใช้งาน (%)','number','min="1" max="100" step="1"')}
        ${input('activeKw','กำลังชาร์จเฉลี่ยต่อคัน (kW)','number','min="1" max="960" step="1"')}
        ${input('overhead','เวลาเข้าออกช่องจอด (นาที)','number','min="0" max="120" step="1"')}
        ${input('sessionKwh','พลังงาน DC ต่อคัน (kWh)','number','min="1" step="0.5" placeholder="30"')}
        ${input('radius','ระยะดึงดูดลูกค้า (กม.)','number','min="0.1" max="10" step="0.1"')}
        ${input('access','แรงดึงดูดของจุดติดตั้ง (1 = มาตรฐาน)','number','min="0" max="2" step="0.05"')}
        ${input('outside','น้ำหนักทางเลือกอื่น (1 = มาตรฐาน)','number','min="0.1" max="100" step="0.1"')}
        ${input('openShare','สัดส่วนดีมานด์ในเวลาเปิด (%)','number','min="0" max="100" step="1"')}
      </div><label class="sf-toggle" style="margin-top:10px"><input data-sf="publicAccess" type="checkbox">เปิดให้บุคคลทั่วไปเข้าชาร์จ</label></details>
      <details><summary>นักท่องเที่ยวเฉลี่ยตลอดปี</summary>
        <div class="sf-detail">เฉพาะวงเส้นประสีเขียวของแหล่งท่องเที่ยว ใช้ยอดทั้งปีรวมวันหยุดและเทศกาล ไม่บวกจำนวนรถซ้ำกับ AADT</div>
        <div class="sf-grid">
          ${input('areaShare','ส่วนแบ่งผู้เยี่ยมเยือนจังหวัดต่อแหล่ง (%)','number','min="0" max="100" step="1"')}
          ${input('carShare','เดินทางด้วยรถยนต์ (%)','number','min="0" max="100" step="1"')}
          ${input('occupancy','จำนวนคนต่อรถ','number','min="1" max="12" step="0.1"')}
          ${input('touristCharge','โอกาสชาร์จของรถ EV นักท่องเที่ยว (%)','number','min="0" max="100" step="1"')}
        </div>
        <div class="sf-detail">ค่าจำลองสำหรับโมเดลจราจร ลดน้ำหนักตามระยะทางและเลือกเพียงแหล่งเดียวเมื่อวงซ้อนกัน</div>
      </details>
      <details><summary>คำนวณ AC แยกจาก DC</summary>
        <div class="sf-grid">
          ${input('acPower','กำลังรับจริง (kW)','number','min="0.1" max="43" step="0.1"')}
          ${input('acMinutes','เวลาชาร์จ (นาที)','number','min="1" max="1440"')}
          ${input('acCars','รถ AC จากข้อมูลพื้นที่ (คัน/วัน)','number','min="0" step="0.1"')}
        </div>
        <div data-ac-result></div>
      </details></div>`;
    function acEnergy() {
      const { acPower, acMinutes, acCars } = settings;
      const energy = Number(acPower) * Number(acMinutes) / 60;
      const valid = acPower > 0 && acPower <= 43 && acMinutes >= 1 && acMinutes <= 1440;
      container.querySelector('[data-ac-result]').textContent = valid
        ? `AC ${energy.toFixed(1)} kWh/คัน` + (acCars !== '' && acCars >= 0
          ? ` · ${(energy * acCars).toFixed(1)} kWh/วัน ตามจำนวนรถที่กรอก` : '')
        : 'ตรวจสอบกำลังและเวลาชาร์จ AC';
    }
    acEnergy();
    container.querySelectorAll('[data-sf]').forEach(element => {
      const key = element.dataset.sf;
      if (element.type === 'checkbox') element.checked = Boolean(settings[key]);
      else element.value = settings[key];
      element.addEventListener('change', () => {
        settings[key] = element.type === 'checkbox' ? element.checked : element.value;
        if (key === 'cabinets') {
          settings.bays = Math.min(40, Math.max(1, Number(settings.cabinets) * 2));
          container.querySelector('[data-sf="bays"]').value = settings.bays;
        }
        if (key === 'hours') {
          settings.openShare = Number(settings.hours) === 24 ? 100 : Math.round(Number(settings.hours) / 24 * 100);
          container.querySelector('[data-sf="openShare"]').value = settings.openShare;
        }
        if (key === 'power' && Number(settings.activeKw) > Number(settings.power)) {
          settings.activeKw = Number(settings.power);
          container.querySelector('[data-sf="activeKw"]').value = settings.activeKw;
        }
        container.querySelector('[data-sf-fields]').hidden = !settings.enabled;
        try { localStorage.setItem(storageKey, JSON.stringify(settings)); } catch (_) {}
        if (['acPower','acMinutes','acCars'].includes(key)) { acEnergy(); return; }
        cache.clear();
        if (active?.container.isConnected) renderInto(active.container, active.context, active.onUpdate);
      });
    });
    container.querySelector('[data-sf-fields]').hidden = !settings.enabled;
  }

  function payload(context) {
    const number = (key, min, max, integer = false) => {
      const value = Number(settings[key]);
      if (!Number.isFinite(value) || String(settings[key]).trim() === '' || value < min || value > max || (integer && !Number.isInteger(value))) {
        throw new Error('กรุณาตรวจค่าที่ตั้งไว้ในสมมติฐานสถานี');
      }
      return value;
    };
    const power = number('power', 1, 960), cabinets = number('cabinets', 1, 10, true);
    const activeKw = number('activeKw', 1, 960);
    if (activeKw > power) throw new Error('กำลังชาร์จเฉลี่ยต่อคันต้องไม่เกินกำลังต่อตู้');
    const hours = number('hours', 1, 24);
    return { allow_traffic_scenario: true, province: context.province, lat: context.lat, lon: context.lon, year: context.year,
      tourism: {area_share: number('areaShare', 0, 100)/100, car_share: number('carShare', 0, 100)/100,
        occupancy: number('occupancy', 1, 12), charge_probability: number('touristCharge', 0, 100)/100},
      station: { guns: number('bays', 1, 40, true), total_site_kw: power * cabinets,
        max_kw_per_gun: power, operating_hours: hours,
        availability: number('availability', 1, 100) / 100, mean_active_kw: activeKw,
        plug_overhead_minutes: number('overhead', 0, 120),
        demand_in_open_hours_share: hours === 24 ? 1 : number('openShare', 0, 100) / 100 },
      average_session_kwh: settings.sessionKwh === '' ? 30 : number('sessionKwh', 1, 200),
      kernel_radius_km: number('radius', 0.1, 10), outside_option_weight: number('outside', 0.1, 100),
      scenarios: [{ name: 'base', relative_access_attractiveness: number('access', 0, 2), market_multiplier: 1 }],
      public_access_assumed: Boolean(settings.publicAccess) };
  }

  function status(container, message, warning = false) {
    container.replaceChildren();
    const line = document.createElement('div');
    line.className = warning ? 'sf-detail sf-warning' : 'sf-detail';
    line.textContent = message;
    container.append(line);
  }

  async function renderInto(container, context, onUpdate = () => {}) {
    if (!container) return;
    if (active?.controller) active.controller.abort();
    const current = { container, context, onUpdate, controller: new AbortController() };
    active = current;
    container.classList.add('site-forecast-result');
    container.hidden = !settings.enabled;
    container.dataset.estimateStatus = 'loading';
    if (!settings.enabled) { container.dataset.estimateStatus = 'disabled'; onUpdate(); return; }
    let request;
    try { request = payload(context); } catch (error) {
      status(container, error.message, true); container.dataset.estimateStatus = 'unavailable'; onUpdate(); return;
    }
    if (!request.public_access_assumed) {
      status(container, 'ยังไม่ประเมิน: สถานีไม่ได้เปิดให้บุคคลทั่วไปเข้าชาร์จ', true);
      container.dataset.estimateStatus = 'unavailable'; onUpdate(); return;
    }
    status(container, 'กำลังประเมินรถเข้าชาร์จ…');
    onUpdate();
    const key = JSON.stringify(request);
    const timer = setTimeout(() => current.controller.abort(), 60000);
    try {
      let result = cache.get(key);
      if (!result) {
        const response = await fetch('/api/charging-demand/site-preview', { method: 'POST',
          headers: { 'Content-Type': 'application/json' }, body: key, signal: current.controller.signal });
        result = await response.json();
        if (!response.ok) {
          const detail = typeof result.detail === 'string' ? result.detail : '';
          if (/outside.*support/i.test(detail)) throw new Error('พิกัดนี้อยู่นอกพื้นที่ข้อมูลรองรับ จึงยังประเมินคัน/วันไม่ได้');
          if (/calendar year/i.test(detail)) throw new Error('ปีที่เลือกยังไม่มีข้อมูลสถานีอ้างอิงรองรับการประเมิน');
          if (/reference|profile|energy|province/i.test(detail)) throw new Error('จังหวัดนี้ยังไม่มีข้อมูลสถานีอ้างอิงเพียงพอสำหรับประเมินคัน/วัน');
          throw new Error('ยังประเมินไม่ได้ กรุณาตรวจสมมติฐานสถานีหรือทดลองใหม่');
        }
        if (cache.size >= 50) cache.delete(cache.keys().next().value);
        cache.set(key, result);
      }
      if (active !== current || !container.isConnected) return;
      const row = result.scenarios?.[0];
      if (!result.estimate_available || !Number.isFinite(row?.estimated_charging_visits_per_day)) throw new Error('ยังไม่มีผลประเมินรถเข้าชาร์จสำหรับจุดนี้');
      const visits = row.estimated_charging_visits_per_day;
      container.innerHTML = '<div>รถเข้าชาร์จโดยประมาณ</div><div class="sf-number"><strong data-sf-visits></strong><span>คัน/วัน</span></div><div class="sf-detail" data-sf-spec></div><div class="sf-detail" data-sf-energy></div><div class="sf-detail sf-warning" data-sf-limit></div><div class="sf-detail">ยังไม่ยืนยันความแม่นยำรายทำเล รถคันเดิมที่กลับมาชาร์จจะนับอีกครั้ง</div>';
      container.querySelector('[data-sf-visits]').textContent = visits > 0 && visits < 0.05
        ? '< 0.1' : visits.toLocaleString('th-TH', {maximumFractionDigits: result.assumptions.tourism && result.method === 'traffic_scenario' ? 2 : 1});
      container.querySelector('[data-sf-spec]').textContent = `${request.station.max_kw_per_gun} kW × ${settings.cabinets} ตู้ | ${request.station.guns} ช่องจอด | ${request.station.operating_hours} ชม./วัน`;
      if (request.station.operating_hours < 24) container.querySelector('[data-sf-spec]').textContent += ` | สมมติลูกค้าอยู่ในเวลาเปิด ${Math.round(request.station.demand_in_open_hours_share * 100)}%`;
      container.querySelector('[data-sf-energy]').textContent = `${row.site_served_connector_kwh_per_day.toLocaleString('th-TH', {maximumFractionDigits: 1})} kWh/วัน | เฉลี่ย ${result.assumptions.average_session_kwh} kWh/ครั้ง`;
      container.querySelector('[data-sf-limit]').textContent = row.capacity_limited ? 'จำนวนที่ให้บริการถูกจำกัดด้วยกำลังไฟและช่องจอด' : 'อ้างอิงการใช้งานสถานีจริงและแบบจำลองส่วนแบ่งลูกค้า';
      const detail = text => {
        const line = document.createElement('div');
        line.className = 'sf-detail';
        line.textContent = text;
        container.append(line);
      };
      if (result.method === 'traffic_scenario') {
        const a = result.assumptions;
        const source = a.source === 'doh_2568_passenger_1301' ? 'รถยนต์นั่ง ทล.1 กม.836+967 ปี 2568'
          : a.source === 'location_type_default' ? 'ค่าจราจรสมมติตามประเภทพื้นที่' : 'จราจรอ้างอิงของแนวถนน';
        container.querySelector('[data-sf-limit]').textContent = 'กรณีจำลองจากจราจร ไม่รวมลูกค้าประจำนอกเส้นทาง';
        detail(`${source} ${a.flow.toLocaleString('th-TH')} คัน/วัน · ฝั่งเข้าถึง ${a.direction*100}%`);
        detail(`สัดส่วนรถไฟฟ้าในแบบจำลอง ${(a.fleet_share*100).toFixed(2)}% · โอกาสชาร์จ ${(a.probability*100).toFixed(1)}%`);
        detail(`ต้องการชาร์จ ${a.pool.toFixed(1)} คัน/วัน · ส่วนแบ่งจำลอง ${(row.choice_share*100).toFixed(1)}% ก่อนหักเวลาปิดและความพร้อม`);
      }
      const mix = result.assumptions.tourism;
      if (mix) {
        detail(`แหล่งท่องเที่ยว · ${mix.name} ห่าง ${mix.distance_km.toFixed(2)} กม. ในรัศมี ${mix.radius_km} กม.`);
        detail(`ผู้เยี่ยมเยือนทั้งจังหวัด ปี ${mix.year_be} เฉลี่ย ${Math.round(mix.annual_visitors/365).toLocaleString('th-TH')} คน/วัน รวมเทศกาล`);
        if (mix.observed_reference) detail('ใช้ยอดจากสถานีอ้างอิงที่รวมผู้เดินทางแล้ว จึงไม่บวกยอดท่องเที่ยวซ้ำ');
        else {
          detail(`ส่วนแบ่งก่อนลดตามระยะ ${(100*mix.allocated_share).toFixed(1)}% · รถท่องเที่ยวฝั่งเข้าถึง ${mix.accessible_cars.toFixed(1)} คัน/วัน`);
          detail(`รถท่องเที่ยวที่เข้าชาร์จ ${row.tourist_visits.toFixed(3)} คัน/วัน รวมในยอดแล้ว · ผลสุทธิ ${row.tourism_delta > 0 ? '+' : ''}${row.tourism_delta.toFixed(3)} คัน/วัน`);
        }
      }
      if ('wait_minutes' in row) {
        const minutes = n => n < 1 ? 'ต่ำกว่า 1' : n.toFixed(1);
        detail(row.wait_minutes == null ? 'ปริมาณรถถึงขีดจำกัด ควรเพิ่มช่องจอดหรือกำลังไฟ'
          : `รอคิวเฉลี่ย ${minutes(row.wait_minutes)} นาที เมื่อรถเข้ากระจายสม่ำเสมอ`);
        const alt = row.minimum_spec;
        if (alt) detail(`ขนาดขั้นต่ำที่ทดสอบสำหรับยอดรถเท่ากันและรอเฉลี่ยไม่เกิน 5 นาที · ${alt.kw} kW รวม ${alt.bays} ช่องจอด (รอ ${minutes(alt.wait_minutes)} นาที)`);
        else if (visits > 0) detail('ควรประเมินขนาดสถานีเพิ่มเติม');
      }
      const adjusted = window.THEVICalibration(result.calibration, request.station.total_site_kw);
      if (adjusted) {
        const comparison = document.createElement('div');
        comparison.className = 'sf-detail';
        const label = document.createElement('label');
        label.textContent = 'ประเภททำเลสำหรับปรับเทียบ';
        const select = document.createElement('select');
        select.dataset.venueType = '';
        select.style.maxWidth = '100%';
        window.THEVIVenueOptions(select, result.calibration, context.venueType);
        label.append(select);
        function refreshComparison() {
          const current = window.THEVICalibration(result.calibration, request.station.total_site_kw, select.value);
          comparison.dataset.calibrated = current.sessions;
          comparison.textContent = current.text;
        }
        select.onchange = () => {
          context.venueType = select.value;
          refreshComparison();
          onUpdate();
        };
        refreshComparison();
        container.append(label, comparison);
      }
      if (result.missing_competitor_evidence?.length) {
        const note = document.createElement('div'); note.className = 'sf-detail sf-warning';
        note.textContent = 'ข้อมูลคู่แข่งบางแห่งยังไม่ครบ ผลประเมินอาจเปลี่ยนได้'; container.append(note);
      }
      container.dataset.estimateStatus = 'ready';
    } catch (error) {
      if (active !== current || !container.isConnected) return;
      status(container, error.name === 'AbortError' ? 'คำนวณเกินเวลา กรุณาลองใหม่' : error.message, true);
      container.dataset.estimateStatus = 'unavailable';
    } finally {
      clearTimeout(timer);
      if (active === current && container.isConnected) onUpdate();
    }
  }

  function showTourism(layer, data) {
    for (const site of data.tourism_sites || []) {
      L.circle([site.lat, site.lon], {radius: site.radius_km * 1000, color: '#00785c',
        dashArray: '6 5', weight: 2, fill: false, interactive: false}).addTo(layer);
    }
  }

  root.THEVISiteForecast = { showTourism, mountSettings, renderInto, enabled: () => Boolean(settings.enabled), payload };
})(window);
