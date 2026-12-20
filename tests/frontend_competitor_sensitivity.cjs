const {chromium} = require(process.env.PLAYWRIGHT_MODULE || 'playwright');
const assert = require('node:assert/strict');
const base = process.env.TH_EVI_BASE_URL || 'http://127.0.0.1:8000';
(async()=>{
  const browser = await chromium.launch({headless:true, executablePath:process.env.CHROMIUM_EXECUTABLE_PATH});
  try {
    for (const workspace of ['planning','analysis']) {
      const page = await browser.newPage({viewport:{width:390,height:844}});
      await page.goto(base+'/'+workspace,{waitUntil:'domcontentloaded'});
      for (const key of ['modelReturn','multiTrip','seasonal','areaMode','splitRoad'])
        await page.locator('[data-sf='+key+']').evaluate(e=>e.click());
      await page.locator('[data-sf=month11]').evaluate(e=>{e.value=2;e.dispatchEvent(new Event('change'));});
      for (const [lat,lon] of [[19.17,99.9],[19.166897,99.910588]]) {
        await page.evaluate(async context=>{
          const d=document.createElement('section');
          d.id='trial';
          d.style='position:fixed;top:0;left:0;z-index:99999;background:white;width:300px;height:90vh;overflow:auto';
          document.body.prepend(d);
          await THEVISiteForecast.renderInto(d, context);
        }, {lat,lon,year:2026,province:'พะเยา'});
        const checkTotals = async (table) => {
          const cells = await table.locator('tbody tr').evaluateAll(rows=>rows.map(r=>[...r.cells].slice(1).map(c=>Number(c.textContent))));
          assert.equal(cells.length,6);
          for (const i of [0,1]) assert(Math.abs(cells.slice(0,5).reduce((a,b)=>a+b[i],0)-cells[5][i]) < 1e-8);
        };
        await checkTotals(page.locator('#trial > .sf-segments'));
        const box=page.locator('#trial .sf-rivals');
        await box.locator('summary').click();
        const status=box.locator('[role=status]');
        const original=await status.innerText();
        const distance=box.locator('[data-road-mode]');
        assert.equal(await distance.inputValue(), 'straight');
        for (const m of ['outbound','inbound','balanced']) {
          await distance.selectOption(m);
          await page.waitForFunction(()=>document.querySelector('#trial .sf-rivals [role=status]').textContent.includes('เปลี่ยนแปลง'));
          await checkTotals(box.locator('.sf-segments'));
          if (m==='balanced') console.log(workspace,lat,m,await box.locator('.sf-segments').innerText());
        }
        assert(await box.evaluate(e=>e.scrollWidth<=e.clientWidth+1));
        await box.locator('button').click();
        assert.equal(await distance.inputValue(), 'straight');
        assert.equal(await status.innerText(), original);
        const values=[];
        for (const w of ['0.5','0']) {
          for (const id of ['byd_hornbill_motor_phayao','mg_lanna_phayao'])
            await box.locator('[data-rival="'+id+'"]').selectOption(w);
          await page.waitForFunction(()=>document.querySelector('#trial .sf-rivals [role=status]').textContent.includes('เปลี่ยนแปลง'));
          const value=await status.innerText();
          console.log(workspace,lat,w,value);
          values.push(Number(value.match(/ทดลอง ([0-9.]+)/)[1]));
        }
        assert(values[1]>values[0]);
        assert(await box.evaluate(e=>e.scrollWidth<=e.clientWidth+1));
        await box.locator('button').click();
        assert.equal(await status.innerText(), original);
        await page.locator('#trial').evaluate(e=>e.remove());
      }
      await page.close();
    }
  } finally {await browser.close();}
})().catch(e=>{console.error(e);process.exitCode=1;});
