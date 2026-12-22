const {chromium} = require(process.env.PLAYWRIGHT_MODULE || 'playwright');
const assert = require('node:assert/strict');
const base = process.env.TH_EVI_BASE_URL || 'http://127.0.0.1:8000';

(async () => {
  const browser = await chromium.launch({executablePath: process.env.CHROMIUM_EXECUTABLE_PATH});
  try {
    for (const workspace of ['planning', 'analysis']) {
      const page = await browser.newPage({viewport:{width:390,height:844}});
      const errors = [];
      page.on('pageerror', e => errors.push(e.message));
      await page.goto(base + '/' + workspace, {waitUntil:'domcontentloaded'});
      for (const split of [false, true]) {
        const response = page.waitForResponse(r => r.url().endsWith('/api/charging-demand/site-preview'), {timeout:90000});
        const view = await page.evaluate(async split => {
          const host = document.createElement('section');
          document.body.prepend(host);
          if (split) {
            document.querySelector('[data-qa-market]').remove();
            document.querySelector('[data-sf="splitRoad"]').click();
            document.querySelector('[data-sf="transitOnly"]').click();
            document.querySelector('[data-sf="daytime"]').click();
          }
          host.dataset.qaMarket = '';
          await THEVISiteForecast.renderInto(host,{lat:19.166897,lon:99.910588,province:'Phayao',year:2026});
          return {headline:host.querySelector('[data-sf-visits]')?.textContent,
            rings:host.querySelector('.sf-market tr')?.innerText,
            segments:!!host.querySelector('.sf-segments'), state:host.dataset.estimateStatus};
        }, split);
        const api = await response;
        assert.equal(api.status(), 200);
        const row = (await api.json()).scenarios[0];
        assert.equal(view.state, 'ready');
        assert.match(view.rings,/5 กม.*10 กม/);
        assert.equal(view.segments,split);
        assert.equal(Boolean(row.market.daytime_comparison),split);
        assert.equal((await page.locator("[data-qa-market]").innerText()).includes('เที่ยวต่อวันทำงาน'),split);
        assert.equal(api.request().postDataJSON().market.transit_only,split);
        assert.match(await page.locator("[data-qa-market]").innerText(),/แยกยอดเข้าสถานี/);
        assert.match(await page.locator("[data-qa-market]").innerText(),/ทดลองกระจาย BEV/);
        const rows = page.locator('[data-qa-market] .sf-dwell tbody tr');
        assert.deepEqual(await rows.first().locator('td').allTextContents(),['คาเฟ่','45','4.7','30','DC']);
        assert.equal(await rows.last().locator('td').last().textContent(),'AC/DC');
        const change = (key,value) => page.locator('[data-sf="'+key+'"]').evaluate((el,v)=>{
          el.value = v;
          el.dispatchEvent(new Event('change'));
        },value);
        await change('park_cafe','5');
        assert.deepEqual(await rows.first().locator('td').allTextContents(),['คาเฟ่','5','0','0','ไม่มี']);
        await change('park_cafe','');
        assert.equal(await rows.count(),0);
        await change('park_cafe','45');
        await change('acPower','0.1');
        assert.equal(await rows.last().locator('td').last().textContent(),'DC');
        await change('acPower','7');
        assert.equal(await page.locator('[data-qa-market] [data-sf-visits]').textContent(),view.headline);
        const expected = split ? row.estimated_charging_visits_per_day : row.market.station_visits;
        assert.ok(Math.abs(Number(view.headline)-expected)<.0051);
        console.log(workspace, split ? 'segmented' : 'market', view.headline);
      }
      await page.evaluate(()=>{
        const panel = document.createElement('div');
        panel.id = 'qa-dwell';
        document.body.prepend(panel);
        THEVISiteForecast.mountSettings(panel);
        panel.querySelector('.sf-dwell').closest('details').open = true;
        panel.querySelector('[data-sf="bays"]').value = '4';
        panel.querySelector('[data-sf="bays"]').dispatchEvent(new Event('change'));
      });
      const panel = page.locator('#qa-dwell .sf-dwell');
      assert.deepEqual(await panel.locator('tbody tr').first().locator('td').allTextContents(),
        ['คาเฟ่','45','4.7','20','ไม่มี']);
      assert.ok(await panel.evaluate(el => el.scrollWidth <= el.clientWidth + 1));
      assert.deepEqual(errors,[]);
      await page.close();
    }
  } finally {await browser.close();}
})().catch(e=>{console.error(e);process.exitCode=1;});
