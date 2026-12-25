'use strict';
let previewController,previewTimer,searchController;
function expandSheet(open){
  document.body.classList.toggle('expanded',open);
  el('grip').textContent=open?'กลับไปดูแผนที่':marker?'ดูผลและดาวน์โหลด':'วิธีเลือกทำเล';
  el('grip').setAttribute('aria-expanded',String(open));
  el('sheet').scrollTop=0;
}
el('grip').onclick=()=>expandSheet(!document.body.classList.contains('expanded'));
let startY;
el('grip').onpointerdown=e=>{startY=e.clientY;e.target.setPointerCapture(e.pointerId)};
el('grip').onpointerup=e=>{
  if(Math.abs(startY-e.clientY)>24){
    expandSheet(startY>e.clientY);
    const suppress=ev=>ev.stopImmediatePropagation();
    el('grip').addEventListener('click',suppress,{capture:true,once:true});
    setTimeout(()=>el('grip').removeEventListener('click',suppress,true),400);
  }
};
function resetSummary(){
  locator?.remove();
  cancelSearch();
  previewController?.abort();
  clearTimeout(previewTimer);
  el('summary').hidden=true;
  el('welcome').hidden=false;
  el('station').textContent='';
  document.body.classList.remove('selected');
  expandSheet(false);
  el('grip').textContent='วิธีเลือกทำเล';
}
function strength(point,key){
  const value=point.intensity_layers?.[key]??(key==='net'?point.display_intensity:undefined);
  return Number.isFinite(value)?value:-1;
}
function showScores(point){
  document.body.classList.add('selected');
  el('welcome').hidden=true;
  el('summary').hidden=false;
  el('scores').replaceChildren();
  for(const [key,label] of [['demand','ความต้องการ'],['net','โอกาสสุทธิ']]){
    const value=strength(point,key);
    const card=document.createElement('div');
    const score=document.createElement('b');
    score.textContent=value<0?'—':Math.round(value*100)+'/100';
    card.append(label,score);
    el('scores').append(card);
  }
  expandSheet(true);
}
function arrangeReport(){
  const panel=el('reports').firstElementChild;
  const [title,returns,terms,project,pair,area,owner,status]=panel.children;
  const settings=document.createElement('details');
  settings.innerHTML='<summary>ตั้งค่าการวิเคราะห์และค่าพื้นที่</summary>';
  settings.append(returns,terms);
  owner.textContent='ข้อเสนอเจ้าของพื้นที่ · PDF';
  area.textContent='วิเคราะห์พื้นที่ · PDF สำหรับทีม';
  pair.textContent='ทั้งสองฉบับ · ZIP สำหรับทีม';
  const note=document.createElement('small');
  note.textContent='ตรวจค่าพื้นที่ก่อนส่งลูกค้า • ส่งเฉพาะข้อเสนอเจ้าของพื้นที่';
  const words=document.createElement('div');
  words.className='word-actions';
  for(const [kind,label] of [['proposal','Proposal · Word'],['area','วิเคราะห์พื้นที่ · Word']]){
    const button=document.createElement('button');
    button.type='button';
    button.dataset.word=kind;
    button.textContent=label;
    button.onclick=()=>downloadAreaPdf(button);
    words.append(button);
  }
  panel.replaceChildren(title,settings,note,owner,area,pair,words,status,project);
  panel.addEventListener('input',e=>{if(e.target.name)requestSummary()});
  requestSummary();
}
function requestSummary(){
  clearTimeout(previewTimer);
  previewController?.abort();
  const panel=el('reports').firstElementChild;
  if(!panel)return;
  const payload=JSON.parse(decodeURIComponent(panel.dataset.areaReport));
  const station=el('station');
  const fee=panel.querySelector('[name=payment]').value==='rent'
    ? 'ค่าเช่า '+panel.querySelector('[name=rent]').value+' บาท/ช่อง/เดือน'
    : 'ส่วนแบ่ง '+panel.querySelector('[name=rate]').value+' บาท/kWh';
  panel.querySelector('small').textContent=fee+' • ตรวจสอบก่อนส่งเจ้าของพื้นที่';
  for(const field of panel.querySelectorAll('[name]')){
    if(!field.checkValidity()){station.textContent='ตรวจสอบตัวเลขในการตั้งค่า';return;}
    if(field.value!=='')payload[field.name]=field.value;
  }
  station.textContent='กำลังประเมินขนาดสถานี…';
  const controller=previewController=new AbortController();
  previewTimer=setTimeout(async()=>{
    try{
      const res=await fetch('/api/analyst/projects/preview',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(payload),signal:controller.signal});
      if(!res.ok)throw Error();
      const data=await res.json();
      if(controller.signal.aborted)return;
      const title=document.createElement('b');
      title.textContent=data.station;
      const basis=document.createElement('small');
      basis.textContent=data.basis+' · พบคู่แข่ง DC ใน 3 กม. '+data.rivals+' แห่ง';
      station.replaceChildren(title,basis);
    }catch{if(!controller.signal.aborted)station.textContent='ประเมินขนาดสถานีไม่ได้ กรุณาตรวจสอบสมมติฐาน';}
  },350);
}
let areaPromise,typingTimer,locator;
function cancelSearch(){
  clearTimeout(typingTimer);
  searchController?.abort();
  el('matches').hidden=true;
  el('matches').replaceChildren();
}
function navigateArea(lat,lon,label,zoom){
  clearPin();
  if(locator)locator.remove();
  locator=L.circleMarker([lat,lon],{radius:10,weight:3,color:'#00776a',fillOpacity:.16,interactive:false}).addTo(map);
  map.setView([lat,lon],zoom,{animate:false});
  el('coords').value=label;
  statusText('ตำแหน่งโดยประมาณ • แตะจุดจริงเพื่อสร้างรายงาน');
  el('location').textContent=label;
}
const placeProvider=THEVIPlaceSearch.create({getProvince:()=>el('province').value,getCenter:()=>map.getCenter()});
function showResult(row,area){
  if(row.source==='maptiler'){
    const region=row.province.replace(/จังหวัด|Province/gi,'').trim().toLowerCase();
    const option=Array.from(el('province').options).find(o=>o.value.toLowerCase()===region||o.text.split(' ·')[0]===region);
    row.province=option?.value;
  }
  const button=document.createElement('button');
  const option=provinceOption(row.province);
  const name=area?row.tambon:row.name;
  const title=document.createElement('strong');
  const detail=document.createElement('small');
  button.type='button';
  button.disabled=!option||option.disabled;
  title.textContent=name;
  const kind=area?'ดูพื้นที่':row.kind==='competitor'?'สถานีชาร์จ':'สถานที่';
  detail.textContent=[kind,row.address,row.district,row.th||row.province_th,row.zip,button.disabled?'รอข้อมูล':''].filter(Boolean).join(' · ');
  button.append(title,detail);
  button.onclick=async()=>{
    if(!canLeaveProject())return;
    el('coords').blur();
    cancelSearch();
    if(latestHeatmapData?.province!==row.province){
      el('province').value=row.province;
      const pending=loadMap();
      const active=request;
      await pending;
      if(active!==request||!latestHeatmapData)return;
    }
    if(row.source==='maptiler')return navigateArea(row.lat,row.lon,name,16);
    if(area)return navigateArea(row.lat,row.lon,[name,row.district,row.zip].join(' · '),13);
    choose(row.lat,row.lon);
    const field=el('reports').querySelector('input[maxlength]');
    if(field)field.value=name.slice(0,64);
  };
  return button;
}
document.addEventListener('click',e=>{if(!e.composedPath().includes(el('search')))cancelSearch();});
el('province').addEventListener('change',cancelSearch);
el('coords').addEventListener('input',e=>{
  cancelSearch();
  const q=e.target.value.trim();
  if(q.length>=2&&!readLocation(q)&&!q.includes('://')){
    typingTimer=setTimeout(()=>searchSite(),450);
  }
});
el('search').addEventListener('keydown',e=>{
  if(e.key==='Escape'){cancelSearch();el('coords').focus();}
  if(el('matches').hidden||!['ArrowUp','ArrowDown'].includes(e.key))return;
  const options=[el('coords'),...el('matches').querySelectorAll('button:enabled')];
  e.preventDefault();
  options[(options.indexOf(e.target)+(e.key==='ArrowDown'?1:-1)+options.length)%options.length].focus();
});
async function searchSite(event){
  event?.preventDefault();
  cancelSearch();
  const q=el('coords').value.trim();
  const coords=readLocation(q);
  if(coords){
    if(canLeaveProject())choose(...coords);
    return;
  }
  const box=el('matches');
  box.hidden=false;
  expandSheet(false);
  if(q.includes('://')||q.length>160){box.textContent='ลิงก์นี้ไม่มีพิกัดหมุดที่อ่านได้ กรุณาคัดลอกละติจูดและลองจิจูด';return;}
  if(q.length<2){box.textContent='กรอกอย่างน้อย 2 ตัวอักษร';return;}
  const controller=searchController=new AbortController();
  const province=el('province').value;
  const places=document.createElement('div'),areas=document.createElement('div');
  places.textContent='กำลังค้นหาสถานที่…';
  const extra=document.createElement('section');
  box.replaceChildren(places,areas,extra,mapsLookup(q));
  window.offerPlaces?.(extra,q,(lat,lon)=>{
    if(!canLeaveProject())return;
    navigateArea(lat,lon,'ตรวจสอบตำแหน่งจาก Google',16);
    statusText('ตรวจจังหวัดให้ตรงกับตำแหน่ง แล้วแตะจุดจริง');
  });
  if(event)el('coords').blur();
  if(!areaPromise)areaPromise=json('/static/th-areas.json').then(data=>areaIndex(data.areas,
    Object.fromEntries(Array.from(el('province').options,o=>[o.text.split(' ·')[0],o.value]))));
  const localAreas=areaPromise.then(index=>{
    if(controller.signal.aborted)return;
    const results=findAreas(index,q,province);
    if(results.length){
      areas.textContent='พื้นที่โดยประมาณ • เลือกแล้วแตะหมุดจริง';
      areas.append(...results.map(row=>showResult(row,true)));
    }
  }).catch(()=>{areaPromise=null;areas.textContent='โหลดข้อมูลตำบลไม่ได้';});
  try{
    if(/^[0-9๐-๙]{5}$/.test(q)){
      await localAreas;
      places.textContent=areas.childElementCount?'':'ไม่พบพื้นที่ตามรหัสนี้ ลองค้นหาด้วยชื่อตำบล';
      return;
    }
    const data=event ? await placeProvider.search(q,controller.signal)
      : await json('/api/place-search?'+new URLSearchParams({q,province}),controller.signal);
    if(controller.signal.aborted)return;
    await localAreas;
    if(controller.signal.aborted)return;
    places.textContent=data.results.length?'สถานที่และสถานี':areas.childElementCount?'':'ไม่พบสถานที่ตรงชื่อ ลองเลือกพื้นที่หรือวางพิกัด';
    if(data.results.some(row=>row.source==='maptiler')){
      const credits=document.createElement('small');
      credits.innerHTML=' · <a href="https://www.maptiler.com/copyright/" target="_blank" rel="noopener">© MapTiler</a> · <a href="https://www.openstreetmap.org/copyright" target="_blank" rel="noopener">© OpenStreetMap contributors</a>';
      places.append(credits);
    }
    places.append(...data.results.map(row=>showResult(row,false)));
  }catch{if(!controller.signal.aborted)places.textContent='ค้นหาสถานที่ไม่ได้ ลองใช้พิกัด';}
}
el('gps').onclick=()=>{
  if(!navigator.geolocation){statusText('อุปกรณ์นี้ไม่รองรับตำแหน่ง กรุณาวางพิกัด',true);return;}
  if(!latestHeatmapData)return;
  const gps=el('gps');
  gps.disabled=true;
  gps.textContent='กำลังระบุตำแหน่ง…';
  const before=request,previous=marker;
  function done(){gps.disabled=false;gps.textContent='◎ ตำแหน่งฉัน';}
  navigator.geolocation.getCurrentPosition(({coords})=>{
    done();
    if(request!==before||marker!==previous||!canLeaveProject())return;
    navigateArea(coords.latitude,coords.longitude,'ตำแหน่งฉัน ±'+Math.round(coords.accuracy)+' ม.',16);
    statusText('ตรวจจังหวัดให้ตรงกับตำแหน่ง แล้วแตะจุดจริง');
  },()=>{done();statusText('เข้าถึงตำแหน่งไม่ได้ ลองค้นหาหรือวางพิกัด',true);},
  {enableHighAccuracy:true,timeout:12000,maximumAge:30000});
};
