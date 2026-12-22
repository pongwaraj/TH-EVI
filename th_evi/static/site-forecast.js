(function (root) {
  'use strict';
  const storageKey = 'th-evi.site-visit-assumptions.v1';
  const defaults = { transitOnly:false, dailyKm: 35, publicDC: 25, throughShare: 50, transfer: 100, areaMode: false, poiOverlap: 100, modelReturn: false, nextStop: 150, returnCapture: 50,
    dayDwell: 60, overnight: 30, hotel: 50, areaShare: '', accessMode: 'auto', detour: 1, overlap: 100,
    originWeights: '', startSoc: 90, battery: 60, efficiency: 18, holiday: 1.5,
    festival: 3, festivalDates: '01-01,01-02,04-13,04-14,04-15,12-31', carShare: 70, occupancy: 2.5, touristCharge: 20, enabled: true, power: 120, cabinets: 1, bays: 2, hours: 24,
    availability: 97, activeKw: 60, overhead: 5, sessionKwh: 30, acPower: 7, acMinutes: 60, acCars: "", radius: 3,
    outside: 1, access: 1, openShare: 100, publicAccess: true };
  const months = 'ม.ค. ก.พ. มี.ค. เม.ย. พ.ค. มิ.ย. ก.ค. ส.ค. ก.ย. ต.ค. พ.ย. ธ.ค.'.split(' ');
  const tripFields = [
    ['weight','น้ำหนักกลุ่ม',0,100], ['capacity','แบตเตอรี่ (kWh)',10,250],
    ['initial','ออกเดินทาง (%)',15,100], ['target','ชาร์จระหว่างทางถึง (%)',30,100],
    ['use','kWh ต่อ 100 กม.',5,60]
  ];
  const examples = [[25,40,75,75,16],[50,60,90,80,18],[25,80,95,85,20]];
  Object.assign(defaults, {daytime:false, inboundShare:25, inboundBEV:4, inboundCharge:8});
  defaults.multiTrip = defaults.seasonal = false;
  examples.forEach((row,i) => tripFields.forEach(([key],j) => { defaults[key+i] = row[j]; }));
  months.forEach((_,i) => { defaults['month'+i] = 1; });
  const hotelFields = [
    ['occupancy','อัตราเข้าพัก (%)',60,0,100],['stay_nights','คืนต่อการเข้าพัก',2,1,365],
    ['cars_per_room','รถต่อห้อง',0.8,0,2],['bev_share','รถ BEV ของผู้เข้าพัก (%)',3,0,100],
    ['eligible_parking','เข้าถึงและจอดได้นานพอ (%)',50,0,100],
    ['choose_and_charge','เลือกชาร์จที่หมุดนี้ (%)',20,0,100],
    ['overlap','ซ้ำกับกลุ่มเดิม (%)',100,0,100]
  ];
  Object.assign(defaults,{venueScreen:false,venueRadius:300,hotelTest:false});
  hotelFields.forEach(([key,,v])=>{defaults['venue_'+key]=v;});
  const roadLabels = {local:'คนในพื้นที่', transit:'รถเดินทางผ่าน', commercial:'รถเชิงพาณิชย์'};
  Object.assign(defaults, {directAttempts:0, directOverlap:"", splitRoad:false, transitPct:30, commercialPct:10});
  for (const key of Object.keys(roadLabels)) {
    defaults[key+'Ev'] = '';
    defaults[key+'Charge'] = '';
  }
  const destinations = [
    ['cafe','คาเฟ่',45], ['restaurant','ร้านอาหาร',90],
    ['leisure','ท่องเที่ยว',120], ['hotel','ที่พัก',480]
  ];
  for (const [key,,minutes] of destinations) defaults['park_'+key] = minutes;

  function drawDwell(host) {
    const read = (key,min,max,integer=false) => {
      const raw = settings[key];
      const n = Number(raw);
      return raw != null && String(raw).trim() && n >= min && n <= max &&
        (!integer || Number.isInteger(n)) ? n : NaN;
    };
    const ac = read('acPower',0.1,43);
    const power = read('power',1,960);
    const dc = Math.min(read('activeKw',1,power),
      power*read('cabinets',1,10,true)/read('bays',1,40,true));
    const overhead = read('overhead',0,120);
    const target = settings.sessionKwh === '' ? 30 : read('sessionKwh',1,200);
    const hours = read('hours',1,24);
    const rows = destinations.map(([key,label]) => [key,label,read('park_'+key,0,1440)]);
    if (![ac,dc,overhead,target,hours,...rows.map(row=>row[2])].every(Number.isFinite)) {
      host.textContent = 'ตรวจเวลาจอด 0–1,440 นาที กำลัง AC และสมมติฐานสถานี DC';
      return;
    }
    const note = document.createElement('p');
    const required = kw => Math.ceil(overhead + target*60/kw);
    note.textContent = `เป้า ${target} kWh/ครั้ง รวมเวลาเข้าออก ${overhead} นาที · AC ${ac} kW ใช้ ${required(ac)} นาที · DC ${Number(dc.toFixed(2))} kW/คัน ใช้ ${required(dc)} นาที เมื่อใช้ทุกช่องพร้อมกัน`;
    const table = document.createElement('table');
    const header = table.createTHead().insertRow();
    for (const title of ['ที่จอด','นาที','AC','DC','ถึงเป้า']) {
      const th = document.createElement('th');
      th.scope = 'col';
      th.textContent = title;
      header.append(th);
    }
    const body = table.createTBody();
    for (const [key,label,minutes] of rows) {
      const usable = Math.max(0,Math.min(hours*60,minutes)-overhead);
      const energy = kw => Math.min(target,kw*usable/60);
      const fits = [];
      if (energy(ac) >= target) fits.push('AC');
      if (energy(dc) >= target) fits.push('DC');
      const row = body.insertRow();
      const count = host.dataset[key];
      const display = kw => {
        const value = energy(kw);
        if (value === target) return String(target);
        if (value > 0 && value < 0.05) return '<0.1';
        return Number(value.toFixed(1)) >= target ? '<'+target : Number(value.toFixed(1)).toString();
      };
      for (const value of [label+(count == null ? '' : ' ('+count+')'),minutes,display(ac),display(dc),fits.join('/') || 'ไม่มี']) {
        row.insertCell().textContent = value;
      }
    }
    const footer = document.createElement('p');
    footer.textContent = (host.dataset.hotel != null ? 'วงเล็บแสดงจำนวนสถานที่ใกล้หมุด · ' : '') +
      'พลังงานที่หัวชาร์จ (kWh/ครั้ง) สมมติเริ่มจอดเมื่อเปิดบริการ มีช่องว่างและรถรับไฟได้ตามกำลังที่ตั้งไว้ เวลาจอดเป็นตัวอย่างที่แก้ไขได้ ผลนี้ไม่เพิ่มยอดรถเข้าชาร์จ';
    host.replaceChildren(note,table,footer);
  }

  let settings = { ...defaults }, active = null;
  const cache = new Map();
  try { settings = { ...defaults, ...JSON.parse(localStorage.getItem(storageKey) || '{}') }; } catch (_) {}

  if (!settings.tourVersion && Number(settings.areaShare) === 10) settings.areaShare = '';
  settings.tourVersion = 2;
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
      <details><summary>ตลาด 5 และ 10 กม. · Meta Mall ปี 2569</summary>
        <div class="sf-grid">
          ${input('dailyKm','ระยะขับเฉลี่ย (กม./วัน)','number','min="0" max="300"')}
          ${input('publicDC','พลังงานจาก DC สาธารณะ (%)','number','min="0" max="100"')}
          ${input('throughShare','สัดส่วนดีมานด์ถนนจากนอกพื้นที่ (%)','number','min="0" max="100"')}
          ${input('transfer','น้ำหนักการปรับเทียบ Meta Mall (%)','number','min="0" max="100"')}
        </div>
        <label class="sf-toggle"><input data-sf="transitOnly" type="checkbox">เมื่อแยกกลุ่มรถ ใช้เฉพาะกลุ่มเดินทางผ่านแทนสัดส่วนข้างต้น</label>
        <label class="sf-toggle"><input data-sf="daytime" type="checkbox">ทดลองรถเข้ามาทำงานหรือทำธุระในวันทำงาน</label>
        <div class="sf-detail">ใช้กับแบบจำลองจราจรปี 2569 เท่านั้น ตัวเลขตั้งต้นเป็นตัวอย่าง แบ่งจากรถนอกพื้นที่ที่เข้าถึงสถานีได้หลังหักส่วนซ้ำกับนักท่องเที่ยว</div>
        <div class="sf-grid">
          ${input('inboundShare','มาทำงานหรือทำธุระ (% ของรถนอกพื้นที่)','number','min="0" max="100" step="any"')}
          ${input('inboundBEV','BEV ในกลุ่มนี้ (%)','number','min="0" max="100" step="any"')}
          ${input('inboundCharge','BEV ที่ต้องการชาร์จ DC ระหว่างเดินทาง (%)','number','min="0" max="100" step="any"')}
        </div>
        <div class="sf-detail">จำลองพลังงานรถนั่ง BEV ที่ 18 kWh/100 กม. ประสิทธิภาพ 90% ส่วนที่เหลือชาร์จที่บ้าน ที่ทำงาน หรือ AC ปรับน้ำหนักเป็น 0 เพื่อดูผลก่อนปรับเทียบ</div>
      </details>
      <details><summary>แยกผู้ชาร์จ 5 กลุ่ม</summary>
        <label class="sf-toggle"><input data-sf="splitRoad" type="checkbox">ทดลองแยกกลุ่มในโมเดลจราจร</label>
        <div class="sf-detail">ตัวอย่างสัดส่วนรถหลังหักนักท่องเที่ยวที่ซ้ำแล้ว รถเชิงพาณิชย์นับเฉพาะที่อยู่ในยอดจราจรเดิม ใช้กับทุกหมุดจนกว่าจะปิด</div>
        <div class="sf-grid">
          ${input('transitPct','รถเดินทางผ่าน (%)','number','min="0" max="100" step="0.1"')}
          ${input('commercialPct','รถเชิงพาณิชย์ (%)','number','min="0" max="100" step="0.1"')}
        </div>
        <details><summary>ที่พักและร้านค้าใกล้หมุด • พะเยา</summary>
          <label class="sf-toggle"><input type="checkbox" data-sf="venueScreen">ดูจำนวนสถานที่</label>
          ${input('venueRadius','รัศมีเส้นตรง (เมตร)','number','min="50" max="1000" step="1"')}
          <label class="sf-toggle"><input type="checkbox" data-sf="hotelTest">ทดลองเพิ่มผู้เข้าพักที่มาชาร์จ</label>
          <div class="sf-detail">ใช้กับทุกหมุดพะเยาเมื่อแยกกลุ่มรถ ค่าตัวอย่างยังไม่มีผลสำรวจ จึงตั้งซ้ำไว้ 100% ใช้แทนการกรอกผู้ตั้งใจมาชาร์จเอง</div>
          <div class="sf-grid">${hotelFields.map(([key,title,,min,max])=>input('venue_'+key,title,'number',`min="${min}" max="${max}" step="any"`)).join('')}</div>
        </details>
        <details><summary>ผู้ตั้งใจมาชาร์จ รวมลูกค้าประจำ</summary>
          <div class="sf-detail">ใช้เมื่อเปิดแยกกลุ่มรถและใช้โมเดลจราจรเท่านั้น ค่านี้ใช้กับทุกหมุดจนกว่าจะตั้งเป็นศูนย์ นับครั้งที่ตั้งใจมาสถานีนี้ก่อนหักเวลาปิดและเครื่องขัดข้อง ระบุยอดซ้ำกับรถบนถนนหรือนักท่องเที่ยวโดยนับแต่ละครั้งเพียงครั้งเดียว หากไม่ทราบให้คงยอดรวมเป็นศูนย์</div>
          <div class="sf-grid">
            ${input('directAttempts','ตั้งใจมาชาร์จ (ครั้ง/วัน)','number','min="0" max="100000" step="any"')}
            ${input('directOverlap','ในจำนวนนี้ซ้ำ (ครั้ง/วัน)','number','min="0" max="100000" step="any"')}
          </div>
        </details>
        <div class="sf-detail" data-local-pct></div>
        <div class="sf-detail">เว้นว่างเพื่อใช้อัตราเดิม ปรับสัดส่วนผู้มาเช้าเย็นกลับและผู้พักค้างคืนในหัวข้อขากลับ</div>
        ${Object.entries(roadLabels).map(([k,v])=>`<details><summary>${v}</summary><div class="sf-grid">
          ${input(k+'Ev','สัดส่วน BEV (%)','number','min="0" max="100" step="0.01" placeholder="ตามจังหวัด"')}
          ${input(k+'Charge','โอกาสชาร์จ (%)','number','min="0" max="100" step="0.01" placeholder="ตามพื้นที่"')}
        </div></details>`).join('')}
      </details>
      <details><summary>นักท่องเที่ยวเฉลี่ยตลอดปี</summary>
        <div class="sf-detail">ใช้ยอดทั้งปีรวมวันหยุดและเทศกาล ไม่บวกจำนวนรถซ้ำกับ AADT</div>
        <div data-phayao-outline hidden>
          <label class="sf-toggle"><input type="checkbox" data-show-tourism>แสดงขอบเขตแหล่งท่องเที่ยวพะเยาบนแผนที่</label>
          <div class="sf-detail">เส้นประสีเขียวแสดงพื้นที่อ้างอิง การเปิดหรือปิดเส้นไม่มีผลต่อคะแนน</div>
        </div>
        <div class="sf-grid">
          <label class="sf-toggle"><input data-sf="areaMode" type="checkbox">ทดลองแนวฝั่งและหลายจุด</label>
          ${input('poiOverlap','ผู้มาเยือนซ้ำระหว่างจุด (%)','number','min="0" max="100"')}
          ${input('areaShare','ส่วนแบ่งต่อแหล่ง (%)','number','placeholder="อัตโนมัติ" min="0" max="100" step="1"')}
          ${input('carShare','เดินทางด้วยรถยนต์ (%)','number','min="0" max="100" step="1"')}
          ${input('occupancy','จำนวนคนต่อรถ','number','min="1" max="12" step="0.1"')}
          ${input('touristCharge','โอกาสชาร์จขั้นต่ำ (%)','number','min="0" max="100" step="1"')}
          ${input('battery','แบตเตอรี่ (kWh)','number','min="10" max="250"')}
          ${input('startSoc','แบตฯ เมื่อออกเดินทาง (%)','number','min="15" max="100"')}
          ${input('efficiency','kWh ต่อ 100 กม.','number','min="5" max="60"')}
          ${input('overlap','รถท่องเที่ยวใน AADT (%)','number','min="0" max="100"')}
          <label>ทางเข้าสถานี<select data-sf="accessMode"><option value="auto">ตามข้อมูลเส้นทาง</option><option value="both">เข้าได้สองฝั่ง</option><option value="one">ฝั่งเดียว</option><option value="detour">ระบุระยะอ้อม</option><option value="closed">รถท่องเที่ยวเข้าไม่ได้</option></select></label>
          ${input('detour','ระยะอ้อมรวม (กม.)','number','min="0" max="100" step="0.1"')}
          ${input('holiday','ตัวคูณวันหยุด','number','min="0.1" max="10" step="0.1"')}
          ${input('festival','ตัวคูณเทศกาล','number','min="0.1" max="20" step="0.1"')}
        </div>
        <div class="sf-detail">โหมดทดลองกระจายคนเท่ากันตามแนวฝั่งกว๊านสีเขียวเข้ม เมื่อซ้ำ 100% ใช้ค่าจุดที่ให้ผลมากที่สุด เมื่อซ้ำ 0% รวมทุกจุด หากกำหนดส่วนแบ่งเองจะใช้เป็นเพดานเดียวตามระยะของจุดที่เข้าถึงได้มากที่สุด</div>
        ${input('festivalDates','วันเทศกาล (เดือน-วัน คั่นด้วยจุลภาค)','text','')}
        ${input('originWeights','น้ำหนักต้นทาง (ว่าง = จำลองตามทะเบียนรถและระยะทาง)','text','placeholder="เชียงใหม่:60,เชียงราย:40"')}
        <div class="sf-detail">ค่าทดสอบใช้กับทุกหมุดจนกว่าจะเปลี่ยน โหมดเดิมเลือกแหล่งเดียวเมื่อวงซ้อนกัน ส่วนแบ่งเริ่มต้น 30% สำหรับกว๊านพะเยา 10% สำหรับแหล่งทั่วไป 5% สำหรับตลาดและพิพิธภัณฑ์ ปรับไม่ให้รวมเกิน 100% ในโหมดอัตโนมัติ</div>
      </details>
      <details><summary>กลุ่มรถและการชาร์จระหว่างทาง</summary>
        <label class="sf-toggle"><input data-sf="multiTrip" type="checkbox">จำลองรถหลายกลุ่ม</label>
        <div class="sf-detail">ใช้ค่าตัวอย่างแทนรถแบบเดียวสำหรับนักท่องเที่ยวทุกหมุด ปรับน้ำหนักได้ตามสัดส่วน ใส่ 0 เพื่อตัดกลุ่มออก คิดจุดชาร์จเมื่อแบตเหลือ 15%</div>
        ${examples.map((_,i)=>`<details><summary>กลุ่มที่ ${i+1}</summary><div class="sf-grid">${tripFields.map(([key,label,min,max])=>input(key+i,label,'number',`min="${min}" max="${max}" step="0.1"`)).join('')}</div></details>`).join('')}
      </details>
      <details><summary>ฤดูกาลท่องเที่ยวรายเดือน</summary>
        <label class="sf-toggle"><input data-sf="seasonal" type="checkbox">ปรับน้ำหนักรายวันตามเดือน</label>
        <div class="sf-detail">เริ่มที่ 1 ทุกเดือน ตัวอย่างเช่น 2 เพิ่มน้ำหนักเป็นสองเท่า รวมวันหยุดและเทศกาลแล้วปรับให้ยอดทั้งปีเท่าเดิม</div>
        <div class="sf-grid">${months.map((label,i)=>input('month'+i,label,'number','min="0" max="100" step="0.1"')).join('')}</div>
      </details>
      <details><summary>จำลองขากลับและการพักค้างคืน</summary>
        <label class="sf-toggle"><input type="checkbox" data-sf="modelReturn">ใช้กับรถนักท่องเที่ยว</label>
        <div class="sf-detail">ค่าตัวอย่างสำหรับทดสอบทุกหมุด ยังไม่มีผลสำรวจยืนยัน ระบบใช้ระยะที่สั้นกว่าระหว่างทางกลับและจุดชาร์จถัดไป พร้อมสำรองแบตเตอรี่ 15%</div>
        <div class="sf-grid">
          ${input('nextStop','จุดชาร์จถัดไป (กม.)','number','min="0.1" max="2000" step="0.1"')}
          ${input('returnCapture','ผู้ที่แบตไม่พอและเลือกชาร์จก่อนกลับ (%)','number','min="0" max="100"')}
          ${input('dayDwell','เวลาจอดของผู้มาเช้าเย็นกลับ (นาที)','number','min="0" max="1440"')}
          ${input('overnight','นักท่องเที่ยวที่ค้างคืน (%)','number','min="0" max="100"')}
          ${input('hotel','ผู้ค้างคืนที่ใช้ที่ชาร์จโรงแรมแทน DC (%)','number','min="0" max="100"')}
        </div>
      </details>
      <details><summary>เทียบ AC กับ DC ตามเวลาจอด</summary>
        <div class="sf-grid">${destinations.map(([key,label]) =>
          input('park_'+key,label+' (นาที)','number','min="0" max="1440"')).join('')}</div>
        <p>ปรับกำลัง AC ในหัวข้อคำนวณ AC และปรับเป้าพลังงานต่อครั้งในสมมติฐานสถานี</p>
        <div class="sf-dwell" aria-live="polite"></div>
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
    drawDwell(container.querySelector(".sf-dwell"));
    function updateArea() {
      container.querySelector('[data-sf="poiOverlap"]').disabled = !settings.areaMode || settings.areaShare !== '';
    }
    function showLocal() {
      const local = 100 - Number(settings.transitPct) - Number(settings.commercialPct);
      container.querySelector('[data-local-pct]').textContent = local < -1e-9 ?
        'สัดส่วนรวมเกิน 100%' : 'คนในพื้นที่ที่เหลือ ' + Math.max(0,local).toFixed(1) + '%';
    }
    showLocal();
    updateArea();
    container.querySelectorAll('[data-sf]').forEach(element => {
      const key = element.dataset.sf;
      if (element.type === 'checkbox') element.checked = Boolean(settings[key]);
      else element.value = settings[key];
      element.addEventListener('change', () => {
        settings[key] = element.type === 'checkbox' ? element.checked : element.value;
        if (key === 'transitPct' || key === 'commercialPct') showLocal();
        if (key === 'areaMode') redrawTourism();
        if (key === 'areaMode' || key === 'areaShare') updateArea();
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
        document.querySelectorAll('.sf-dwell').forEach(drawDwell);
        if (key.startsWith('park_')) return;
        if (['acPower','acMinutes','acCars'].includes(key)) { acEnergy(); return; }
        cache.clear();
        if (active?.container.isConnected) renderInto(active.container, active.context, active.onUpdate);
      });
    });
    container.querySelector('[data-sf-fields]').hidden = !settings.enabled;
  }

  const pinCounts = new Map();
  const pinKey = c => JSON.stringify([c.province,c.year,c.lat,c.lon]);

  const destinationPins = new Map();

  function explainMarket(container, context, result, market, primary) {
    const screen = context.screening;
    const box = document.createElement('div');
    box.className = 'sf-balance';
    const line = (text, strong=false) => {
      const el = document.createElement(strong ? 'strong' : 'div');
      el.textContent = text;
      box.append(el);
    };
    if (screen) {
      const layer = screen.metric === 'net' ? 'โอกาสหลังหักการแข่งขัน' : 'ความต้องการในพื้นที่';
      const size = screen.resolution > 0 ? ' · ช่อง '+screen.resolution+' กม.' : '';
      line(`${layer}${size} · ความเข้ม ${(100*screen.intensity).toFixed(1)}%`,true);
      line('เปอร์เซ็นต์ใช้เทียบคะแนนพื้นที่ในแผนที่นี้เท่านั้น ยอดของสถานีขึ้นกับจำนวนครั้งชาร์จในตลาดและโอกาสที่ลูกค้าจะเลือกหมุดนี้');
    }
    if (primary && market.allocation) {
      const a = market.allocation;
      const total = market.rings[1].market_visits;
      const fmt = n => n > 1e-8 && n < .005 ? '<0.01' : n.toFixed(2);
      const pct = total > 0 ? ' ('+(100*a.served/total).toFixed(1)+'% ของตลาด)' : '';
      line(`ตลาด 10 กม. · ${fmt(total)} ครั้ง/วัน`,true);
      line(`คาดว่าเลือกสถานีเดิม ${fmt(a.rivals)} · ทางเลือกอื่น ${fmt(a.outside)} · เลือกหมุดนี้ ${fmt(a.selected)}`);
      line(`หักช่วงปิดหรือไม่พร้อม ${fmt(a.unavailable)} · เกินกำลังให้บริการ ${fmt(a.capacity_loss)}`);
      line(`รับได้สุทธิ ${fmt(a.served)} ครั้ง/วัน${pct}`,true);
      if (screen?.intensity >= .75 && a.served < 1) {
        line('คะแนนพื้นที่สูง แต่สถานีรับได้เฉลี่ยต่ำกว่า 1 ครั้ง/วัน ตรวจยอดตลาด ส่วนแบ่ง และเวลาเปิดก่อนประเมินการลงทุน');
      }
      const source = {window_estimate:'ประมาณจากยอดนับบางช่วงของวัน',pin_input:'ผู้ใช้กรอกยอดรถผ่าน',road_proxy:'ใช้จุดนับบนถนนแทนหน้าสถานี',
        default:'ใช้ค่ารถผ่านตั้งต้นตามประเภททำเล'}[result.evidence?.traffic_basis];
      line('ความเชื่อมั่นจำกัด · '+(source ? source+' · ' : '')+'ยังไม่มีการยืนยันยอดชาร์จรายหมุด ส่วนแบ่งสถานีเดิมเป็นค่าจำลองก่อนตรวจความจุของแต่ละแห่ง');
    } else if (market?.allocation) {
      line('ยอดหลักมาจากการแยกกลุ่มรถ ตารางตลาด 10 กม. เป็นอีกกรณีหนึ่ง');
    }
    if (box.childElementCount) container.append(box);
  }

  function validationPanel(container, basis, market) {
    const panel = document.createElement('details');
    panel.className = 'sf-market sf-detail';
    panel.dataset.marketValidation = '';
    const title = document.createElement('summary');
    title.textContent = 'ผลทดสอบเชียงใหม่และผลต่อตัวเลขที่หมุดนี้';
    panel.append(title);
    const note = text => {
      const p = document.createElement('p');
      p.textContent = text;
      panel.append(p);
    };
    const daily = basis.calibration.daily_holdout;
    if (daily) {
      note(`Meta Mall · ใช้ 13 พ.ย.–3 ธ.ค. 2569 ปรับสูตร แล้วทดสอบ 4–17 ธ.ค. คลาดเคลื่อนสัมบูรณ์เฉลี่ย ${daily.mae.toFixed(2)} ครั้ง/วัน · คาดสูงหรือต่ำกว่าจริงเฉลี่ย ${daily.bias >= 0 ? '+' : ''}${daily.bias.toFixed(2)} ครั้ง/วัน`);
    }
    const scores = basis.cross_site?.scores;
    if (scores) {
      note('ทดสอบข้ามสถานี · ปรับสูตรจาก Meta Mall 23 ต.ค.–5 พ.ย. แล้วเทียบยอดเฉลี่ย 6–12 พ.ย. 2569 ที่สำนักงานและอพาร์ตเมนต์ ยิ่งคลาดเคลื่อนน้อยยิ่งดี');
      const table = document.createElement('table');
      const line = values => {
        const row = table.insertRow();
        for (const value of values) row.insertCell().textContent = value;
      };
      line(['น้ำหนักเชียงใหม่','0%','50%','100%']);
      for (const [label,series] of [['คลาดเคลื่อนฐาน',scores.baseline],['คลาดเคลื่อนย่านธุรกิจ',scores.activity]]) {
        line([label,...series.map(m=>m.mae.toFixed(2))]);
      }
      line(['ยอดที่หมุดนี้',...market.transfer_sensitivity.map(v=>v.toFixed(2))]);
      panel.append(table);
      note('หน่วยครั้ง/วัน · สองแถวแรกใช้ค่าเฉลี่ยของความคลาดเคลื่อนสัมบูรณ์รายสถานี เทียบแบบจำลองคนในพื้นที่กับยอดรวมจริงเพียง 2 สถานี จึงยังสรุปน้ำหนักที่เหมาะกับพะเยาไม่ได้');
    } else {
      note('ข้อมูลสำหรับทดสอบข้ามสถานีไม่ครบ');
      note('ยอดที่หมุดนี้ เมื่อตั้งน้ำหนัก 0%, 50%, 100% ตามลำดับ (ครั้ง/วัน) · '+market.transfer_sensitivity.map(v=>v.toFixed(2)).join(' / '));
    }
    note(`ยอดที่หมุดเป็นกรณีจำลองตลาด 10 กม. ใช้ข้อมูล Meta Mall ทั้ง 35 วัน น้ำหนักที่ตั้งไว้ ${Number((100*basis.transfer).toFixed(2))}% · ยังไม่ได้ทดสอบกับยอดจริงในพะเยา`);
    container.append(panel);
  }

  function destinationPanel(container, context, onUpdate, market, config) {
    const key = pinKey(context);
    const panel = document.createElement('details');
    panel.className = 'sf-destination';
    panel.open = Boolean(config);
    const fields = [
      ['arrivals','ผู้มาใช้บริการใหม่ (คน/วัน)',0,1000000],
      ['car_share','เดินทางด้วยรถยนต์ (%)',0,100],
      ['persons_per_car','คนต่อรถหนึ่งคัน',1,100],
      ['bev_share','รถ BEV (%)',0,100],
      ['charge_probability','BEV ที่ต้องการชาร์จ DC (%)',0,100],
      ['capture','ผู้ที่เลือกสถานีนี้จากกลุ่มที่ต้องการชาร์จ (%)',0,100],
      ['overlap','โอกาสชาร์จที่ซ้ำกับฐานเดิม (%)',0,100],
      ['dwell_minutes','เวลาจอด (นาที)',0,1440]
    ];
    const rates = new Set(['car_share','bev_share','charge_probability','capture','overlap']);
    panel.innerHTML = `<summary>ทดลองยอดชาร์จจากลูกค้าของสถานที่</summary>
      <p>กรอกทีละแห่ง เฉพาะหมุดนี้จนกว่าจะโหลดหน้าใหม่ ใช้จำนวนคนเข้าใหม่เฉลี่ยทั้งวัน สำหรับที่พักให้นับเฉพาะผู้เช็กอิน</p>
      <label>ประเภทสถานที่<select data-venue-kind>${destinations.map(([k,label])=>
        `<option value="${k}">${label}</option>`).join('')}</select></label>
      <div class="sf-inputs">${fields.map(([k,label,min,max])=>
        `<label>${label}<input type="number" required step="any" min="${min}" max="${max}" data-dest="${k}"></label>`).join('')}</div>
      <p>ระบุส่วนซ้ำกับคนในพื้นที่ รถผ่าน และนักท่องเที่ยวรวมกันเพียงครั้งเดียว หากไม่ทราบให้ลอง 100% ก่อน เวลาจอดเริ่มจากตาราง AC/DC และปรับเฉพาะการทดลองนี้ได้</p>
      <button type="button" data-dest-apply>คำนวณเปรียบเทียบ</button>
      <button type="button" data-dest-clear>ล้างการทดลอง</button>
      <div role="alert"></div><div data-dest-result aria-live="polite"></div>`;
    const kind = panel.querySelector('select');
    const inputs = [...panel.querySelectorAll('[data-dest]')];
    const output = panel.querySelector('[data-dest-result]');
    const alert = panel.querySelector('[role=alert]');
    const setDwell = () => {
      panel.querySelector('[data-dest="dwell_minutes"]').value = settings['park_'+kind.value];
    };
    kind.onchange = setDwell;
    if (config) {
      kind.value = config.venue;
      for (const field of inputs) {
        const k = field.dataset.dest;
        field.value = rates.has(k) ? Number((config[k]*100).toFixed(10)) : config[k];
      }
      const d = market.destination_comparison;
      if (d) {
        const fmt = n => n > 0 && n < .005 ? '<0.01' : n.toFixed(2);
        output.textContent = [
          `รถ ${fmt(d.cars)} เที่ยว/วัน · BEV ${fmt(d.bev)} เที่ยว/วัน`,
          `เลือกสถานี ${fmt(d.attempts)} · ซ้ำ ${fmt(d.duplicate)} · หลังหักซ้ำ เวลาเปิดและความพร้อม ${fmt(d.eligible)} ครั้ง/วัน`,
          d.reaches_target ? 'ชาร์จถึงเป้าได้ในเวลาจอด' :
            `จ่ายได้ ${fmt(d.available_kwh)} kWh/ครั้ง ต่ำกว่าเป้า จึงยังไม่นับการชาร์จบางส่วน`,
          `เพิ่มสุทธิ ${fmt(d.extra_visits)} ครั้ง/วัน · ${fmt(d.extra_kwh)} kWh/วัน`,
          `สถานีในตลาด 10 กม. จาก ${fmt(market.station_visits)} เป็น ${fmt(d.station_visits)} ครั้ง/วัน`,
          'สมมติว่าครองช่องตลอดเวลาจอด ใช้กำลังที่เหลือจากฐานเดิม ผลทดลองยังไม่ยืนยัน ห้ามบวกซ้ำกับผลอื่น'
        ].join('\n');
      }
    } else setDwell();
    panel.oninput = () => { output.textContent = ''; alert.textContent = ''; };
    panel.querySelector('[data-dest-apply]').onclick = () => {
      const values = {venue:kind.value};
      for (const field of inputs) {
        if (!field.validity.valid) {
          alert.textContent = 'กรุณาตรวจช่อง ' + field.parentElement.textContent;
          field.focus();
          return;
        }
        const k = field.dataset.dest;
        values[k] = field.valueAsNumber / (rates.has(k) ? 100 : 1);
      }
      destinationPins.set(key,values);
      renderInto(container,context,onUpdate);
    };
    panel.querySelector('[data-dest-clear]').onclick = () => {
      destinationPins.delete(key);
      renderInto(container,context,onUpdate);
    };
    container.append(panel);
  }

  function roadDetails(detail, a) {
    const road = a.phayao_road;
    if (!road) return;
    const c = road.counter;
    const zone = {city_center:'ใจกลางเมือง',destination:'แหล่งปลายทาง',suburban:'ชานเมือง',
      highway:'แบบจำลองแนวถนนสายหลัก'}[road.location_type] || 'พื้นที่ทั่วไป';
    const tourism = a.tourism?.tier === 'landmark' || a.tourism?.matched_sites?.some(s=>s.tier === 'landmark');
    detail(`บริบทหมุด · ${zone}${tourism ? ' · อยู่ในเขตท่องเที่ยวกว๊านพะเยาตามแบบจำลอง' : ''} · ระยะตรงถึงขอบกว๊าน ${(road.shore_m/1000).toFixed(2)} กม.`);
    if (road.link === 'unmatched' && road.location_type === 'highway') {
      detail('จุดกิจกรรมในช่องแผนที่อาจทำให้ระบบจัดเป็นถนนสายหลัก ยังยืนยันไม่ได้ว่าหมุดติดทางหลวง');
    }
    if (c) {
      const label = !c.matched ? 'จุดนับใกล้สุดที่ผ่านเกณฑ์ข้อมูล ไม่ได้นำยอดมาใช้' :
        road.link === 'section' ? 'อ้างอิงตอนทางเดียวกัน' : 'ตรงแนวถนนใกล้จุดนับ';
      detail(`${label} · ทล.${c.route} กม.${c.km} ห่างประมาณ ${c.distance_km.toFixed(2)} กม. (ตำแหน่งประมาณ)`);
      detail(`กรมทางหลวง 2568 · รถยนต์นั่งสองทิศทาง ${c.passenger_aadt.toLocaleString('th-TH')} จากรถรวม ${c.total_aadt.toLocaleString('th-TH')} คัน/วัน`);
    }
    if (a.source === 'location_type_default') detail('ยังไม่มีจุดนับตรงแนวถนนของหมุดนี้ ใช้ยอดนับหน้าสถานีแทนค่าตั้งต้นได้ด้านล่าง');
    if (a.original_traffic) detail(`ฐานก่อนกรอก ${a.original_traffic.flow.toLocaleString('th-TH')} คัน/วัน · ใช้ยอดที่กรอกแทนแล้ว`);
  }

  function countPanel(container, context, onUpdate, a) {
    const panel = document.createElement('details');
    panel.className = 'sf-counts';
    panel.open = Boolean(a.pin_traffic);
    panel.innerHTML = `<summary>จำนวนรถหน้าหมุดนี้</summary>
      <p>นับรถยนต์นั่งทั้งสองทิศทางและรถที่เข้าถึงสถานีได้ในช่วงเดียวกัน ใช้แทนยอดเดิมเฉพาะหมุดและปีนี้จนกว่าจะโหลดหน้าใหม่</p>
      <label>วิธีนับ<select data-count-mode><option value="full">นับเต็มวัน</option><option value="window">ทดลองจากช่วงหนึ่งในวันเดียว</option></select></label>
      <label data-full>จำนวนวันเต็ม (24 ชม.)<input type="number" min="1" max="366" data-count="full_days"></label>
      <div data-window hidden>
        <label>ช่วงที่นับคิดเป็นกี่ % ของรถทั้งวัน<input type="number" min="0" max="100" step="any" data-count="window_share"></label>
        <p>ใช้สัดส่วนจากข้อมูลรายชั่วโมงบนถนนเดียวกันและวันประเภทเดียวกัน เช่น นับได้ 600 คันในช่วงที่มีรถ 10% ของวัน จะประมาณได้ 6,000 คัน/วัน หากไม่ทราบสัดส่วนให้ใช้ยอดเต็มวัน</p>
      </div>
      <div class="sf-inputs">
      <label>รถสองทิศรวม (คัน)<input type="number" min="1" max="1000000000" data-count="total"></label>
      <label>ในจำนวนนี้เข้าถึงได้ (คัน)<input type="number" min="0" max="1000000000" data-count="accessible"></label>
      </div><button type="button" data-apply>ใช้ยอดนี้</button>
      <button type="button" data-clear>คืนค่าเดิม</button><div role="alert"></div>`;
    const key = pinKey(context);
    const mode = panel.querySelector('[data-count-mode]');
    const inputs = [...panel.querySelectorAll('[data-count]')];
    const alert = panel.querySelector('[role=alert]');
    mode.value = a.pin_traffic?.window_share ? 'window' : 'full';
    mode.onchange = () => {
      panel.querySelector('[data-full]').hidden = mode.value !== 'full';
      panel.querySelector('[data-window]').hidden = mode.value !== 'window';
      for (const input of inputs) input.value = '';
      alert.textContent = '';
    };
    mode.onchange();
    for (const input of inputs) {
      const k = input.dataset.count;
      const value = a.pin_traffic?.[k];
      if (value != null) input.value = k === 'window_share' ? value*100 : value;
    }
    panel.querySelector('[data-apply]').onclick = () => {
      const sample = mode.value === 'window';
      const enabled = inputs.filter(i=>i.dataset.count !== (sample ? 'full_days' : 'window_share'));
      const v = Object.fromEntries(enabled.map(i=>[i.dataset.count,i.valueAsNumber]));
      if (enabled.some(i=>!Number.isFinite(i.valueAsNumber) || !i.validity.valid) || v.accessible>v.total) {
        alert.textContent='ตรวจจำนวนรถและกรอกทุกช่อง รถที่เข้าถึงได้ต้องไม่เกินยอดรวม';
        return;
      }
      if (sample) {
        v.window_share /= 100;
        if (!(v.window_share > 0) || v.total/v.window_share > 1e9) {
          alert.textContent='ตรวจสัดส่วนรถ ต้องมากกว่า 0% และยอดประมาณต้องไม่เกิน 1,000 ล้านคัน/วัน';
          return;
        }
      }
      pinCounts.set(key,v);
      renderInto(container,context,onUpdate);
    };
    panel.querySelector('[data-clear]').onclick = () => {
      pinCounts.delete(key);
      renderInto(container,context,onUpdate);
    };
    container.append(panel);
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
    const origins = {};
    if (settings.originWeights.trim()) {
      for (const part of settings.originWeights.split(',')) {
        const pair = part.split(':').map(v => v.trim());
        if (pair.length !== 2 || !pair[0] || !(Number(pair[1]) > 0) || !Number.isFinite(+pair[1])) throw new Error('ระบุจังหวัดต้นทางและน้ำหนัก เช่น เชียงใหม่:60,เชียงราย:40');
        origins[pair[0]] = Number(pair[1]);
      }
    }
    const profiles = [];
    if (settings.multiTrip) {
      examples.forEach((_,i) => {
        const weight = number('weight'+i, 0, 100);
        if (weight) profiles.push({weight, battery_kwh:number('capacity'+i,10,250),
          start_soc:number('initial'+i,15,100)/100, stop_soc:number('target'+i,30,100)/100,
          kwh_per_km:number('use'+i,5,60)/100});
      });
      if (!profiles.length) throw new Error('ระบุน้ำหนักรถอย่างน้อยหนึ่งกลุ่ม');
    }
    const monthWeights = settings.seasonal ? months.map((_,i)=>number('month'+i,0,100)) : null;
    if (monthWeights && !monthWeights.some(Boolean)) throw new Error('ระบุน้ำหนักอย่างน้อยหนึ่งเดือน');
    const hours = number('hours', 1, 24);
    let road_groups;
    if (settings.splitRoad) {
      const transit = number('transitPct',0,100), commercial = number('commercialPct',0,100);
      if (transit + commercial > 100 + 1e-9) throw new Error('สัดส่วนรถเดินทางผ่านและรถเชิงพาณิชย์รวมกันเกิน 100%');
      const shares = {local:Math.max(0,100-transit-commercial), transit, commercial};
      const rate = key => settings[key] === '' ? null : number(key,0,100)/100;
      road_groups = Object.fromEntries(Object.entries(shares).map(([k,v]) =>
        [k, {share:v/100, bev_share:rate(k+'Ev'), charge_probability:rate(k+'Charge')}]));
    }
    let direct_visits;
    if (road_groups && number('directAttempts',0,100000)>0) {
      const attempts = Number(settings.directAttempts);
      if (String(settings.directOverlap).trim()==='') throw new Error('ระบุจำนวนครั้งที่ซ้ำ หากไม่มีให้ใส่ 0');
      direct_visits = {attempts_per_day:attempts, already_in_road_or_tourism:number('directOverlap',0,attempts)};
    }
    let venue_radius_m, hotel_scenario;
    if (settings.venueScreen && ['พะเยา','Phayao'].includes(context.province)) {
      venue_radius_m = number('venueRadius',50,1000,true);
      if (settings.hotelTest) {
        if (!road_groups || direct_visits) throw new Error('เปิดแยกกลุ่มรถและตั้งจำนวนผู้ตั้งใจมาชาร์จเองเป็นศูนย์ก่อน');
        hotel_scenario = Object.fromEntries(hotelFields.map(([key,,,min,max])=>
          [key,number('venue_'+key,min,max)/(max===100 ? 100 : 1)]));
      }
    }
    return { pin_traffic: pinCounts.get(pinKey(context)), venue_radius_m, hotel_scenario, direct_visits, road_groups, allow_traffic_scenario: true, province: context.province, lat: context.lat, lon: context.lon, year: context.year,
      market: Number(context.year) === 2026 ? { daily_km: number('dailyKm',0,300),
        ...(!road_groups && destinationPins.has(pinKey(context)) ?
          {destination:destinationPins.get(pinKey(context))} : {}),
        ...(settings.daytime ? {daytime:{weekday_share:number('inboundShare',0,100)/100,
          bev_share:number('inboundBEV',0,100)/100, charge_probability:number('inboundCharge',0,100)/100}} : {}),
        transit_only:Boolean(road_groups && settings.transitOnly), public_dc_share: number('publicDC',0,100)/100, through_share: number('throughShare',0,100)/100,
        transfer: number('transfer',0,100)/100 } : null,
      tourism: {...(settings.splitRoad ? {overnight_share:number('overnight',0,100)/100} : {}),
        area_mode:settings.areaMode,
        poi_overlap: settings.areaMode && settings.areaShare === '' ? number('poiOverlap',0,100)/100 : 1,
        trip_profiles: profiles, month_weights: monthWeights, model_return: settings.modelReturn,
        ...(settings.modelReturn ? {next_stop_km: number('nextStop', .1, 2000),
          return_capture: number('returnCapture', 0, 100)/100, day_dwell_minutes: number('dayDwell', 0, 1440),
          overnight_share: number('overnight', 0, 100)/100, hotel_substitution: number('hotel', 0, 100)/100} : {}),
        area_share: settings.areaShare === '' ? null : number('areaShare', 0, 100)/100,
        origin_weights: origins, battery_kwh: number('battery',10,250), start_soc: number('startSoc',15,100)/100,
        kwh_per_km: number('efficiency',5,60)/100, overlap: number('overlap',0,100)/100,
        access_mode: settings.accessMode, detour_km: number('detour',0,100),
        holiday_weight: number('holiday',0.1,10), festival_weight: number('festival',0.1,20),
        festival_dates: settings.festivalDates.split(',').map(v=>v.trim()).filter(Boolean), car_share: number('carShare', 0, 100)/100,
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

  function segmentTable(row) {
    const table = document.createElement('table');
    table.className = 'sf-segments';
    table.innerHTML = '<caption>ผลจำลองต่อวัน</caption><thead><tr><th>กลุ่ม</th><th>ครั้ง</th><th>kWh</th></tr></thead>';
    const names = {...roadLabels, day_trip:'มาเช้าเย็นกลับ', overnight:'พักค้างคืน'};
    if (row.served_segments.direct) names.direct = 'ตั้งใจมาชาร์จเพิ่มสุทธิ';
    const keys = Object.keys(names);
    // Largest remainders keep the displayed rows additive at both precisions.
    function rounded(metric, total, scale) {
      const raw = keys.map(k=>row.served_segments[k][metric]*scale);
      const ticks = raw.map(Math.floor);
      const left = Math.round(total*scale) - ticks.reduce((a,b)=>a+b,0);
      const order = keys.map((_,i)=>i).sort((a,b)=>(raw[b]-ticks[b])-(raw[a]-ticks[a]));
      for (const i of order.slice(0,Math.max(0,left))) ticks[i]++;
      return ticks.map(v=>v/scale);
    }
    const counts = rounded('sessions',row.estimated_charging_visits_per_day,100);
    const energy = rounded('kwh',row.site_served_connector_kwh_per_day,10);
    const body = table.createTBody();
    function line(label, count, kwh) {
      const tr = body.insertRow();
      for (const v of [label, count.toFixed(2), kwh.toFixed(1)]) tr.insertCell().textContent=v;
    }
    keys.forEach((k,i)=>line(names[k],counts[i],energy[i]));
    line('รวม', Math.round(row.estimated_charging_visits_per_day*100)/100,
      Math.round(row.site_served_connector_kwh_per_day*10)/10);
    return table;
  }

  function compareCompetition(current, request, result, base) {
    const {container, onUpdate} = current;
    const rivals = result.assumptions.competitors;
    if (!rivals?.length) return;
    const box = document.createElement('details');
    box.className = 'sf-rivals';
    box.innerHTML = '<summary></summary><div class="sf-detail">ปรับน้ำหนักการแข่งขันเฉพาะหมุดนี้ 100% คือค่าเดิม 50% คือลดครึ่งหนึ่ง 0% คือไม่นับในการทดลอง ค่าเดิมใช้ระยะเส้นตรง</div><div class="sf-list"></div><button type="button">คืนค่าเดิม</button><div class="sf-detail" role="status"></div>';
    box.querySelector('summary').textContent = 'จำลองการแข่งขัน · ' + rivals.length + ' สถานี DC';
    const list = box.querySelector('.sf-list');
    const output = box.querySelector('[role=status]');
    const routes = result.assumptions.rival_routes;
    let mode;
    if (routes) {
      const panel = document.createElement('div');
      panel.className = 'sf-detail sf-road';
      panel.innerHTML = '<select data-road-mode aria-label="วิธีคิดระยะคู่แข่ง"><option value="straight">ระยะเส้นตรง</option><option value="balanced">เฉลี่ยผลการแข่งขันสองทิศทาง</option><option value="outbound">จากหมุดไปคู่แข่ง</option><option value="inbound">จากคู่แข่งกลับมาที่หมุด</option></select><div></div><a href="https://www.openstreetmap.org/copyright" target="_blank" rel="noopener">© OpenStreetMap contributors</a>';
      panel.querySelector('div').textContent = 'OSRM ' + routes.retrieved + ' · มีเส้นทาง ' + routes.matched +
        ' แห่ง · ใช้เส้นตรงสำรอง ' + routes.fallback + ' แห่ง · เวลาโดยประมาณ ยังไม่ยืนยันทางเข้า';
      mode = panel.querySelector('select');
      mode.onchange = refresh;
      list.before(panel);
    }
    const controls = [];
    const primary = Boolean(base.market && !request.road_groups);
    const visits = row => primary ? row.market.station_visits : row.estimated_charging_visits_per_day;
    const describe = row => {
      const energy = primary ? row.market.energy : row.site_served_connector_kwh_per_day;
      const share = primary ? row.market.rings[1].station_fraction : row.choice_share;
      return visits(row).toFixed(2) + ' ครั้ง/วัน · ' + energy.toFixed(1) + ' kWh/วัน · ' +
        (primary ? 'ส่วนแบ่งตลาด 10 กม. หลังจำกัดบริการ ' : 'ส่วนแบ่งรถผ่านก่อนจำกัดบริการ ') +
        (share == null ? 'ไม่มีตลาด' : (100*share).toFixed(2)+'%');
    };
    const unknownHours = r => !r.opening_hours || r.opening_hours.trim().toLowerCase() === 'unknown';
    const canShare = r => !r.total_site_kw && r.compatible_guns > 1 && r.max_kw > 0;
    const audit = document.createElement('div');
    audit.className = 'sf-detail sf-audit';
    audit.innerHTML = `<p>ทดลองเฉพาะสถานีในรายชื่อนี้ · รอยืนยันจากผู้ให้บริการ ${rivals.filter(r=>r.verification_status==='public_listing_needs_operator_verification').length} แห่ง · ไม่ทราบเวลาเปิด ${rivals.filter(unknownHours).length} แห่ง</p>
      <label>สมมติเวลาเปิดเฉพาะสถานีที่ไม่ทราบเวลา<select data-rival-hours>
      <option value="24">ไม่ลด</option><option value="16">16 ชม.</option><option value="12">12 ชม.</option><option value="8">8 ชม.</option></select></label>
      <label>ทดลองให้กำลังสูงสุดเป็นกำลังรวม แบ่งเท่ากันทุกหัวที่รองรับ เฉพาะสถานีที่ไม่ทราบกำลังรวม (${rivals.filter(canShare).length} แห่ง)<input type="checkbox" data-rival-shared></label>
      <small>สมมติรถกระจายเท่ากันตลอดวัน น้ำหนักการเข้าถึงรายแห่งคูณกับสัดส่วนเวลาเปิดและตัวคูณกำลัง ระวังหักข้อจำกัดเดียวกันซ้ำ</small>`;
    const shared = audit.querySelector('[data-rival-shared]');
    const hoursTrial = audit.querySelector('[data-rival-hours]');
    shared.disabled = !rivals.some(canShare);
    hoursTrial.disabled = !rivals.some(unknownHours);
    shared.onchange = hoursTrial.onchange = refresh;
    list.before(audit);
    const scope = document.createElement('small');
    scope.textContent = (primary ? 'เทียบกับยอดหลักตลาด 10 กม. รวมคนในพื้นที่ รถผ่าน และผู้เดินทาง' : 'เทียบกับยอดหลักแบบจำลองจราจร') +
      (routes ? ' · ระยะขับใช้เฉพาะรถผ่านและผู้เดินทาง ระยะจากบ้านยังใช้เส้นตรง' : ' · ไม่มีเส้นทางขับที่จับคู่ได้ ใช้ระยะเส้นตรง');
    audit.before(scope);
    const baseline = 'ค่าเดิม ' + describe(base);
    output.textContent = baseline;
    let pending;
    async function refresh() {
      pending?.abort();
      pending = null;
      box.querySelector('.sf-segments')?.remove();
      const weights = {};
      controls.forEach((control,index)=>{
        const r = rivals[index];
        const time = unknownHours(r) ? Number(hoursTrial.value)/24 : 1;
        const power = shared.checked && canShare(r) ? 1/r.compatible_guns : 1;
        const weight = Number(control.value)*time*power;
        if (weight !== 1) weights[control.dataset.rival] = weight;
        control.parentElement.querySelector('[data-effective]').textContent =
          'น้ำหนักรวม ' + (100*weight).toFixed(1)+'%';
      });
      const distance = mode?.value || 'straight';
      if (distance === 'straight' && !Object.keys(weights).length) {
        output.textContent = baseline;
        onUpdate();
        return;
      }
      const controller = new AbortController();
      pending = controller;
      const cancel = () => controller.abort();
      current.controller.signal.addEventListener('abort', cancel, {once:true});
      const timer = setTimeout(cancel, 60000);
      output.textContent = 'กำลังคำนวณผลทดลอง…';
      try {
        const res = await fetch('/api/charging-demand/site-preview', {
          method:'POST', headers:{'Content-Type':'application/json'}, signal:controller.signal,
          body:JSON.stringify({...request, competitor_weights:weights, rival_distance:distance})
        });
        if (!res.ok) throw new Error();
        const trial = (await res.json()).scenarios[0];
        if (controller.signal.aborted || current !== active) return;
        const delta = visits(trial) - visits(base);
        output.textContent = baseline + '\nทดลอง ' + describe(trial) + '\nเปลี่ยนแปลง ' +
          (delta > 0 ? '+' : '') + delta.toFixed(2) + ' ครั้ง/วัน';
        if (trial.served_segments) box.append(segmentTable(trial));
      } catch {
        if (pending === controller && current === active)
          output.textContent = 'คำนวณผลทดลองไม่ได้ กรุณาตรวจตัวเลือกแล้วลองอีกครั้ง';
      } finally {
        clearTimeout(timer);
        current.controller.signal.removeEventListener('abort', cancel);
        if (current === active && pending === controller) onUpdate();
      }
    }
    for (const rival of rivals) {
      const label = document.createElement('label');
      const text = document.createElement('span');
      const hours = unknownHours(rival) ? 'ไม่ทราบเวลาเปิด' : rival.opening_hours;
      text.textContent = rival.name;
      const note = document.createElement('small');
      note.textContent = rival.distance_km.toFixed(2) + ' กม. · ' + hours +
        (rival.verification_status === 'public_listing_needs_operator_verification' ? ' · รอยืนยันจากผู้ให้บริการ' : '');
      const power = document.createElement('small');
      power.textContent = (rival.compatible_guns ? rival.compatible_guns+' หัวที่รองรับ' : 'ไม่ทราบจำนวนหัว') +
        ' · กำลังในสูตร '+Number(rival.pressure_kw_per_head.toFixed(2))+' kW/หัว · '+
        (rival.total_site_kw ? 'รวม '+rival.total_site_kw+' kW' : 'ไม่ทราบกำลังรวม');
      const effective = document.createElement('small');
      effective.dataset.effective = '';
      effective.textContent = 'น้ำหนักรวม 100.0%';
      text.append(note,power,effective);
      if (rival.drive) {
        const drive = document.createElement('small');
        const leg = (m, s) => (m/1000).toFixed(2) + ' กม. (' + (s/60).toFixed(1) + ' นาที)';
        drive.textContent = 'ไป ' + leg(rival.drive.out_m, rival.drive.out_s) + ' · กลับ ' +
          leg(rival.drive.back_m, rival.drive.back_s);
        text.append(drive);
      }
      const select = document.createElement('select');
      select.dataset.rival = rival.station_id;
      select.setAttribute('aria-label','น้ำหนักการเข้าถึง '+rival.name);
      for (const v of [1,.5,0]) select.add(new Option((v*100)+'%', String(v)));
      select.onchange = refresh;
      controls.push(select);
      label.append(text, select);
      list.append(label);
    }
    box.querySelector('button').onclick = () => {
      if (mode) mode.value = 'straight';
      hoursTrial.value = '24';
      shared.checked = false;
      controls.forEach(c=>{c.value='1';});
      pending?.abort();
      pending = null;
      refresh();
    };
    box.ontoggle = onUpdate;
    container.append(box);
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
          if (/water boundary/i.test(detail)) throw new Error('หมุดอยู่ในกว๊าน กรุณาเลือกจุดบนฝั่ง');
          if (/origin/i.test(detail)) throw new Error('ตรวจชื่อจังหวัดต้นทางและเลือกเฉพาะจังหวัดอื่น');
          if (/time data|day is out|invalid date/i.test(detail)) throw new Error('ตรวจวันเทศกาลในรูปแบบ เดือน-วัน');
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
      const market = row.market, basis = result.market_basis;
      // The segmented view reconciles to served traffic, including direct visits.
      const primary = market && basis?.includes_traffic && !request.road_groups;
      const visits = primary ? market.station_visits : row.estimated_charging_visits_per_day;
      const energy = primary ? market.energy : row.site_served_connector_kwh_per_day;
      container.innerHTML = '<div>จำนวนครั้งชาร์จโดยประมาณ</div><div class="sf-number"><strong data-sf-visits></strong><span>ครั้ง/วัน</span></div><div class="sf-detail" data-sf-spec></div><div class="sf-detail" data-sf-energy></div><div class="sf-detail sf-warning" data-sf-limit></div><div class="sf-detail">ยังไม่ยืนยันความแม่นยำรายทำเล รถคันเดิมที่กลับมาชาร์จจะนับอีกครั้ง</div>';
      container.querySelector('[data-sf-visits]').textContent = visits > 0 && visits < (primary ? .005 : .05)
        ? (primary ? '<0.01' : '< 0.1') : visits.toLocaleString('th-TH', {maximumFractionDigits: (primary || result.assumptions.tourism) && result.method === 'traffic_scenario' ? 2 : 1});
      container.querySelector('[data-sf-spec]').textContent = `${request.station.max_kw_per_gun} kW × ${settings.cabinets} ตู้ | ${request.station.guns} ช่องจอด | ${request.station.operating_hours} ชม./วัน`;
      if (request.station.operating_hours < 24) container.querySelector('[data-sf-spec]').textContent += ` | สมมติลูกค้าอยู่ในเวลาเปิด ${Math.round(request.station.demand_in_open_hours_share * 100)}%`;
      container.querySelector('[data-sf-energy]').textContent = `${energy.toLocaleString('th-TH', {maximumFractionDigits: 1})} kWh/วัน | เฉลี่ย ${result.assumptions.average_session_kwh} kWh/ครั้ง`;
      container.querySelector('[data-sf-limit]').textContent = row.capacity_limited ? 'จำนวนที่ให้บริการถูกจำกัดด้วยกำลังไฟและช่องจอด' : 'อ้างอิงการใช้งานสถานีจริงและแบบจำลองส่วนแบ่งลูกค้า';
      explainMarket(container,context,result,market,primary);
      const detail = text => {
        const line = document.createElement('div');
        line.className = 'sf-detail';
        line.textContent = text;
        container.append(line);
      };
      const mix = result.assumptions.tourism;
      if (mix?.area_mode) detail(`ทดลองหลายจุด · ${mix.matched_sites.length} แหล่ง · รถนักท่องเที่ยว ${mix.visitor_cars_daily.toFixed(1)} คัน/วัน ก่อนปรับทางเข้า`);
      if (market) {
        const ref = basis.calibration;
        if (primary) container.querySelector('[data-sf-limit]').textContent = 'กรณีจำลองตลาด 10 กม. ปรับเทียบจากสถานีเดียว ยังไม่มีการทดสอบกับยอดขายของจุดนี้';
        const box = document.createElement('div');
        box.className = 'sf-market';
        const table = document.createElement('table');
        const line = (...items) => {
          const tr = table.insertRow();
          items.forEach(item => { tr.insertCell().textContent = item; });
        };
        const [near, far] = market.rings;
        line('รัศมีสะสม','5 กม.','10 กม.');
        for (const [label,key,digits] of [['ประชากร','population',0],['ครัวเรือน','households',0],['รถนั่ง BEV','bev',0],['คู่แข่ง DC','rivals',0],['คนในพื้นที่ (ครั้ง/วัน)','resident_visits',2],['ตลาดรวม (ครั้ง/วัน)','market_visits',2],['เข้าสถานี (ครั้ง/วัน)','station_visits',2]]) {
          line(label,...market.rings.map(r=>r[key].toLocaleString('th-TH',{maximumFractionDigits:digits})));
        }
        box.append(table);
        container.append(box);
        detail('วง 10 กม. รวมวง 5 กม. แล้ว · ประชากรและครัวเรือนจัดสรรจาก DOPA ด้วย WorldPop ปี 2568 · DLT รย.1 ต.ค.–พ.ย. 2569');
        if (primary) destinationPanel(container,context,onUpdate,market,request.market.destination);
        else if (basis.includes_traffic) detail('ปิดการแยกกลุ่มรถเพื่อทดลองยอดชาร์จจากลูกค้าของสถานที่');
        if (market.daytime_comparison) {
          const d = market.daytime_comparison;
          detail(`ทดลองรถเข้ามาทำงานหรือทำธุระ · 10 กม. · ${d.weekday_trips.toFixed(1)} เที่ยวต่อวันทำงาน (${d.weekdays} วัน/ปี)`);
          detail(`เฉลี่ยทั้งปี หักดีมานด์รถผ่าน ${d.replaced_visits.toFixed(2)} แล้วแทนด้วยกลุ่มเข้าเมือง ${d.daytime_visits.toFixed(2)} ครั้ง/วัน`);
          detail(`ตลาดรวม ${far.market_visits.toFixed(2)} → ${d.market_visits.toFixed(2)} · เข้าสถานี ${far.station_visits.toFixed(2)} → ${d.station_visits.toFixed(2)} ครั้ง/วัน`);
          detail('ผลจากสมมติฐาน ยังไม่มีข้อมูลยืนยันรายทำเล ห้ามบวกกับยอดหลักหรือผลทดลองย่านธุรกิจ');
        } else if (basis.daytime) {
          detail('ทำเลนี้ไม่มีฐานรถผ่านสำหรับทดลองรถเข้าเมือง');
        }
        if (market.activity_comparison) {
          const trial = market.activity_comparison;
          const panel = document.createElement('details');
          panel.className = 'sf-detail';
          const title = document.createElement('summary');
          title.textContent = 'ทดลองกระจาย BEV ตามย่านธุรกิจ · 10 กม.';
          panel.append(title);
          for (const [label,key] of [['รถนั่ง BEV ที่จัดสรร','bev'],['ตลาด (ครั้ง/วัน)','market_visits'],['เข้าสถานี (ครั้ง/วัน)','station_visits']]) {
            const line = document.createElement('div');
            line.textContent = label+' · ฐาน '+far[key].toFixed(2)+' → ทดลอง '+trial[key].toFixed(2);
            panel.append(line);
          }
          const note = document.createElement('p');
          note.textContent = 'ถ่วงน้ำหนักเพิ่มสูงสุด 50% ก่อนปรับให้ยอดรถทั้งจังหวัดคงเดิม และสอบเทียบ Meta Mall ใหม่ ยังไม่ยืนยันด้วยยอดจริงรายทำเล ห้ามบวกกับยอดหลัก';
          panel.append(note);
          container.append(panel);
        }
        if (basis.includes_traffic && far.served) {
          const served = far.served;
          const fraction = far.station_fraction == null ? 'ไม่มีดีมานด์' : (100*far.station_fraction).toFixed(1)+'% ของตลาด';
          detail(`สถานีในแบบจำลอง 10 กม. รับได้ ${far.station_visits.toFixed(2)} ครั้ง/วัน · ${fraction} หลังหักเวลาปิดและข้อจำกัดกำลังให้บริการ`);
          detail(`แยกยอดเข้าสถานี · คนในพื้นที่ ${served.resident.toFixed(2)} · ผ่านทาง ${served.through.toFixed(2)} · นักท่องเที่ยว ${served.visitor.toFixed(2)} ครั้ง/วัน`);
          detail(basis.transit_only ? 'รถผ่านใช้กลุ่มเดินทางผ่านหลังหักซ้ำ ไม่รวมกลุ่มเชิงพาณิชย์' :
            `รถผ่านสมมติ ${(100*basis.through_share).toFixed(1)}% ของดีมานด์ถนนหลังแยกนักท่องเที่ยว`);
          detail('การปรับเทียบเชียงใหม่เปลี่ยนโอกาสเลือกสถานีของคนในพื้นที่เท่านั้น ยอดตลาดรวมคงเดิม');
        }
        if (primary) {
          detail(`ตลาด 10 กม. · ในพื้นที่ ${far.resident_visits.toFixed(2)} + ผ่านทางนอกพื้นที่ ${market.through_visits.toFixed(2)} + ท่องเที่ยว ${market.visitor_visits.toFixed(2)} ครั้ง/วัน`);
          detail(`ส่วนแบ่งลูกค้าท้องถิ่นจำลอง ${(100*far.share).toFixed(1)}% ก่อนหักเวลาเปิด · หากไม่ปรับเทียบ ${market.no_transfer.toFixed(2)} ครั้ง/วัน`);
          detail(`เมื่อรถผ่านทางนอกพื้นที่อยู่ที่ 0–100% ยอดสถานีอยู่ที่ ${market.zero_through.toFixed(2)}–${market.all_through.toFixed(2)} ครั้ง/วัน`);
        } else if (basis.includes_traffic) {
          detail('แสดงยอดหลักจากโมเดลจราจรแยกกลุ่ม ตารางตลาดแยกต่างหาก ไม่รวมการเข้าชาร์จโดยตรง ห้ามบวกสองยอดเข้าด้วยกัน');
        } else detail('ตารางนี้เปรียบเทียบเฉพาะตลาดผู้พักอาศัย ยอดหลักใช้สถานีอ้างอิง ห้ามบวกสองยอดเข้าด้วยกัน');
        detail(`Meta Mall · ${ref.orders.toLocaleString()} รายการใน ${ref.days} วัน · ทดสอบ 14 วันท้าย คาด ${ref.holdout_prediction.toFixed(1)} จริง ${ref.holdout_actual.toFixed(1)} ครั้ง/วัน`);
        if (market.transfer_sensitivity) validationPanel(container,basis,market);
      }
      if (result.method === 'traffic_scenario') {
        const a = result.assumptions;
        const source = a.source === 'user_pin_counts' ? 'ยอดที่กรอก '+a.pin_traffic.full_days+' วัน เฉลี่ย'
          : a.source === 'user_window_estimate' ? 'ประมาณจากยอดช่วงที่นับ '+(100*a.pin_traffic.window_share).toFixed(2)+'% ของวัน'
          : a.source === 'doh_2568_passenger_1301' ? 'รถยนต์นั่ง ทล.1 กม.836+967 ปี 2568'
          : a.source === 'location_type_default' ? 'ค่าจราจรสมมติตามประเภทพื้นที่' : 'จราจรอ้างอิงของแนวถนน';
        if (primary) detail(`โมเดลจราจรสำหรับเปรียบเทียบ · ${row.estimated_charging_visits_per_day.toFixed(2)} ครั้ง/วัน · ช่วงความไวด้านล่างใช้ฐานจราจร`);
        else container.querySelector('[data-sf-limit]').textContent = 'ใช้คัดกรองเบื้องต้น • ยังไม่เทียบยอดชาร์จจริงของหมุดนี้';
        const e = result.evidence;
        if (e) {
          if (e.paired_reference) {
            detail(`ทดลองเทียบฐานเชียงใหม่ 120 kW และสัดส่วน BEV พะเยา • ${e.paired_reference.sessions.toFixed(2)} ครั้ง/วัน`);
            detail('คำนวณจากฐานจราจรแยกจากตลาด 10 กม. ห้ามบวกยอด ยังไม่ยืนยันด้วยยอดจริงพะเยา');
          }
          const band = e.volume_sensitivity[0];
          const basis = {window_estimate:'ขยายยอดนับจากบางช่วงตามสัดส่วนที่กรอก',default:'ค่าเริ่มต้นตามทำเล', road_proxy:'ข้อมูลถนนใช้แทนหน้าสถานี', pin_input:'ผู้ใช้กรอกเฉพาะหมุด ยังไม่ตรวจสอบ'}[e.traffic_basis];
          detail(`รถผ่าน −25% / ฐาน / +25% → ${[band.low,band.base,band.high].map(x=>x.toFixed(2)).join(' / ')} ครั้งต่อวัน`);
          detail('ช่วงนี้ทดสอบปริมาณรถเท่านั้น ไม่ใช่ช่วงความเชื่อมั่นทางสถิติ');
          const direction = {pin_input:'จากยอดที่กรอก',assumed_half:'สมมติครึ่งหนึ่ง',directional_proxy:'ข้อมูลถนนทิศทางเดียว'}[e.direction_basis];
          detail(`หลักฐานจราจร • ${basis} • การเข้าถึง${direction}`);
          const fleet = e.fleet_basis.endsWith('_projected') ? 'ประมาณการจากทะเบียน' :
            (e.fleet_basis.startsWith('DLT_') ? 'ทะเบียนรถระดับจังหวัด' : 'แบบจำลอง');
          detail(`ฐาน BEV • ${fleet}${e.bev_overrides.length ? ' ปรับบางกลุ่มตามค่าที่กรอก' : ''} • การเลือกชาร์จเป็นสมมติฐาน`);
          if (row.capacity_limited) detail('กำลังไฟหรือจำนวนช่องจอดจำกัดยอดชาร์จ');
        }
        detail(`${source} ${a.flow.toLocaleString('th-TH')} คัน/วัน · เข้าถึงได้ ${(a.direction*100).toFixed(1)}%`);
        roadDetails(detail,a);
        countPanel(container,context,onUpdate,a);
        detail(`สัดส่วนรถไฟฟ้าในแบบจำลอง ${(a.fleet_share*100).toFixed(2)}% · โอกาสชาร์จ ${(a.probability*100).toFixed(1)}%`);
        detail(`ต้องการชาร์จ ${a.pool.toFixed(1)} ครั้ง/วัน · ส่วนแบ่งจำลอง ${(row.choice_share*100).toFixed(1)}% ก่อนหักเวลาปิดและความพร้อม`);
      }
      const area = result.assumptions.venue_screen;
      const dwell = document.createElement('details');
      const title = document.createElement('summary');
      title.textContent = 'เทียบ AC กับ DC ตามเวลาจอด';
      const comparison = document.createElement('div');
      comparison.className = 'sf-dwell';
      if (area) {
        for (const [key] of destinations) comparison.dataset[key] = area.counts[key];
      }
      drawDwell(comparison);
      dwell.append(title,comparison);
      container.append(dwell);
      if (area) {
        const c = area.counts;
        detail(`รัศมีเส้นตรง ${area.radius_m} ม. • ที่พัก ${c.hotel} แห่ง ทราบจำนวนห้อง ${area.known_hotels} แห่ง รวม ${area.rooms} ห้อง • ร้านอาหาร ${c.restaurant} • คาเฟ่ ${c.cafe} • สันทนาการ ${c.leisure} • ข้อมูลยังไม่ได้ยืนยันภาคสนาม`);
        if (area.hotel_scenario) detail('คำนวณจากผู้เข้าพักใหม่ต่อวันตามค่าจำลอง เฉพาะที่พักที่ทราบจำนวนห้อง');
      }
      if (row.served_segments) {
        container.append(segmentTable(row));
        const direct = result.assumptions.direct_visits;
        if (direct) detail(`สมมติว่าตั้งใจมา ${direct.attempts_per_day} หักซ้ำ ${direct.already_in_road_or_tourism} เหลือ ${direct.incremental_attempts.toFixed(2)} ครั้ง/วัน ก่อนหักเวลาปิดและข้อจำกัดสถานี ยอดซ้ำมาจากผู้ใช้`);
        detail('สัดส่วนกลุ่มรถเป็นสมมติฐาน ยอดรวมคิดหลังแบ่งตลาดและจำกัดกำลังให้บริการ');
      } else if (result.segments_unavailable) {
        detail('จุดนี้ใช้ยอดขายอ้างอิง จึงยังแยกผู้ชาร์จตามจราจรไม่ได้');
      }
      if (result.method === 'traffic_scenario') compareCompetition(current, request, result, row);
      if (mix) {
        if (mix.area_mode) {
          for (const site of mix.matched_sites) {
            const area = site.shore_km ? 'แนวฝั่ง ' + site.shore_km.toFixed(2) + ' กม.' : site.name;
            detail(`${area} · ห่าง ${site.distance_km.toFixed(2)} กม. · น้ำหนักตามระยะ ${(site.factor*100).toFixed(1)}%`);
          }
        } else detail(`แหล่งท่องเที่ยว · ${mix.name} ห่าง ${mix.distance_km.toFixed(2)} กม. ในรัศมี ${mix.radius_km} กม.`);
        detail(`ผู้เยี่ยมเยือนทั้งจังหวัด ปี ${mix.year_be} เฉลี่ย ${Math.round(mix.annual_visitors/365).toLocaleString('th-TH')} คน/วัน รวมเทศกาล`);
        if (mix.model_return) {
          detail(`จำลองขากลับ · แบตไม่พอถึงจุดถัดไป ${(100*mix.return_shortfall_share).toFixed(1)}% ของรถ EV นักท่องเที่ยว`);
          detail(`โอกาสชาร์จ DC ก่อนและหลังรวมขากลับกับที่พัก ${(100*mix.arrival_charge_rate).toFixed(1)}% → ${(100*mix.charge_rate).toFixed(1)}%`);
        }
        if (mix.profile_results) detail(`รถ ${mix.profile_results.length} กลุ่ม · แวะชาร์จขามาเฉลี่ย ${mix.enroute_stops.toFixed(2)} ครั้ง/คัน`);
        const dayLabel = {weekday:'วันธรรมดา', holiday:'วันหยุด', festival:'เทศกาล'};
        detail(Object.entries(primary ? market.day_types : row.day_types).map(([k,v]) => dayLabel[k]+' ('+v.days+' วัน) '+v.visits.toFixed(2)).join(' · ')+' ครั้ง/วัน');
        const notes = document.createElement('details');
        const summary = document.createElement('summary');
        summary.textContent = 'ดูต้นทาง แบตเตอรี่ และทางเข้า';
        notes.append(summary);
        const add = text => { const line = document.createElement('div'); line.className='sf-detail'; line.textContent=text; notes.append(line); };
        if (mix.profile_results) mix.profile_results.forEach((v,i) => {
          const car = mix.trip_profiles[i];
          add(`${car.battery_kwh} kWh · สัดส่วน ${(100*v.share).toFixed(1)}% · SOC เมื่อถึง ${(100*v.arrival_soc).toFixed(1)}% · โอกาสชาร์จ ${(100*v.charge_rate).toFixed(1)}%`);
        });
        if (row.months) {
          summary.textContent = 'ดูผลรายเดือน ต้นทาง และแบตเตอรี่';
          months.forEach((label,i) => {
            const cell = row.months[i+1];
            add(`${label} · ${cell.visits.toFixed(2)} ครั้ง/วัน · ${cell.kwh.toFixed(1)} kWh/วัน`);
          });
        }
        add('ต้นทาง '+(Object.keys(mix.origin_weights).length ? 'ตามน้ำหนักที่ระบุ' : 'จำลองจากทะเบียน รย.1 ต.ค. 2569 และระยะทาง'));
        add(mix.origins.slice(0,3).map(o=>o.province+' '+(o.weight*100).toFixed(1)+'%').join(' · '));
        add(`BEV ปี ${mix.fleet_year ?? context.year} ${(100*mix.traveller_bev_share).toFixed(2)}% · ระยะเฉลี่ย ${mix.distance_km_mean.toFixed(0)} กม. (${mix.mapped_route?'OSRM':'ประมาณจากระยะตรง × 1.25'})`);
        add(`SOC เมื่อถึง ${(mix.arrival_soc*100).toFixed(1)}% · โอกาสชาร์จจำลอง ${(mix.charge_rate*100).toFixed(1)}%`);
        add((mix.extra_km!=null?'ระยะอ้อม '+mix.extra_km+' กม.':mix.entrance==='unverified'?'ยังไม่มีข้อมูลทางเข้า ใช้ฝั่งเดียว':'ตามทางเข้าที่เลือก')+' · เข้าถึง '+(100*mix.accessible_fraction).toFixed(1)+'%');
        if (!mix.observed_reference) add('รถท่องเที่ยวที่หักจากฐาน AADT '+mix.overlap_cars.toFixed(1)+' คัน/วัน');
        notes.ontoggle = () => onUpdate();
        container.append(notes);
        if (mix.observed_reference) detail('ใช้ยอดจากสถานีอ้างอิงที่รวมผู้เดินทางแล้ว จึงไม่บวกยอดท่องเที่ยวซ้ำ');
        else {
          detail(`${mix.area_mode ? 'ส่วนแบ่งสุทธิหลังปรับระยะและจุดซ้ำ' : 'ส่วนแบ่งก่อนลดตามระยะ'} ${(100*mix.allocated_share).toFixed(1)}% · รถท่องเที่ยวฝั่งเข้าถึง ${mix.accessible_cars.toFixed(1)} คัน/วัน`);
          if (!primary) detail(`การชาร์จของนักท่องเที่ยว ${row.tourist_visits.toFixed(3)} ครั้ง/วัน รวมในยอดแล้ว · ผลสุทธิ ${row.tourism_delta > 0 ? '+' : ''}${row.tourism_delta.toFixed(3)} ครั้ง/วัน`);
        }
      }
      if ('wait_minutes' in row) {
        const minutes = n => n < 1 ? 'ต่ำกว่า 1' : n.toFixed(1);
        const service = primary ? market : row;
        detail(service.wait_minutes == null ? 'ปริมาณรถถึงขีดจำกัด ควรเพิ่มช่องจอดหรือกำลังไฟ'
          : `รอคิวเฉลี่ย ${minutes(service.wait_minutes)} นาที เมื่อรถเข้ากระจายสม่ำเสมอ`);
        const alt = service.minimum_spec;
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

  let redrawTourism = () => {};
  function clearTourism(layer) {
    layer.clearLayers();
    redrawTourism = () => {};
    const panel = document.querySelector('[data-phayao-outline]');
    if (panel) panel.hidden = true;
  }
  function showTourism(layer, data) {
    const phayao = ['phayao', 'พะเยา'].includes(String(data.province).trim().toLowerCase());
    const toggle = document.querySelector('[data-show-tourism]');
    const shapes = [];
    function draw() {
      if (phayao && !toggle?.checked) return;
      for (const site of data.tourism_sites || []) {
        const style = {color:'#00785c', dashArray:'6 5', weight:2, fill:false, interactive:false};
        if (settings.areaMode && site.shore_area && site.frontage) {
          shapes.push(L.geoJSON(site.shore_area, {interactive:false, style}).addTo(layer));
          shapes.push(L.geoJSON(site.frontage, {interactive:false, style:{color:'#005441',weight:4}}).addTo(layer));
        } else {
          shapes.push(L.circle([site.lat,site.lon], {...style, radius:site.radius_km*1000}).addTo(layer));
        }
      }
    }
    draw();
    redrawTourism = () => {
      shapes.splice(0).forEach(shape=>layer.removeLayer(shape));
      draw();
    };
    if (toggle) {
      toggle.closest('[data-phayao-outline]').hidden = !phayao || !data.tourism_sites?.length;
      toggle.onchange = redrawTourism;
    }
  }

  root.THEVISiteForecast = { clearTourism, showTourism, mountSettings, renderInto, enabled: () => Boolean(settings.enabled), payload };
})(window);
