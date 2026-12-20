const {chromium} = require('playwright');
const assert = require('node:assert/strict');
const base = process.env.TH_EVI_BASE_URL || 'http://127.0.0.1:8173';
(async () => {
  const browser = await chromium.launch({headless:true, ...(process.env.CHROMIUM_EXECUTABLE_PATH ?
    {executablePath:process.env.CHROMIUM_EXECUTABLE_PATH} : {})});
  try {
    for (const workspace of ['planning','analysis','executive']) {
      const page = await browser.newPage({viewport:{width:1440,height:960}});
      const errors = [];
      page.on('pageerror',err=>errors.push(err.message));
      page.setDefaultTimeout(25000);
      await page.goto(base+'/'+workspace,{waitUntil:'domcontentloaded'});
      const province = workspace === 'executive' ? 'Phayao' : 'พะเยา';
      await page.waitForFunction(v=>[...document.querySelectorAll('#province option')].some(x=>x.value===v),province);
      await page.evaluate(v=>{
        const p=document.getElementById('province');
        p.value=v; p.dispatchEvent(new Event('change',{bubbles:true}));
        map.setView([19.17,99.9],14);
      },province);
      const dest = page.locator('[data-map-layer=destination]');
      for (const sort of ['ac','dc']) {
        const link = page.locator('.stay-downloads a[href$="sort='+sort+'"]');
        assert(await link.isVisible());
        assert.equal(await link.getAttribute('href'),'/api/phayao/hotel-leads.csv?sort='+sort);
      }
      await dest.check();
      await page.waitForFunction(()=>document.querySelector('.stay-info [role=status]').textContent.includes('63 '));
      assert.equal(await page.locator('[data-map-layer=heat]').isDisabled(),true);
      await page.selectOption('.stay-info select','12');
      await page.waitForFunction(()=>document.querySelector('.stay-info [role=status]').textContent.includes('63 '));
      const tips = await page.evaluate(()=>{
        const tips=[];
        map.eachLayer(l=>{const t=l.getTooltip?.()?.getContent()?.textContent;if(t?.includes('ที่พัก ')) tips.push(t);});
        return tips;
      });
      assert(tips.length>20 && tips.some(t=>t.includes('12 ชม.')));
      await dest.uncheck();
      assert.equal(await page.locator('[data-map-layer=heat]').isChecked(),true);
      await page.locator('[data-map-layer=pois]').check();
      await page.locator('.map-layers-control > button').click();
      await page.locator('.poi-groups input').first().uncheck();
      await page.locator('[data-poi-group=hotel]').check();
      assert.deepEqual(await page.evaluate(()=>map.getPoiGroups()),['hotel']);
      assert.equal(await page.evaluate(()=>{let n=0;map.eachLayer(l=>{if(l instanceof L.CircleMarker && l.options?.pane==='referenceMarkers') n++;});return n;}),64);
      assert.deepEqual(errors,[]);
      console.log('PASS',workspace,tips.length,'cells, 64 hotels');
      await page.close();
    }
  } finally {await browser.close();}
})();
