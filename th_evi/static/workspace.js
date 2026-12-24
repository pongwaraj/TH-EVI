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
    el('grip').addEventListener('click',ev=>ev.stopImmediatePropagation(),{capture:true,once:true});
  }
};
function resetSummary(){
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
  panel.replaceChildren(title,settings,note,owner,area,pair,status,project);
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
function cancelSearch(){
  searchController?.abort();
  el('matches').hidden=true;
}
document.addEventListener('click',e=>{if(!el('search').contains(e.target))cancelSearch();});
el('province').addEventListener('change',cancelSearch);
el('coords').addEventListener('keydown',e=>{if(e.key==='Escape')cancelSearch();});
async function searchSite(event){
  event.preventDefault();
  cancelSearch();
  const q=el('coords').value.trim();
  const coords=q.match(/^(-?\d+(?:\.\d+)?)[,\s]+(-?\d+(?:\.\d+)?)$/);
  if(coords){if(canLeaveProject())choose(+coords[1],+coords[2]);return;}
  const box=el('matches');
  box.hidden=false;
  expandSheet(false);
  if(q.length<2){box.textContent='กรอกอย่างน้อย 2 ตัวอักษร';return;}
  box.textContent='กำลังค้นหาในฐานข้อมูล TH-EVI…';
  const controller=searchController=new AbortController();
  try{
    const data=await json('/api/place-search?'+new URLSearchParams({q,province:el('province').value}),controller.signal);
    if(controller.signal.aborted)return;
    box.replaceChildren();
    for(const result of data.results){
      const option=provinceOption(result.province);
      const button=document.createElement('button');
      button.type='button';
      button.disabled=!option||option.disabled;
      button.textContent=[result.name,result.kind==='poi'?'สถานที่':result.kind==='station'?'สถานีชาร์จ':'',result.district,result.province_th,button.disabled?'รอข้อมูล':''].filter(Boolean).join(' · ');
      button.onclick=async()=>{
        if(!canLeaveProject())return;
        cancelSearch();
        if(latestHeatmapData?.province!==result.province){
          el('province').value=result.province;
          const pending=loadMap();
          const current=request;
          await pending;
          if(current!==request||!latestHeatmapData)return;
        }
        choose(result.lat,result.lon);
        const field=el('reports').querySelector('input[maxlength]');
        if(field)field.value=result.name.slice(0,64);
      };
      box.append(button);
    }
    if(!data.results.length)box.textContent='ไม่พบในฐานข้อมูล ลองชื่ออื่นหรือวางพิกัด';
  }catch{if(!controller.signal.aborted)box.textContent='ค้นหาไม่ได้ ลองวางพิกัดหรือแตะแผนที่';}
}
