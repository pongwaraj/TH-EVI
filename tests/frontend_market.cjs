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
          host.style.cssText = 'position:fixed;inset:0;z-index:99999;overflow:auto;background:white';
          const point = {display_intensity:.2,intensity_layers:{net:.96,demand:.77}};
          const data = {province:'Phayao',resolution_km:.5,lat_step_deg:.01,lon_step_deg:.01};
          const screening = HeatCells.screening(point,data,'net');
          if (screening.intensity !== .96 || HeatCells.screening(point,data,'demand').intensity !== .77 ||
              HeatCells.screening({intensity:.05},data,'net') !== null) throw Error('Layer mismatch');
          await THEVISiteForecast.renderInto(host,{screening,lat:19.166897,lon:99.910588,province:'Phayao',year:2026});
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
        const balance = page.locator('[data-qa-market] .sf-balance');
        assert.match(await balance.innerText(),/โอกาสหลังหักการแข่งขัน.*96.0%/);
        assert.equal((await balance.innerText()).includes('เลือกสถานีเดิม'),!split);
        assert.ok(await balance.evaluate(el=>el.scrollWidth<=el.clientWidth+1));
        assert.equal(Boolean(row.market.daytime_comparison),split);
        assert.equal((await page.locator("[data-qa-market]").innerText()).includes('เที่ยวต่อวันทำงาน'),split);
        assert.equal(api.request().postDataJSON().market.transit_only,split);
        assert.match(await page.locator("[data-qa-market]").innerText(),/แยกยอดเข้าสถานี/);
        assert.match(await page.locator("[data-qa-market]").innerText(),/ทดลองกระจาย BEV/);
        const validation = page.locator('[data-qa-market] [data-market-validation]');
        await validation.locator('summary').click();
        assert.match(await validation.innerText(),/ยังไม่ได้ทดสอบกับยอดจริงในพะเยา/);
        assert.equal(await validation.locator('tr').count(),4);
        assert.deepEqual((await validation.locator('tr').last().locator('td').allTextContents()).slice(1),
          row.market.transfer_sensitivity.map(v=>v.toFixed(2)));
        assert.ok(await validation.evaluate(el=>el.scrollWidth<=el.clientWidth+1));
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
        if (!split) {
          const host = page.locator('[data-qa-market]');
          const rivals = host.locator('.sf-rivals');
          await rivals.locator('summary').click();
          const status = rivals.locator('[role=status]');
          const baseline = await status.innerText();
          assert.ok(baseline.includes(row.market.station_visits.toFixed(2)+' ครั้ง/วัน'));
          assert.match(baseline,/ส่วนแบ่งตลาด 10 กม/);
          const alter = async action => {
            const next = page.waitForResponse(r=>r.url().endsWith('/api/charging-demand/site-preview'));
            await action();
            const response = await next;
            assert.equal(response.status(),200);
            const trial = (await response.json()).scenarios[0].market;
            await status.filter({hasText:'ทดลอง '+trial.station_visits.toFixed(2)}).waitFor();
            assert.ok(trial.station_visits>row.market.station_visits);
            assert.equal(trial.rings[1].market_visits,row.market.rings[1].market_visits);
            return response.request().postDataJSON();
          };
          const hours = await alter(()=>rivals.locator('[data-rival-hours]').selectOption('12'));
          assert.equal(hours.competitor_weights.mg_lanna_phayao,.5);
          assert.equal(hours.competitor_weights.m2_hotel_waterside_kmz,undefined);
          const power = await alter(()=>rivals.locator('[data-rival-shared]').check());
          assert.equal(power.competitor_weights.mg_lanna_phayao,.25);
          assert.equal(power.competitor_weights.m2_hotel_waterside_kmz,.5);
          assert.equal(await host.locator('[data-sf-visits]').textContent(),view.headline);
          assert.ok(await rivals.evaluate(e=>e.scrollWidth<=e.clientWidth+1));
          await rivals.locator('button').click();
          assert.equal(await status.innerText(),baseline);
          assert.equal(await rivals.locator('[data-rival-shared]').isChecked(),false);
          await rivals.locator('summary').click();
          const panel = host.locator('.sf-destination');
          await panel.locator('summary').click();
          await panel.locator('[data-dest-apply]').click();
          assert.match(await panel.locator('[role=alert]').textContent(),/กรุณา/);
          for (const [key,n] of Object.entries({arrivals:1000,car_share:80,persons_per_car:2,
            bev_share:5,charge_probability:20,capture:50,overlap:25})) {
            await panel.locator('[data-dest="'+key+'"]').fill(String(n));
          }
          assert.ok(await panel.evaluate(el=>el.scrollWidth<=el.clientWidth+1));
          await panel.locator('[data-dest-apply]').click();
          await host.locator('[data-dest-result]').filter({hasText:/เพิ่มสุทธิ/}).waitFor({timeout:15000});
          assert.match(await host.locator('[data-dest-result]').textContent(),/เพิ่มสุทธิ 1.46/);
          assert.equal(await host.locator('[data-sf-visits]').textContent(),view.headline);
          assert.equal(await page.evaluate(()=>THEVISiteForecast.payload({
            lat:19.17,lon:99.91,province:'Phayao',year:2026}).market.destination),undefined);
          await panel.locator('[data-dest-clear]').click();
          await host.locator('.sf-destination:not([open])').waitFor();
          assert.equal(await panel.locator('[data-dest-result]').textContent(),'');
          const counts = host.locator('.sf-counts');
          await counts.locator('summary').click();
          await counts.locator('select').selectOption('window');
          for (const [k,v] of Object.entries({total:600,accessible:300,window_share:10})) {
            await counts.locator('[data-count="'+k+'"]').fill(String(v));
          }
          await counts.locator('[data-apply]').click();
          await host.locator('.sf-balance').filter({hasText:'ประมาณจากยอดนับบางช่วง'}).waitFor();
          assert.match(await host.innerText(),/6,000 คัน/);
          assert.ok(await counts.evaluate(el=>el.scrollWidth<=el.clientWidth+1));
          await counts.locator('[data-clear]').click();
          await host.locator('.sf-counts:not([open])').waitFor();
          assert.equal(await host.locator('[data-sf-visits]').textContent(),view.headline);
          await change('transfer','0');
          await change('publicDC','0');
          await change('throughShare','0');
          await host.locator('.sf-balance').filter({hasText:'ต่ำกว่า 1 ครั้ง/วัน'}).waitFor({timeout:15000});
          await change('transfer','100');
          await change('publicDC','25');
          await change('throughShare','50');
          await host.locator('[data-sf-visits]').waitFor();
        }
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
