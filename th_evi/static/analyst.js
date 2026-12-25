'use strict';
const el = id => document.getElementById(id);
let canDownload=false;
const year = new Date().getFullYear();
document.querySelector('time').textContent = 'ปีวิเคราะห์ ' + (year + 543);
const map = L.map('map', {preferCanvas:true}).setView([18.79,98.99],10);
L.tileLayer('https://tile.openstreetmap.org/{z}/{x}/{y}.png', {
  attribution:'<a href="https://www.openstreetmap.org/copyright">© OpenStreetMap contributors</a>', crossOrigin:'anonymous', referrerPolicy:'strict-origin', maxZoom:19, noWrap:true
}).addTo(map);
const heatmapLayer = L.layerGroup().addTo(map);
let latestHeatmapData = null, marker, request;
function currentMetric(){ return el('metric').value; }
function statusText(message, error=false){
  el('message').textContent = message;
  if(error) document.body.classList.remove('expanded');
  el('message').classList.toggle('error',error);
}
function clearPin(){
  resetSummary();
  marker?.remove();
  marker = null;
  el('clear').hidden = true;
  el('reports').replaceChildren();
  el('location').textContent = 'แตะแผนที่เพื่อปักหมุด หรือกรอกพิกัดด้านบน';
  el('hint').textContent = 'เลือกทำเลเพื่อสร้างรายงาน';
}
function focusSite(whole=false){
  if(marker && whole!==true) return map.setView(marker.getLatLng(),Math.max(map.getZoom(),13),{animate:false});
  if(whole!==true && latestHeatmapData?.points.length){
    const strongest=latestHeatmapData.points.reduce((a,b)=>strength(a,currentMetric())>=strength(b,currentMetric())?a:b);
    return map.setView([strongest.lat,strongest.lon],11,{animate:false});
  }
  const b = latestHeatmapData?.bounds;
  if(b) map.fitBounds([[b.lat_min,b.lon_min],[b.lat_max,b.lon_max]],{padding:[16,16],animate:false});
}
function draw(){
  heatmapLayer.clearLayers();
  const data = latestHeatmapData;
  if(!data) return;
  const metric = currentMetric();
  for(const point of data.points){
    const style = HeatCells.style(point,data,metric);
    if(!style) continue;
    const {fillColor,fillOpacity,fragments} = style;
    for(const bounds of fragments){
      HeatCells.layer(point,bounds,{stroke:false,fillColor,fillOpacity,interactive:false}).addTo(heatmapLayer);
    }
  }
}
function choose(lat,lon){
  const data = latestHeatmapData;
  if(!data) return;
  clearPin();
  if(!Number.isFinite(lat)||!Number.isFinite(lon)){
    return statusText('กรอกพิกัด เช่น 18.8222883, 99.0424964',true);
  }
  const point = data.points.find(p=>{
    if(p.land_polygons) return HeatCells.contains(p.land_polygons,lat,lon);
    if(p.coverage_fragments) return p.coverage_fragments.some(b=>L.latLngBounds(b).contains([lat,lon]));
    return Math.abs(p.lat-lat)<=data.lat_step_deg/2 && Math.abs(p.lon-lon)<=data.lon_step_deg/2;
  });
  if(!point) return statusText('จุดนี้อยู่นอกพื้นที่ข้อมูล กรุณาเลือกจุดใหม่หรือตรวจสอบจังหวัด',true);
  marker = L.marker([lat,lon]).addTo(map);
  focusSite();
  el('coords').blur();
  el('coords').value = lat+', '+lon;
  el('location').textContent = el('province').selectedOptions[0].text+' · '+lat.toFixed(6)+', '+lon.toFixed(6);
  el('clear').hidden = false;
  statusText('เลือกทำเลแล้ว • แตะแผนที่เพื่อเปลี่ยนจุด');
  showScores(point);
  if(!canDownload){
    el('hint').textContent='บัญชีนี้ดูแผนที่ได้เท่านั้น';
    return;
  }
  el('reports').innerHTML = areaReportPanel({lat,lon,province:data.province,year:data.year,scenario:data.scenario,mode:data.mode});
  setupProject();
  arrangeReport();
  el('hint').textContent = 'หากยังไม่มีข้อมูลการใช้งานจริง ให้ใช้รายงานเพื่อคัดกรองเบื้องต้น';
}
async function json(url,signal){
  const response = await fetch(url,{signal});
  if(!response.ok) throw Error(String(response.status));
  return response.json();
}
const mapCache = new Map();
function mapUrl(province, resolution_km){
  return '/api/heatmap/display?'+new URLSearchParams({province,year,resolution_km});
}
// Start the default map while the account and province list load in parallel.
const initialUrl = mapUrl('Chiang Mai','1');
let initialMap = json(initialUrl).catch(()=>null);
async function loadMap(){
  el('loading').hidden=false;
  el('loading').textContent='กำลังโหลด '+el('province').selectedOptions[0].text+'…';
  request?.abort();
  request = new AbortController();
  const {signal} = request;
  const province = el('province').value;
  const retained = latestHeatmapData?.province === province && marker
    ? {pos:marker.getLatLng(), panel:el('reports').firstElementChild} : null;
  clearPin();
  latestHeatmapData = null;
  heatmapLayer.clearLayers();
  el('province-scale').hidden = el('retry').hidden = true;
  el('coords').value = '';
  el('coords').disabled = el('search').querySelector('button').disabled = true;
  statusText('กำลังโหลดแผนที่ '+el('province').selectedOptions[0].text+'…');
  try {
    const url = mapUrl(province,el('grid').value);
    const hit = mapCache.get(url);
    const pending = url===initialUrl ? initialMap : null;
    initialMap=null;
    const data = hit && hit.until>Date.now() ? hit.data : (await pending) || await json(url,signal);
    if(signal.aborted) return;
    if(!data.points?.length) throw Error('Empty map');
    HeatCells.prepare(data);
    if(data!==hit?.data){
      mapCache.set(url,{data,until:Date.now()+300000});
      if(mapCache.size>4) mapCache.delete(mapCache.keys().next().value);
    }
    HeatCells.describeScale(data);
    el('province-scale').textContent = el('province-scale').textContent.split(' คลิกเพื่อ')[0];
    latestHeatmapData = data;
    draw();
    focusSite();
    el('coords').disabled = el('search').querySelector('button').disabled = false;
    statusText('พร้อมวิเคราะห์ • เลือกจุดบนแผนที่');
    if(retained){
      choose(retained.pos.lat,retained.pos.lng);
      if(marker && retained.panel){
        retained.panel.querySelector('[data-report-status]').textContent = '';
        el('reports').replaceChildren(retained.panel);
        requestSummary();
      }
    }
  } catch(error){
    if(signal.aborted) return;
    latestHeatmapData = null;
    heatmapLayer.clearLayers();
    statusText('โหลดแผนที่ไม่ได้ ลองเปลี่ยนจังหวัดหรือขนาดกริด',true);
    el('retry').hidden = false;
    el('retry').onclick = loadMap;
    console.error(error);
  } finally {
    if(!signal.aborted) el('loading').hidden=true;
  }
}
const provincesReady=Promise.all([json('/api/analyst/provinces'),json('/api/heatmap/coverage').catch(()=>null)]).catch(()=>null);
let firstLoad=true;
async function start(){
  el('retry').hidden = true;
  el('grid').disabled = true;
  try{
    const ready=firstLoad && await provincesReady;
    firstLoad=false;
    const [list,coverage] = ready || await Promise.all([json('/api/analyst/provinces'),json('/api/heatmap/coverage').catch(()=>null)]);
    const select = el('province');
    select.replaceChildren();
    for(const {label,value} of list){
      const missing = coverage?.missing?.includes(value);
      const option = new Option(label+(missing?' · รอข้อมูล':''),value);
      option.disabled = !!missing;
      select.add(option);
    }
    select.value = 'Chiang Mai';
    if(!select.value || select.selectedOptions[0].disabled) select.value = select.querySelector('option:enabled').value;
    select.disabled = el('grid').disabled = false;
    await loadMap();
  }catch(error){
    el('loading').hidden=true;
    statusText('โหลดรายชื่อจังหวัดไม่ได้',true);
    el('retry').hidden = false;
    el('retry').onclick = start;
  }
}
el('province').onchange = el('grid').onchange = event=>{
  if(latestHeatmapData&&!canLeaveProject()){
    el('province').value=latestHeatmapData.province;
    el('grid').value=String(latestHeatmapData.resolution_km);
    return;
  }
  loadMap();
};
el('metric').onchange = draw;
el('focus').onclick = focusSite;
el('clear').onclick = ()=>{if(!canLeaveProject())return;clearPin();el('coords').value='';statusText('เลือกจุดใหม่บนแผนที่');};

