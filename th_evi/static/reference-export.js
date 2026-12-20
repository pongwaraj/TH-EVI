(function(root) {
  'use strict';
  function mount(map, getProvince) {
    let active=false, start=null, rectangle=null, wasDragging=false, selectionProvince=null;
    const control=L.control({position:'topright'});
    control.onAdd=()=>{
      const box=L.DomUtil.create('div','leaflet-bar');
      box.style.cssText='background:#fff;padding:8px;max-width:235px;font:13px sans-serif;line-height:1.4';
      box.innerHTML='<button type="button" style="padding:6px;cursor:pointer">ลากกรอบดาวน์โหลด POI / คู่แข่ง</button><div role="status" style="margin-top:4px"></div>';
      L.DomEvent.disableClickPropagation(box);L.DomEvent.disableScrollPropagation(box);
      const button=box.querySelector('button'), status=box.querySelector('div');
      function stop() {
        if(active && wasDragging) map.dragging.enable();
        active=false;start=null;map.getContainer().style.cursor='';
        button.textContent='ลากกรอบดาวน์โหลด POI / คู่แข่ง';
      }
      function abort() {stop();if(rectangle){map.removeLayer(rectangle);rectangle=null;}status.textContent='ยกเลิกการเลือกพื้นที่';}
      button.onclick=()=>{
        if(active){abort();return;}
        if(!getProvince()){status.textContent='เลือกจังหวัดก่อน';return;}
        active=true;selectionProvince=getProvince();wasDragging=map.dragging.enabled();if(wasDragging)map.dragging.disable();
        if(rectangle)map.removeLayer(rectangle);
        rectangle=null;map.getContainer().style.cursor='crosshair';button.textContent='ยกเลิกการลากกรอบ';
        status.textContent='กดค้างแล้วลากกรอบบนแผนที่';
      };
      map.on('mousedown',e=>{if(!active)return;start=e.latlng;rectangle=L.rectangle([start,start],{color:'#146c94',weight:2,fillOpacity:.1,interactive:false}).addTo(map);});
      map.on('mousemove',e=>{if(active&&start&&rectangle)rectangle.setBounds(L.latLngBounds(start,e.latlng));});
      map.on('mouseup',async e=>{
        if(!active||!start||!rectangle)return;
        const bounds=L.latLngBounds(start,e.latlng), province=getProvince();map._referenceExportBlockUntil=Date.now()+700;stop();
        if(province!==selectionProvince){status.textContent='จังหวัดเปลี่ยนระหว่างเลือกพื้นที่ กรุณาลองใหม่';return;}
        if(!province||bounds.getNorth()-bounds.getSouth()<.00001||bounds.getEast()-bounds.getWest()<.00001){status.textContent='กรอบเล็กเกินไป กรุณาลองใหม่';return;}
        status.textContent='กำลังเตรียมไฟล์…';button.disabled=true;
        try {
          const q=new URLSearchParams({province, sales:'true',south:bounds.getSouth(),north:bounds.getNorth(),west:bounds.getWest(),east:bounds.getEast()});
          const selection=map.getPoiGroups?.();
          if(selection) q.set('poi_groups',selection.join(','));
          const response=await fetch('/api/reference-export.csv?'+q);
          if(!response.ok){const detail=await response.json().catch(()=>({}));throw Error(detail.detail||'ไม่สามารถดาวน์โหลดได้ กรุณาลองใหม่');}
          const blob=await response.blob(), url=URL.createObjectURL(blob), a=document.createElement('a');
          a.href=url;a.download='TH-EVI-area-reference.csv';document.body.appendChild(a);a.click();a.remove();setTimeout(()=>URL.revokeObjectURL(url),30000);
          const pois=Number(response.headers.get('X-POI-Count')), stations=Number(response.headers.get('X-Station-Count'));
          const publicStatus=response.headers.get('X-OpenMap-Status'), publicCount=Number(response.headers.get('X-OpenMap-Count'));
          let note=publicStatus==='ok' ? ` · OSM เพิ่ม ${publicCount} จุด (ข้อมูลแผนที่อาจไม่ครบ)` : publicStatus==='too_large' ? ' · กรอบใหญ่เกินค้นหา OSM ให้ซูมและเลือกพื้นที่เล็กลง' : ' · OSM ขัดข้อง ไฟล์มีเฉพาะข้อมูล TH-EVI';
          status.textContent=`ดาวน์โหลดแล้ว · POI ${pois} จุด · สถานี ${stations} แห่ง` + (!pois||!stations ? ' · ไม่พบข้อมูลบางประเภทในกรอบ' : '') + note + ' · ที่อยู่ที่ไม่มีข้อมูลเว้นว่าง';
        } catch(err){status.textContent=err.message||'ไม่สามารถดาวน์โหลดได้';}
        finally{button.disabled=false;}
      });
      document.addEventListener('keydown',e=>{if(active&&e.key==='Escape')abort();});
      return box;
    };
    control.addTo(map);
    return control;
  }
  root.ReferenceExport={mount, isSelecting: map => Boolean(map._referenceExportBlockUntil && Date.now()<map._referenceExportBlockUntil)};
})(window);
