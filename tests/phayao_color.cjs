const fs=require('fs'),assert=require('node:assert/strict');
global.window={};
require('../th_evi/static/heat-cells.js');
const heat=window.HeatCells;
for(const province of ['พะเยา','Phayao','Chiang Mai','เชียงใหม่',undefined]){
 const test=heat.minimum({province});
 assert.equal(test,['พะเยา','Phayao'].includes(province)?.1:.3);
 for(const metric of ['demand','net']){
  for(const intensity of [0,.0999,.1,.2999,.3,1]){
   const point=Object.freeze({lat:19,lon:100,intensity_layers:{[metric]:intensity}});
   const style=heat.style(point,{province},metric);
   assert.equal(!!style,intensity>=test);
   if(style && intensity<.3)assert.equal(style.fillColor,'#77bce5');
   if(intensity>=.3)assert.deepEqual(style,heat.style(point,{province:'Chiang Mai'},metric));
  }
 }
}
