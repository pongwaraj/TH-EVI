const {chromium} = require(process.env.PLAYWRIGHT_MODULE || 'playwright');
const assert = require('node:assert/strict');
const base = process.env.TH_EVI_BASE_URL;
const {ANALYST_TEST_USERNAME:user, ANALYST_TEST_PASSWORD:pass} = process.env;
assert(['127.0.0.1','localhost'].includes(new URL(base).hostname) && user && pass,
  'Provide an isolated local test server and Analyst test credentials');
(async()=>{
  const browser=await chromium.launch({executablePath:process.env.CHROMIUM_EXECUTABLE_PATH});
  const p=await browser.newPage({viewport:{width:1440,height:960}});
  p.setDefaultTimeout(120000);
  const errors=[];
  p.on('pageerror',e=>errors.push(e.message));
  p.on('response',r=>{if(r.url().startsWith(base+'/api/')) console.log(r.status(),r.url().split('?')[0])});
  const title='QA เชียงใหม่ '+Date.now();
  try{
    await p.goto(base+'/analyst',{waitUntil:'domcontentloaded'});
    await p.fill('[name=username]',user);
    await p.fill('[name=password]',pass);
    await p.click('#login button');
    await p.waitForFunction(()=>typeof heatmapLayer!=='undefined' && heatmapLayer.getLayers().length>0);
    const pos=await p.evaluate(()=>{
      const pin=[18.8222883,99.0424964];
      map.setView(pin,15,{animate:false});
      const {x,y}=map.latLngToContainerPoint(pin);
      return {x,y};
    });
    await p.locator('#map').click({position:pos});
    const field=p.locator('#reports input[maxlength="64"]');
    await field.fill(title);

    await p.click('[data-brief]');
    await p.waitForSelector('#briefView[open]');
    for(let i=1;i<=4;i++){
      assert.match(await p.innerText('#pageNumber'),new RegExp('^'+i+' / 4'));
      await p.locator('#pageImage').evaluate(img=>img.decode());
      if(i<4)await p.click('#nextPage');
    }
    const [brief] = await Promise.all([p.waitForEvent('download'),p.click('#saveBrief')]);
    await p.click('#briefClose');
    await brief.saveAs('tmp/analyst-brief.pdf');
    const terms=p.locator('#reports details').filter({has:p.locator('[name=payment]')});
    await p.click('#reports [data-area-report] > details:first-of-type > summary');
    const assumptions=p.locator('#reports [name=visits]');
    await p.locator('#reports details details').filter({has:p.locator('[name=visits]')}).locator('summary').click();
    await assumptions.fill('27');
    await p.selectOption('#reports [name=business]','restaurant');
    await p.fill('#reports [name=visits_low]','30');
    assert.match(await p.innerText('#station'),/Low ≤ Base ≤ Best/);
    await p.fill('#reports [name=visits_low]','11');
    await p.fill('#reports [name=visits_best]','35');
    await p.fill('#reports [name=site_address]','เชียงใหม่');
    await p.fill('#reports [name=demand_note]','เปิด 24 ชั่วโมง');
    await p.fill('#reports [name=session_kwh]','30');
    await terms.last().locator(':scope > summary').click();
    await p.selectOption('#reports [name=payment]','rent');
    await p.fill('#reports [name=rent]','3500');
    await p.fill('#reports [name=rate]','0.80');
    await p.click('.otherReports > summary');
    await p.click('[data-investment] summary');
    await p.fill('[name=invest_capex]','4600000');
    await p.fill('[name=invest_growth]','15');
    await p.selectOption('[name=invest_case]','best');
    await p.selectOption('[name=invest_land]','rent');
    await p.fill('[name=invest_kw]','180');
    await p.fill('[name=invest_units]','2');
    await p.fill('[name=invest_ports]','2');
    await p.locator('[data-invest-preview]').filter({hasText:'DC 180 kW'}).waitFor();
    await p.click('details:has(> .projectFields) > summary');
    await p.selectOption('.stage','analysis');
    await p.click('.saveProject');
    await p.waitForSelector('[data-pid][data-revision="1"]');
    await p.reload({waitUntil:'domcontentloaded'});
    await p.waitForSelector('#coords:enabled');
    await p.click('#projects');
    await p.locator('#projectList button').filter({hasText:title}).click();
    await p.waitForSelector('[data-pid]');
    assert.equal(await field.inputValue(),title);
    assert.equal(await p.inputValue('.stage'),'analysis');
    assert.equal(Number(await assumptions.inputValue()),27);
    assert.equal(await p.inputValue('#reports [name=business]'),'restaurant');
    assert.equal(Number(await p.inputValue('#reports [name=visits_low]')),11);
    assert.equal(Number(await p.inputValue('#reports [name=visits_best]')),35);
    assert.equal(await p.inputValue('#reports [name=site_address]'),'เชียงใหม่');
    assert.equal(await p.inputValue('#reports [name=demand_note]'),'เปิด 24 ชั่วโมง');
    assert.equal(await p.inputValue('[name=invest_capex]'),'4600000');
    assert.equal(await p.inputValue('[name=invest_case]'),'best');
    assert.equal(await p.inputValue('[name=invest_land]'),'rent');
    assert.equal(await p.inputValue('[name=invest_growth]'),'15');
    assert.equal(await p.inputValue('#reports [name=payment]'),'rent');
    assert.equal(Number(await p.inputValue('#reports [name=rent]')),3500);
    assert.equal(Number(await p.inputValue('#reports [name=rate]')),0.8);
    await p.click('details:has(> .projectFields) > summary');
    await p.click('.otherReports > summary');
    await p.selectOption('.stage','proposal');
    await p.click('.saveProject');
    await p.waitForSelector('[data-revision="2"]');
    for(const [selector,ext] of [['button[onclick]:not([data-pair]):not([data-owner-pdf]):not([data-brief])','pdf'],['[data-owner-pdf]','owner.pdf'],['[data-pair]','zip']]){
      const [download]=await Promise.all([p.waitForEvent('download'),p.click('#reports '+selector)]);
      await download.saveAs('tmp/analyst-flow.'+ext);
      console.log(download.suggestedFilename());
    }
    assert.match(await p.innerText('[data-report-status]'),/ZIP/);
    for(const kind of ['area','proposal','investment']){
      const [file]=await Promise.all([p.waitForEvent('download'),p.click('[data-word='+kind+']')]);
      assert.ok(file.suggestedFilename().endsWith('.docx'));
      await file.saveAs('tmp/analyst-'+kind+'.docx');
      console.log(file.suggestedFilename());
    }
    await p.click('#recent');
    await p.locator('#events article').filter({hasText:title}).first().waitFor();
    assert.match(await p.innerText('.saveState'),/บันทึกแล้ว/);
    assert.match(await p.innerText('[data-report-status]'),/Word/);
    await p.keyboard.press('Escape');
    const original=await p.inputValue('#province');
    const draft=title+' draft';
    await field.fill(draft);
    for(const [target,coords] of [['Bangkok','13.7563, 100.5018'],[original,'18.907381, 98.947295']]){
      const from=await p.inputValue('#province');
      const pin=await p.inputValue('#coords');
      await p.selectOption('#province',target);
      await p.click('#switchMap [value=stay]');
      assert.equal(await p.inputValue('#province'),from);
      assert.equal(await p.inputValue('#coords'),pin);
      assert.equal(await field.inputValue(),draft);
      await p.selectOption('#province',target);
      await p.click('#switchAccept');
      await p.waitForSelector('#coords:enabled');
      assert.equal(await p.inputValue('#province'),target);
      assert.equal(await p.isDisabled('#grid'),target==='Bangkok');
      assert.equal(await field.count(),0);
      await p.fill('#coords',coords);
      await p.press('#coords','Enter');
      await field.fill(draft);
    }
    await p.selectOption('#province','Bangkok');
    await p.waitForSelector('#switchMap[open]');
    await p.keyboard.press('Escape');
    await p.waitForSelector('#switchMap',{state:'hidden'});
    assert.equal(await p.inputValue('#province'),original);
    assert.equal(await field.inputValue(),draft);
    assert.deepEqual(errors,[]);
  }catch(e){
    console.log(errors,await p.locator('body').innerText().then(t=>t.slice(-420)));
    throw e;
  }finally{await browser.close()}
})().catch(e=>{console.error(e);process.exitCode=1});
