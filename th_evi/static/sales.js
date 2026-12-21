(() => {
  const form=$("sales-form"), dialog=$("sales-dialog"), pins=L.layerGroup().addTo(map);
  const stages=["ใหม่","รอติดต่อ","ติดต่อแล้ว","สนใจ","นัดสำรวจ","เสนอราคาแล้ว","ปิดการขาย","พักติดตาม","ไม่สนใจ"];
  for(const stage of stages) {
    form.elements.stage.add(new Option(stage,stage));
    $("sales-stage").add(new Option(stage,stage));
  }
  let token="", rows=[], current, pending, generation=0, province="";
  function notify(message){ $("sales-msg").textContent=message; }
  async function request(path,method="GET",body) {
    const r=await fetch("/api/sales"+path,{method,cache:"no-store",headers:{Authorization:"Bearer "+token,"Content-Type":"application/json"},body:JSON.stringify(body)});
    const data=await r.json();
    if(!r.ok) throw Error(typeof data.detail==="string"?data.detail:"กรุณาตรวจข้อมูลแล้วลองใหม่");
    return data;
  }
  function filtered(){
    const q=$("sales-filter").value.trim().toLowerCase(), stage=$("sales-stage").value;
    return rows.filter(r=>(!$("my-leads").checked || (recorderName() && r.owner===recorderName())) && (!stage||r.stage===stage)&&[r.owner,r.name,r.district].join(" ").toLowerCase().includes(q));
  }
  $("my-leads").onchange=()=>{
    if ($("my-leads").checked && !recorderName()) {
      $("map-settings").open=true;
      $("recorded-by").focus();
      notify("กรอกชื่อผู้บันทึกให้ตรงกับชื่อผู้รับผิดชอบ");
    }
    render();
  };
  $("recorded-by").addEventListener("input",()=>{if ($("my-leads").checked) render()});
  $("sales-report").onclick=async()=>{
    const pin={...current,name:form.elements.name.value,address:form.elements.address.value,category:form.elements.category.value};
    dialog.close();
    map.setView([pin.lat,pin.lon],16,{animate:false});
    if (!coordinateHeatmapData()) await refreshHeatmap();
    reportFromPin(pin);
  };
  function render(){
    pins.clearLayers();
    const list=$("sales-list"), items=filtered();
    list.replaceChildren();
    $("sales-count").textContent=token?"("+items.length+"/"+rows.length+")":"";
    for(const r of items){
      const text=r.name+" · "+r.owner+" · "+r.stage+(r.follow?" · "+r.follow:"");
      const button=teamElement("button",text);
      button.onclick=()=>{map.setView([r.lat,r.lon],16);edit(r)};
      list.append(button);
      L.circleMarker([r.lat,r.lon],{radius:10,color:"#9c3900",fillColor:"#ffae3a",fillOpacity:.9,pane:"markerPane"})
        .bindTooltip(teamElement("span",text)).on("click",()=>edit(r)).addTo(pins);
    }
  }
  function lock(){
    token=""; rows=[]; pending=null; generation++;
    $("sales-tools").hidden=true; $("sales-auth").hidden=false;
    $("sales-key").value="";render();notify("");
    dialog.close();form.reset();$("sales-history").textContent="";map.closePopup();
  }
  window.refreshSales=async()=>{
    const p=apiProvinceValue(), seq=++generation;
    if(p!==province){
      province=p;rows=[];pending=null;render();
      $("sales-stage").value=$("sales-filter").value="";
    }
    if(!token)return;
    try {
      const data=await request("?province="+encodeURIComponent(p));
      if(seq!==generation)return;
      rows=data;render();notify("หมุดสีส้ม · "+$("province").value+" · กดโหลดใหม่เพื่อดูงานล่าสุด");
      $("sales-tools").hidden=false;$("sales-auth").hidden=true;
      if(pending){const r=pending;pending=null;window.startLead(r)}
    }catch(e){
      if(seq===generation){const draft=pending;lock();pending=draft;notify(e.message)}
    }
  };
  function edit(r){
    current=r;form.reset();
    for(const el of form.elements) if(el.name) el.value=r[el.name]??"";
    $("sales-title").textContent=r.id?"ติดตาม Lead":"เพิ่ม Lead";
    $("sales-location").textContent=[r.province,r.lat,r.lon,r.metric].filter(Boolean).join(" · ");
    $("sales-error").textContent="";
    $("sales-history").textContent=(r.history||[]).slice().reverse().map(h=>[new Date(h.at).toLocaleString("th-TH"),h.owner,h.stage,h.note,h.follow].filter(Boolean).join(" · ")).join("\n");
    form.querySelector("details").open=false;
    dialog.showModal();
  }
  function find(r){
    return rows.find(x=>(r.poi_id&&x.poi_id===r.poi_id)||Math.hypot((r.lat-x.lat)*111000,(r.lon-x.lon)*105000)<2);
  }
  window.startLead=r=>{
    if(r.province!==apiProvinceValue()){alert("กรุณาเลือกจังหวัด "+r.province+" ก่อน");return}
    if(!token){map.closePopup();pending=r;$("sales-key").focus();notify("ใส่รหัสทีมเพื่อเพิ่ม "+r.name);return}
    const prior=find(r);
    if(prior){edit(prior);$("sales-error").textContent="มี Lead แล้ว ผู้รับผิดชอบ "+prior.owner;return}
    edit({...r,owner:recorderName(),stage:stages[0],interest:"ยังไม่ระบุ"});
  };
  window.salesActions=(host,point)=>{
    if(point.hold || point.kind==="competitor")return;
    const buttons=teamElement("div","","popup-actions");
    function source(){
      const {lat,lon}=point, cell=cellAtPin(point);
      const metric=cell?metricLabel()+" "+fmt(pointMetricValue(cell)):"";
      return {lat,lon,province:point.source==="maptiler"?apiProvinceValue():(point.province||apiProvinceValue()),name:point.name||lat.toFixed(6)+", "+lon.toFixed(6),
        poi_id:point.poi_id||point.id?.split("/poi/")[1]||"",category:point.category||point.profile?.venue||"",
        district:point.district||"",phone:point.phone||"",address:point.address||"",source_url:point.source_url||"",metric};
    }
    const prior=find(source());
    const lead=teamElement("button",prior?"ดู Lead · "+prior.owner:"+ เพิ่มเป็น Lead","sales-mini primary");
    lead.onclick=()=>window.startLead(source());
    const short=teamElement("button","☆ เก็บไว้ดู","sales-mini");
    short.onclick=()=>{
      const r=source(), cell=cellAtPin(r);
      if(r.province!==apiProvinceValue()){alert("เลือกจังหวัดให้ตรงกับหมุดก่อน");return}
      addToShortlist({origin:r,key:"poi:"+r.province+":"+(r.poi_id||[r.lat,r.lon].join(",")),
        province:$("province").value,name:r.name.slice(0,160),lat:r.lat,lon:r.lon,
        metricLabel:cell?metricLabel():"",metricValue:cell?pointMetricValue(cell):null,
        dailyKwh:null,note:[r.category,r.district].filter(Boolean).join(" · ")});
      short.textContent=$("status").textContent;
    };
    buttons.append(lead,short);host.append(buttons);
  };
  form.onsubmit=async e=>{
    e.preventDefault();$("sales-save").disabled=true;
    const {history,id,...payload}=current;
    Object.assign(payload,Object.fromEntries(new FormData(form)));
    payload.follow=payload.follow||null;
    try{
      await request(id?"/"+id:"",id?"PATCH":"POST",payload);
      dialog.close();map.closePopup();await window.refreshSales();if(token)notify("บันทึก Lead แล้ว");
    }catch(err){$("sales-error").textContent=err.message}
    finally{$("sales-save").disabled=false}
  };
  $("sales-login").onclick=()=>{token=$("sales-key").value.trim();$("sales-key").value="";if(token)window.refreshSales()};
  $("sales-key").onkeydown=e=>{if(e.key==="Enter")$("sales-login").click()};
  $("sales-exit").onclick=lock;
  $("sales-cancel").onclick=()=>dialog.close();
  $("sales-reload").onclick=window.refreshSales;
  $("sales-filter").oninput=$("sales-stage").onchange=render;
  $("sales-export").onclick=()=>{
    const fields={name:"กิจการ",category:"ประเภท",province:"จังหวัด",district:"อำเภอ",address:"ที่อยู่",lat:"ละติจูด",lon:"ลองจิจูด",poi_id:"รหัส",owner:"ผู้รับผิดชอบ",stage:"สถานะ",contact:"ผู้ติดต่อ",phone:"โทรศัพท์",interest:"สนใจ",follow:"ติดตาม",note:"ผลติดต่อ",metric:"คะแนน",source_url:"แหล่งข้อมูล"};
    const escape=v=>{const s=String(v??"");return '"'+(/^[\s]*[=+@-]/.test(s)?"'":"")+s.replaceAll('"','""')+'"'};
    const csv=[Object.values(fields),...filtered().map(r=>Object.keys(fields).map(k=>r[k]))].map(a=>a.map(escape).join(",")).join("\r\n");
    const a=document.createElement("a");
    a.href=URL.createObjectURL(new Blob(["\ufeff",csv],{type:"text/csv;charset=utf-8"}));
    a.download="Leads-"+province+".csv";a.click();setTimeout(()=>URL.revokeObjectURL(a.href),2000);
  };
})();