el('search').onsubmit = event=>searchSite(event);
el('extent').onclick=()=>latestHeatmapData && map.fitBounds([[latestHeatmapData.bounds.lat_min,latestHeatmapData.bounds.lon_min],[latestHeatmapData.bounds.lat_max,latestHeatmapData.bounds.lon_max]],{padding:[16,16]});
map.on('click',e=>canLeaveProject()&&choose(e.latlng.lat,e.latlng.lng));
el('reports').addEventListener('click',event=>{
  if(marker && event.target.closest('button') && !map.getBounds().pad(-0.08).contains(marker.getLatLng())) focusSite();
},true);
window.addEventListener('DOMContentLoaded',()=>staffSession.then(user=>{
  canDownload = user.role !== 'viewer';
  if(!canDownload) document.querySelector('aside h2').textContent='ตำแหน่งที่เลือก';
  if(canDownload){
    el('projects').hidden=false;
    el('recent').hidden=false;
    el('scope').textContent=(user.role==='admin'?'ทุกคนในทีม':'เฉพาะของคุณ')+' · เวลาไทย · เปิดหมุดเดิมด้วยข้อมูลปัจจุบันและค่าเริ่มต้น';
  }
  start();
}).catch(()=>statusText('ตรวจสอบสิทธิ์ไม่ได้ กรุณาโหลดใหม่',true)));

