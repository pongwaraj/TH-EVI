'use strict';
const staffSession = (async()=>{
  const byId = id => document.getElementById(id);
  const feedback = message => byId('feedback').textContent = message;
  async function api(path,method='GET',body){
    const res = await fetch('/api/analyst/'+path,{method,headers:{'Content-Type':'application/json'},body:JSON.stringify(body)});
    if(res.status===401 && path!=='login') location.reload();
    if(!res.ok){
      const detail = (await res.json().catch(()=>({}))).detail;
      throw Error(typeof detail==='string'?detail:res.status===422?'ตรวจชื่อผู้ใช้และรหัสผ่านอย่างน้อย 12 ตัว':'เชื่อมต่อไม่ได้ กรุณาลองอีกครั้ง');
    }
    return res.json();
  }
  const login = byId('login');
  if(login){
    login.onsubmit = async event=>{
      event.preventDefault();
      const button = login.querySelector('button');
      button.disabled=true;
      try{
        const data=Object.fromEntries(new FormData(login));
        if(data.replacement && data.replacement!==byId('repeat').value) throw Error('รหัสผ่านใหม่ไม่ตรงกัน');
        const result=await api('login','POST',data);
        if(result.change_required){
          byId('activate').hidden=false;
          byId('activate').disabled=false;
          login.elements.username.readOnly=login.elements.password.readOnly=true;
          button.textContent='ตั้งรหัสใหม่และเข้าสู่ระบบ';
          button.disabled=false;
          feedback('ตั้งรหัสผ่านใหม่อย่างน้อย 12 ตัวอักษร');
          login.elements.replacement.focus();
          return;
        }
        location.replace('/analyst');
      }catch(e){ feedback(e.message); button.disabled=false; }
    };
    return;
  }
  byId('logout').onclick = async()=>{
    try{await api('logout','POST',{});location.replace('/analyst');}
    catch{alert('ออกจากระบบไม่สำเร็จ โปรดลองอีกครั้ง');}
  };
  const me = await api('me');
  const roles = {viewer:'ดูแผนที่',analyst:'วิเคราะห์และดาวน์โหลด',admin:'ผู้ดูแลทีม'};
  document.querySelector('time').textContent = me.username+' · '+roles[me.role]+' · ปี '+(new Date().getFullYear()+543);
  window.addEventListener('pageshow',e=>{if(e.persisted) location.reload();});
  setInterval(()=>api('me').catch(()=>{}),60000);
  if(me.role!=='admin') return me;
  function options(select){
    for(const [value,label] of Object.entries(roles)) select.add(new Option(label,value));
  }
  const invite = byId('invite');
  options(invite.elements.role);
  async function refresh(){
    const list = await api('staff');
    const box = byId('members');
    box.replaceChildren();
    for(const person of list){
      const form = document.createElement('form');
      form.innerHTML='<strong></strong><select aria-label="สิทธิ์"></select><label><input type="checkbox"> ใช้งาน</label><button>บันทึก</button>';
      form.querySelector('strong').textContent = person.username;
      const [select,active,save] = form.elements;
      options(select);
      select.value = person.role;
      active.checked = person.active;
      if(person.username===me.username) select.disabled=active.disabled=save.disabled=true;
      form.onsubmit = async e=>{
        e.preventDefault();
        save.disabled=true;
        try{
          await api('staff/'+person.username,'PUT',{active:active.checked,role:select.value});
          feedback('บันทึกสิทธิ์ของ '+person.username+' แล้ว');
          await refresh();
        }catch(error){feedback(error.message);save.disabled=false;}
      };
      box.append(form);
    }
  }
  byId('manage').hidden=false;
  byId('manage').onclick=()=>{
    byId('team').showModal();
    feedback('');
    refresh().catch(e=>feedback(e.message));
  };
  byId('team').onclose=()=>invite.reset();
  invite.onsubmit=async e=>{
    e.preventDefault();
    try{
      await api('staff','POST',Object.fromEntries(new FormData(invite)));
      invite.reset();
      feedback('เพิ่มบัญชีแล้ว');
      await refresh();
    }catch(error){feedback(error.message);}
  };
  return me;
})();
