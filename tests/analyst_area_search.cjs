const assert=require('node:assert/strict'),fs=require('node:fs');
const source=fs.readFileSync('th_evi/static/area-search.js','utf8');
const {areaIndex,findAreas,readLocation}=Function(source+';return {areaIndex,findAreas,readLocation}')();
const {areas}=JSON.parse(fs.readFileSync('th_evi/static/th-areas.json','utf8'));
const index=areaIndex(areas,{'เชียงใหม่':'Chiang Mai'});
for(const q of ['ต.สันทรายน้อย อ.สันทราย จ.เชียงใหม่ 50210','San Sai Noi 50210','สันทรายน้อย ๕๐๒๑๐']){
  const rows=findAreas(index,q,'Chiang Mai');
  assert.equal(rows[0].tambon,'สันทรายน้อย');
  assert(rows.every(r=>r.zip==='50210'));
}
assert(findAreas(index,'50210','Chiang Mai').length>1);
assert.deepEqual(readLocation('https://www.google.com/maps/search/?api=1&query=18.83%2C99.05'),[18.83,99.05]);
assert.deepEqual(readLocation('18.83 99.05'),[18.83,99.05]);
assert.equal(readLocation('https://maps.app.goo.gl/xyz'),null);
assert.equal(readLocation('https://www.google.com/maps/@18.83,99.05,13z'),null);
assert.equal(findAreas(index,'7-11','Chiang Mai').length,0);
assert.equal(findAreas(index,'offline','Chiang Mai').length,0);
assert(findAreas(index,'123 หมู่ 4 ต.สันทรายน้อย 50210','Chiang Mai').some(r=>r.tambon==='สันทรายน้อย'));