let historyCursor = 0;
async function showHistory(reset){
  if(reset){
    historyCursor=0;
    el('events').replaceChildren();
    el('historyBox').showModal();
  }
  el('older').hidden=true;
  el('historyStatus').textContent='กำลังโหลด…';
  el('recent').disabled=true;
  try{
    const page=await json('/api/analyst/history?before='+historyCursor);
    for(const item of page.items){
      const row=document.createElement('article');
      const title=document.createElement('strong');
      const meta=document.createElement('div');
      const open=document.createElement('button');
      const province=Array.from(el('province').options).find(o=>o.value===item.province);
      const kind={area:'Area Analysis',owner:'Owner Analysis',pair:'Area + Owner · ZIP',word:'Area Analysis · Word',proposal:'Proposal · Word'}[item.kind];
      title.textContent=(item.site||'ไม่ระบุชื่อ')+' · '+(province?.text||item.province);
      const when=new Date(item.created*1000).toLocaleString('th-TH',{timeZone:'Asia/Bangkok',dateStyle:'medium',timeStyle:'short'});
      meta.textContent=[kind,item.username,when,item.lat.toFixed(5)+', '+item.lon.toFixed(5)].join(' · ');
      open.textContent='เปิดหมุด';
      open.disabled=!province||province.disabled;
      open.onclick=async()=>{
        if(!canLeaveProject())return;
        el('historyBox').close();
        const grid=String(item.grid);
        const target=['1','0.5','0.25'].includes(grid)?grid:'1';
        if(latestHeatmapData?.province!==item.province||el('grid').value!==target){
          el('province').value=item.province;
          el('grid').value=target;
          const pending=loadMap();
          const active=request;
          await pending;
          if(active!==request||!latestHeatmapData) return;
        }
        choose(item.lat,item.lon);
        const field=el('reports').querySelector('input[maxlength]');
        if(field) field.value=item.site;
      };
      row.append(title,meta,open);
      el('events').append(row);
      historyCursor=item.id;
    }
    el('older').hidden=!page.more;
    el('historyStatus').textContent=historyCursor?'':'ยังไม่มีรายงานที่สร้างสำเร็จ';
  }catch{
    el('historyStatus').textContent='โหลดประวัติไม่ได้ กรุณาปิดแล้วลองอีกครั้ง';
  }finally{el('recent').disabled=false;}
}
el('recent').onclick=()=>showHistory(true);
el('older').onclick=()=>showHistory(false);
