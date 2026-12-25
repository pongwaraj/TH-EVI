const {chromium}=require(process.env.PLAYWRIGHT_MODULE||'playwright');
const assert=require('node:assert/strict');
(async()=>{
  const browser=await chromium.launch({channel:'chrome'});
  try{
    for(const mode of ['disabled','limit','ok','error']){
      const page=await browser.newPage({viewport:{width:393,height:852}});
      let sdk=0,reserved=0;
      await page.route('**/*',async route=>{
        const url=new URL(route.request().url());
        if(url.hostname==='maps.googleapis.com'){
          sdk++;
          return route.fulfill({contentType:'application/javascript',body:
            "window.google={maps:{importLibrary:async()=>({})}};thEviPlacesReady()"});
        }
        if(url.pathname.endsWith('/status'))return route.fulfill({json:{enabled:mode!=='disabled'}});
        if(url.pathname.endsWith('/reserve')){
          reserved++;
          return route.fulfill({json:mode==='limit'?{enabled:false,reason:'limit'}:{enabled:true,key:'test-only'}});
        }
        return route.fulfill({contentType:'text/html',body:'<div id="local">TH-EVI</div><section id="extra"></section>'});
      });
      await page.goto('https://example.test/');
      await page.addScriptTag({path:'th_evi/static/google-places.js'});
      await page.evaluate(()=>offerPlaces(document.querySelector('#extra'),'Meta Mall',(a,b)=>window.pin=[a,b]));
      assert.equal(sdk,0);
      if(mode!=='disabled'){
        await page.click('button');
        if(mode==='limit')await page.getByText(/ครบโควต้า/).waitFor();
        else{
          await page.waitForSelector('gmp-place-search',{state:'attached'});
          const selection=await page.evaluate(mode=>{
            const widget=document.querySelector('gmp-place-search');
            const query=widget.querySelector('gmp-place-text-search-request').textQuery;
            widget.dispatchEvent(Object.assign(new Event(mode==='error'?'gmp-error':'gmp-select'),
              {place:{location:{lat:()=>18.82,lng:()=>99.04}}}));
            return [query,window.pin||null];
          },mode);
          assert.deepEqual(selection,['Meta Mall, Thailand',mode==='ok'?[18.82,99.04]:null]);
          if(mode==='error')await page.getByText(/Google ไม่พร้อม/).waitFor();
        }
      }
      assert.equal(reserved,mode==='disabled'?0:1);
      assert.equal(sdk,['disabled','limit'].includes(mode)?0:1);
      assert(await page.locator('#local').isVisible());
      await page.close();
      console.log('PASS',mode);
    }
  }finally{await browser.close();}
})().catch(e=>{console.error(e);process.exitCode=1;});
