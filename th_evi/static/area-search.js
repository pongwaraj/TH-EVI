'use strict';
// Administrative coordinates are navigation aids, never report pins.
const cleanKey=value=>String(value??"").normalize('NFKC').toLowerCase()
  .replace(/[๐-๙]/g,c=>String(c.charCodeAt(0)-3664)).replace(/[^\p{L}\p{M}\d]/gu,'');
function areaIndex(rows,provinces){
  return rows.map(([th,district,enDistrict,tambon,enTambon,zip,lat,lon])=>{
    const province=provinces[th];
    const keys=[tambon,enTambon,district,enDistrict,th,province,zip].map(cleanKey);
    return {keys,th,district,tambon,zip,lat,lon,province};
  });
}
function findAreas(index,query,preferred){
  const terms=query.toLowerCase().replace(/([0-9๐-๙]{5})$/,' $1').replace(/(?:ตำบล|อำเภอ|จังหวัด|แขวง|เขต|[ตอจ]\.|tambon\b|amphoe\b)/gi,' ')
    .split(/[\s,]+/).map(cleanKey).filter(Boolean);
  const full=terms.join('');
  if(full.length<2)return [];
  const postal=terms.find(t=>/^\d{5}$/.test(t));
  if(!postal&&/^\d+$/.test(full))return [];
  const hits=[];
  for(const row of index){
    const k=row.keys;
    if(postal&&postal!==row.zip)continue;
    const exact=k.slice(0,2).includes(full);
    const matches=terms.every(t=>k.some(key=>key.includes(t)));
    const phrase=k.some(key=>key.includes(full));
    // Ignore street/house fragments only with an explicit local area and postal/district match.
    const nearby=Boolean(postal||terms.length>1)&&(terms.includes(k[0])||terms.includes(k[1])||full.includes(k[0])||full.includes(k[1]))&&[k[2],k[3],k[4],k[5],k[6]].some(key=>key&&key!==k[0]&&key!==k[1]&&full.includes(key));
    if(!matches&&!phrase&&!nearby)continue;
    const score=(row.province===preferred?0:5)+(exact?0:k.includes(full)?1:phrase?2:matches?3:4);
    hits.push({row,score});
  }
  return hits.sort((a,b)=>a.score-b.score).slice(0,10).map(h=>h.row);
}
function readLocation(raw){
  let q=raw.trim().replace(/[๐-๙]/g,c=>String(c.charCodeAt(0)-3664));
  try{q=decodeURIComponent(q);}catch{return null;}
  const point=q.match(/^(-?\d+(?:\.\d+)?)[,\s]+(-?\d+(?:\.\d+)?)$/)
    || q.match(/!3d(-?\d+\.\d+)!4d(-?\d+\.\d+)/)
    || q.match(/[?&](?:q|query|destination)=(-?\d+\.\d+),\s*(-?\d+\.\d+)/);
  return point?[Number(point[1]),Number(point[2])]:null;
}

function mapsLookup(query, english=false){
  const link=document.createElement('a');
  link.href='https://www.google.com/maps/search/?'+new URLSearchParams({api:'1',query});
  link.target='_blank';
  link.rel='noopener noreferrer';
  link.textContent=english?'Search Google Maps ↗ · paste coordinates here':'ค้นใน Google Maps ↗ แล้วนำพิกัดมาวาง';
  link.style.cssText='display:block;padding:10px 6px;color:#006055;background:white;font-size:14px;line-height:1.6';
  return link;
}
