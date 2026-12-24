import {chromium} from "@playwright/test"
import {AxeBuilder} from "@axe-core/playwright"
import {preview} from "vite"
import assert from "node:assert/strict"
import {writeFileSync,mkdirSync} from "node:fs"
const server=await preview({preview:{host:"127.0.0.1",port:4184,strictPort:true}})
const browser=await chromium.launch({channel:process.env.CI?undefined:"chrome"})
const checks=[]
const errors=[]
try{
  for(const [width,height] of [[1920,1080],[1440,900],[1280,720],[1024,768],[390,844]]){
    const context=await browser.newContext({viewport:{width,height},reducedMotion:"reduce"})
    const page=await context.newPage()
    page.on("pageerror",e=>errors.push(e.message))
    const button=name=>page.getByRole("button",{name,exact:true})
    const nav=async name=>{await page.locator("nav").getByRole("button",{name,exact:true}).click()}
    async function verify(view){
      const overflow=await page.evaluate(()=>document.documentElement.scrollWidth>innerWidth)
      const result=await new AxeBuilder({page}).withTags(["wcag2a","wcag2aa","wcag21aa","best-practice"]).analyze()
      const violations=result.violations.map(v=>[v.id,v.nodes.map(n=>n.target)])
      checks.push({width,height,view,overflow,violations})
      if(overflow||violations.length)console.log(width,view,overflow,JSON.stringify(violations).slice(0,300))
    }
    await page.goto("http://127.0.0.1:4184")
    await page.getByText("Refund · O801").waitFor()
    assert.equal(await page.locator(".workspace").evaluate(el=>getComputedStyle(el).animationName),"none")
    await page.keyboard.press("Tab")
    assert.ok(await page.evaluate(()=>document.activeElement.matches(":focus-visible")))
    await verify("Trace")
    if(width===390){
      assert.ok(await page.locator(".chronology").isVisible())
      await button("Waterfall").click()
      assert.ok(await page.locator(".timeline").evaluate(el=>el.scrollWidth>el.clientWidth))
    }
    await button("Zoom in").click()
    await page.getByRole("slider").press("End")
    await button("Collapse all").click()
    assert.equal(await page.locator(".trace-row.model").count(),0)
    await button("Expand all").click()
    await page.locator(".trace-row.tool").last().click()
    await page.getByText("Redacted output").waitFor()
    await nav("Topology")
    await page.locator(".node").first().click()
    await verify("Topology")
    await nav("Governance")
    await button("Open approval record ↗").click()
    await page.getByText("Scripted evaluation · Read only").waitFor()
    assert.equal(await page.locator("dialog button").count(),1)
    await verify("Approval")
    await page.keyboard.press("Escape")
    await nav("Audit")
    await verify("Audit")
    await nav("Runs")
    await page.getByRole("searchbox").fill("O804")
    await page.getByLabel("Status").selectOption("blocked")
    await page.getByLabel("Mode").selectOption("multi")
    assert.equal(await page.locator("button.run-row").count(),1)
    await verify("Runs")
    await page.locator("button.run-row").click()
    await nav("Governance")
    await page.getByText("Action blocked").waitFor()
    await verify("Governance")
    await nav("Evidence")
    await verify("Evidence")
    await context.close()
  }
  mkdirSync("evidence",{recursive:true})
  writeFileSync("evidence/browser.json",JSON.stringify({browser:browser.version(),checks,errors},null,2))
  assert.deepEqual(errors,[])
  assert.ok(checks.every(c=>!c.overflow&&!c.violations.length))
  console.log(checks.length+" browser and axe checks passed")
}finally{
  await browser.close()
  server.httpServer.close()
}
