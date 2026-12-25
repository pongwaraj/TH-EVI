/* Only user-initiated Place Search text queries. No Google map, details,
   pagination or per-keystroke requests. Never persist provider results. */
(function(root){
  let loader, disabled=false;
  const prefix='/api/analyst/places/';
  async function endpoint(path){
    const response=await fetch(prefix+path,{method:path==='status'?'GET':'POST',
      headers:{'Content-Type':'application/json'},cache:'no-store',signal:AbortSignal.timeout(8000)});
    if(!response.ok)throw Error();
    return response.json();
  }
  function library(key){
    if(!loader)loader=new Promise((resolve,reject)=>{
      const script=document.createElement('script');
      root.thEviPlacesReady=()=>root.google.maps.importLibrary('places').then(resolve,reject);
      root.gm_authFailure=reject;
      script.onerror=reject;
      script.src='https://maps.googleapis.com/maps/api/js?'+new URLSearchParams({
        key,loading:'async',callback:'thEviPlacesReady',v:'weekly',region:'TH',language:'th',libraries:'places'});
      document.head.append(script);
    });
    return loader;
  }
  root.offerPlaces=async function(container,query,select,english=false){
    if(disabled || !query || query.length>160)return;
    const host=document.createElement('section');
    container.append(host);
    try{
      if(!availability)availability=endpoint('status').catch(()=>{availability=null;return {enabled:false};});
      if(!(await availability).enabled||!host.isConnected)return;
    }catch{return;}
    const button=document.createElement('button');
    button.type='button';
    button.textContent=english?'Search with Google Places':'ค้นเพิ่มเติมกับ Google Places';
    button.style.cssText='width:100%;min-height:44px;background:#edf5f6;color:#075960;font-weight:bold;border:0;border-radius:8px';
    host.append(button);
    button.onclick=async event=>{
      event.stopPropagation();
      if(disabled||button.disabled)return;
      button.disabled=true;
      const message=document.createElement('div');
      message.setAttribute('role','status');
      message.textContent=english?'Searching…':'กำลังค้นหาเพิ่มเติม…';
      host.replaceChildren(message);
      let timer;
      const fallback=limit=>{
        clearTimeout(timer);
        message.textContent=limit?(english?'Limit reached · TH-EVI only':'ครบโควต้าแล้ว • ใช้ผลจาก TH-EVI')
          :(english?'Google unavailable · using TH-EVI':'Google ไม่พร้อม • ใช้ผลจาก TH-EVI');
        host.replaceChildren(message);
      };
      try{
        const ticket=await endpoint('reserve');
        if(!ticket.enabled){disabled=true;fallback(ticket.reason==='limit');return;}
        if(!host.isConnected)return;
        await Promise.race([library(ticket.key),new Promise((_,reject)=>setTimeout(reject,12000))]);
        if(!host.isConnected)return;
        const list=document.createElement('gmp-place-search');
        list.setAttribute('selectable','');
        const text=document.createElement('gmp-place-text-search-request');
        text.setAttribute('max-result-count','5');
        list.append(document.createElement('gmp-place-all-content'),text);
        list.addEventListener('gmp-error',()=>fallback(false));
        list.addEventListener('gmp-load',()=>{
          clearTimeout(timer);
          message.textContent=list.places?.length===0?(english?'No Google results':'ไม่พบผลเพิ่มเติม'):
            (english?'Select to explore, then confirm the site':'เลือกเพื่อดูบริเวณ แล้วแตะจุดจริงบนแผนที่');
        });
        list.addEventListener('gmp-select',event=>{
          const location=event.place?.location;
          if(!location)return fallback(false);
          const lat=location.lat(), lon=location.lng();
          if(!(lat>=5&&lat<=21&&lon>=97&&lon<=106))return fallback(false);
          select(lat,lon);
        });
        host.append(list);
        host.scrollIntoView({block:'nearest'});
        const local=host.closest('#matches')?.firstElementChild;
        if(local){
          const observer=new MutationObserver(()=>{
            if(host.isConnected)host.scrollIntoView({block:'nearest'});
          });
          observer.observe(local,{childList:true});
          setTimeout(()=>observer.disconnect(),16000);
        }
        timer=setTimeout(()=>fallback(false),16000);
        text.textQuery=query+', Thailand';
      }catch{fallback(false);}
    };
  };
  let availability;
})(window);
