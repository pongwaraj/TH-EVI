const {chromium} = require(process.env.PLAYWRIGHT_MODULE || 'playwright');
const assert = require('node:assert/strict');
const base = process.env.TH_EVI_BASE_URL || 'http://127.0.0.1:8000';
(async()=>{
  const browser = await chromium.launch({headless:true, executablePath:process.env.CHROMIUM_EXECUTABLE_PATH});
  try {
    for (const workspace of ['planning','analysis']) {
      const page = await browser.newPage({viewport:{width:390,height:844}});
      await page.goto(base+'/'+workspace,{waitUntil:'domcontentloaded'});
      const results = await page.evaluate(async()=>{
        const data = await (await fetch('/api/heatmap?province=Phayao&year=2026&resolution_km=1')).json();
        const layer=L.layerGroup().addTo(map);
        THEVISiteForecast.showTourism(layer, data);
        const toggle=document.querySelector('[data-sf="areaMode"]');
        const count=()=>layer.getLayers().filter(s=>s instanceof L.GeoJSON).length;
        const outline=document.querySelector('[data-show-tourism]');
        if (layer.getLayers().length) throw Error('tourism visible by default');
        outline.click();
        if (!layer.getLayers().some(s=>s instanceof L.Circle)) throw Error('no radius on request');
        outline.click();
        if (layer.getLayers().length) throw Error('radius still visible');
        outline.click();
        const original=count();
        toggle.click();
        const expanded=count();
        const d=document.createElement('section');
        document.body.prepend(d);
        await THEVISiteForecast.renderInto(d,{lat:19.178148,lon:99.888549,year:2026,province:'พะเยา'});
        const text=d.innerText;
        toggle.click();
        return [original,expanded,count(),text.slice(0,550)];
      });
      console.log(workspace,results);
      assert.deepEqual(results.slice(0,3),[0,2,0]);
      assert.match(results[3],/ทดลองหลายจุด · 2 แหล่ง/);
      await page.close();
    }
  } finally {await browser.close();}
})().catch(e=>{console.error(e);process.exitCode=1;});
