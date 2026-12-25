const assert = require("node:assert/strict");
const {chromium} = require("playwright");
const base = process.env.TH_EVI_BASE_URL || "http://127.0.0.1:8057";
(async () => {
  const browser = await chromium.launch({executablePath: process.env.CHROMIUM_EXECUTABLE_PATH});
  try {
    const p = await browser.newPage({viewport:{width:1400,height:950}});
    p.setDefaultTimeout(115000);
    const errors = [];
    p.on("pageerror", e=>errors.push(e.message));
    const snapshots = {};
    for (const route of ["planning","executive"]) {
      await p.goto(base+"/"+route,{waitUntil:"domcontentloaded"});
      const planning = route==="planning";
      if (planning) {
        await p.fill("#province-search","เชียงใหม่");
        await p.click("#map-settings > summary");
        await p.selectOption("#metric","demand");
      }
      else await p.selectOption("#province","Chiang Mai");
      for (const size of planning ? ["1.0","0.5","0.25"] : ["0.5","0.25"]) {
        const response = p.waitForResponse(r=>r.url().includes("/api/heatmap?") && r.url().includes("resolution_km="+size));
        await p.selectOption("#resolution",size);
        if (planning || size==="0.5") await p.click(planning?"#load-btn":"#load-province");
        const res = await response;
        assert.equal(res.status(),200);
        await p.waitForFunction(({planning,size}) => (planning ? latestHeatmapData : cached?.surface)?.resolution_km===+size && (planning?heatmapLayer:heat).getLayers().length>0,{planning,size});
        const stats = await p.evaluate(planning=>{
          const d = planning?latestHeatmapData:cached.surface;
          const rows=d.points.filter(p=>p.san_sai_tambon && HeatCells.style(p,d));
          const layers=(planning?heatmapLayer:heat).getLayers();
          return {count:rows.length,areas:new Set(rows.map(p=>p.san_sai_tambon)).size,
            blue:layers.filter(l=>l.options.fillColor==="#77bce5").length,
            cells:layers.map(l=>[l.getBounds().toBBoxString(),l.options.fillColor,l.options.fillOpacity])};
        },planning);
        console.log(route,size,stats.areas,stats.count,stats.blue,stats.cells.length);
        assert.equal(stats.areas,12);
        assert.ok(stats.blue>0);
        if(planning) snapshots[size]=stats;
        else assert.ok(JSON.stringify(stats)===JSON.stringify(snapshots[size]),"Layer mismatch");
      }
    }
    await p.fill("#coords","18.92052, 98.99385");
    await p.selectOption("#province","Chiang Mai");
    await p.click("#find");
    await p.waitForSelector("#download:enabled, #message.error");
    assert.ok(await p.isEnabled("#download"),await p.innerText("#message"));
    console.log("Hospital",await p.innerText("#net"));
    assert.deepEqual(errors,[]);
  } finally {await browser.close();}
})().catch(e=>{console.error(e);process.exitCode=1});
