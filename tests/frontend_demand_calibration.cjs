const assert = require("node:assert/strict");
const { chromium } = require(process.env.PLAYWRIGHT_MODULE || "playwright");
const base = process.env.TH_EVI_BASE_URL || "http://127.0.0.1:8000";
(async () => {
  const browser = await chromium.launch({executablePath:process.env.CHROMIUM_EXECUTABLE_PATH});
  try {
    const page = await browser.newPage({viewport:{width:1440,height:1000}});
    page.setDefaultTimeout(120000);
    const errors = [];
    page.on("pageerror", e => errors.push(e.message));
    await page.goto(base+"/planning", {waitUntil:"domcontentloaded"});
    // Planning defaults to net opportunity. Executive renders the demand layer.
    await page.click("#map-settings > summary");
    await page.selectOption("#metric", "demand");
    await page.waitForFunction(() => heatmapLayer.getLayers().length && !document.querySelector("#load-btn").disabled);
    await page.evaluate(() => {
      const pin = L.latLng(18.803613,99.030278);
      map.setView(pin,15,{animate:false});
      heatmapLayer.getLayers().find(l => l.getBounds().contains(pin)).fire("click",{latlng:pin});
    });
    const compare = page.locator("[data-calibrated]");
    await compare.waitFor();
    const sessions = await compare.getAttribute("data-calibrated");
    console.log("Planning", sessions);
    assert.equal(sessions, "14.38");
    const venue = page.locator("[data-venue-type]");
    assert.equal(await venue.inputValue(), "residential");
    await venue.selectOption("tourism");
    assert.equal(await compare.getAttribute("data-calibrated"), "12.76");
    await venue.selectOption("residential");
    assert.equal(await compare.getAttribute("data-calibrated"), sessions);
    await page.goto(base+"/executive", {waitUntil:"domcontentloaded"});
    await page.waitForSelector("#province option:nth-child(2)", {state:"attached"});
    await page.fill("#coords","18.803613, 99.030278");
    await page.click("#find");
    await page.waitForFunction(() => document.querySelector('[name=kw]').value);
    assert.equal(await page.inputValue("#venue-type"), "residential");
    await page.fill("[name=demand]", "44");
    await page.selectOption("#venue-type","road");
    await page.fill("[name=kw]", "120");
    await page.fill("[name=cabinets]", "1");
    assert.match(await page.innerText("#calibration-note"), /12\.76/);
    await page.selectOption("#venue-type","residential");
    await page.fill("[name=kw]", "120");
    await page.fill("[name=cabinets]", "1");
    assert.equal(await page.inputValue("[name=demand]"),"44");
    await page.click("#use-calibration");
    assert.equal(await page.inputValue("[name=demand]"),sessions);
    await page.fill("[name=kw]", "240");
    await page.fill("[name=cabinets]", "3");
    assert.equal(await page.inputValue("[name=demand]"),sessions);
    await page.click("#use-calibration");
    assert.ok(Number(await page.inputValue("[name=demand]")) > Number(sessions));
    await page.fill("[name=cabinets]", "4");
    assert.ok(await page.isHidden("#calibration"));
    assert.deepEqual(errors,[]);
    console.log("Executive OK");
  } finally { await browser.close(); }
})().catch(e=>{console.error(e);process.exitCode=1;});
