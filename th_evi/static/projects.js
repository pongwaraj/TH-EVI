'use strict';
const stages={survey:'สำรวจพื้นที่',analysis:'วิเคราะห์ทำเล',proposal:'เตรียมข้อเสนอ',presented:'เสนอเจ้าของพื้นที่แล้ว'};
const portfolio=el('portfolio');
let projectRows=[];
function stageOptions(select){
  for(const [key,label] of Object.entries(stages)) select.add(new Option(label,key));
}
stageOptions(el('filterStage'));
const thaiTime=seconds=>new Date(seconds*1000).toLocaleString('th-TH',{timeZone:'Asia/Bangkok',dateStyle:'medium',timeStyle:'short'});
const provinceOption=name=>Array.from(el('province').options).find(o=>o.value===name);
async function projectRequest(path='',options={}){
  const res=await fetch('/api/analyst/projects'+path,options);
  if(res.status===401) throw Error('กรุณาเข้าสู่ระบบใหม่');
  if(!res.ok){
    const info=await res.json().catch(()=>({}));
    throw Error(typeof info.detail==='string'?info.detail:'ตรวจสอบชื่อโครงการและตัวเลขอีกครั้ง');
  }
  return res.json();
}
async function showTimeline(panel,id){
  const target=panel.querySelector('.timeline');
  target.textContent='กำลังโหลดประวัติ…';
  try{
    const events=await projectRequest('/'+id+'/timeline');
    target.textContent=events.map(e=>stages[e.stage]+' · '+e.actor+' · '+thaiTime(e.at)).join('\n');
  }catch(e){target.textContent=e.message;}
}
function setupProject(){
  const panel=el('reports').firstElementChild;
  const title=panel.querySelector('input[maxlength]');
  title.placeholder='ชื่อโครงการหรือทำเล';
  title.setAttribute('aria-label',title.placeholder);
  panel.querySelector('[data-pair]').before(el('projectFields').content.cloneNode(true));
  const stage=panel.querySelector('.stage');
  const save=panel.querySelector('.saveProject');
  const state=panel.querySelector('.saveState');
  stageOptions(stage);
  panel.addEventListener('input',()=>{state.dataset.dirty='1';state.textContent='ยังไม่ได้บันทึกการเปลี่ยนแปลง';});
  save.onclick=async()=>{
    if(!title.value.trim()){title.focus();state.textContent='ระบุชื่อโครงการก่อนบันทึก';return;}
    const payload=JSON.parse(decodeURIComponent(panel.dataset.areaReport));
    for(const field of panel.querySelectorAll('[name]')){
      if(!field.checkValidity()){
        field.closest('details').open=true;
        field.reportValidity();
        return;
      }
      if(field.value!=='') payload[field.name]=field.value;
    }
    const id=panel.dataset.pid;
    Object.assign(payload,{site:title.value.trim(),stage:stage.value,notes:panel.querySelector('textarea').value,
      grid:Number(el('grid').value),metric:currentMetric(),revision:Number(panel.dataset.revision||0)});
    save.disabled=true;
    state.textContent='กำลังบันทึก…';
    try{
      const item=await projectRequest(id?'/'+id:'',{method:id?'PUT':'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(payload)});
      panel.dataset.pid=item.id;
      panel.dataset.revision=item.revision;
      save.textContent='บันทึกการเปลี่ยนแปลง';
      if(state.textContent==='กำลังบันทึก…'){delete state.dataset.dirty;state.textContent='บันทึกแล้ว · '+thaiTime(item.updated);}
      showTimeline(panel,item.id);
    }catch(e){state.textContent=e.message;}
    finally{save.disabled=false;}
  };
}
function canLeaveProject(){
  const state=document.querySelector('#reports .saveState');
  if(!state)return true;
  if(state.textContent==='กำลังบันทึก…')return false;
  return !state.dataset.dirty||confirm('มีข้อมูลที่ยังไม่ได้บันทึก ต้องการออกจากโครงการนี้หรือไม่');
}
window.addEventListener('beforeunload',e=>{
  if(document.querySelector('.saveState[data-dirty]')){e.preventDefault();e.returnValue=true;}
});
async function openProject(item){
  if(!canLeaveProject())return;
  const d=item.details;
  const option=provinceOption(d.province);
  if(!option||option.disabled){el('projectCount').textContent='ยังไม่มีแผนที่จังหวัดนี้';return;}
  portfolio.close();
  el('metric').value=d.metric;
  if(latestHeatmapData?.province!==d.province||Number(el('grid').value)!==d.grid){
    el('province').value=d.province;
    el('grid').value=String(d.grid);
    clearPin();
    const pending=loadMap();
    const active=request;
    await pending;
    if(active!==request||!latestHeatmapData)return;
  }else draw();
  choose(d.lat,d.lon);
  const panel=el('reports').firstElementChild;
  if(!panel)return;
  panel.dataset.pid=item.id;
  panel.dataset.revision=item.revision;
  panel.querySelector('input[maxlength]').value=d.site;
  panel.querySelector('.stage').value=d.stage;
  panel.querySelector('textarea').value=d.notes;
  for(const field of panel.querySelectorAll('[name]')) {
    const defaults={business:'general',invest_case:'base',invest_land:'none',invest_growth:'10'};
    field.value=d[field.name]??defaults[field.name]??'';
  }
  panel.querySelector('.saveProject').textContent='บันทึกการเปลี่ยนแปลง';
  panel.querySelector('.saveState').textContent='เจ้าของงาน '+item.owner+' · '+thaiTime(item.updated);
  requestSummary();
  showTimeline(panel,item.id);
  statusText(d.year===year?'เปิดโครงการแล้ว · ปักหมุดใหม่เพื่อเริ่มงานใหม่':'เปิดด้วยข้อมูลปีปัจจุบัน จากโครงการปี '+(d.year+543));
}
function listProjects(){
  const box=el('projectList');
  box.replaceChildren();
  const term=el('findProject').value.trim().toLowerCase();
  const filter=el('filterStage').value;
  for(const item of projectRows){
    const d=item.details;
    const province=provinceOption(d.province)?.text||d.province;
    if(filter&&filter!==d.stage)continue;
    if(![d.site,province,item.owner].join(' ').toLowerCase().includes(term))continue;
    const button=document.createElement('button');
    const title=document.createElement('strong');
    const badge=document.createElement('span');
    const detail=document.createElement('small');
    title.textContent=d.site;
    badge.textContent=stages[d.stage];
    detail.textContent=[province,item.owner,thaiTime(item.updated)].join(' · ');
    button.append(title,badge,detail);
    button.onclick=()=>openProject(item);
    box.append(button);
  }
  el('projectCount').textContent=box.childElementCount?box.childElementCount+' โครงการ · แตะเพื่อเปิดหมุดและสมมติฐาน':projectRows.length?'ไม่พบโครงการที่ตรงกัน':'เริ่มโครงการแรกโดยปักหมุด ตั้งชื่อ แล้วกดบันทึกโครงการใหม่';
}
el('projects').onclick=async()=>{
  portfolio.showModal();
  el('findProject').value=el('filterStage').value='';
  el('projectList').replaceChildren();
  el('projectCount').textContent='กำลังโหลดโครงการ…';
  projectRows=[];
  try{projectRows=await projectRequest();listProjects();}
  catch(e){el('projectCount').textContent=e.message;}
};
el('closeProjects').onclick=()=>portfolio.close();
el('findProject').oninput=el('filterStage').onchange=listProjects;
