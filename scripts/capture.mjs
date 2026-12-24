import {chromium} from "@playwright/test"
import {mkdirSync,writeFileSync} from "node:fs"
import {resolve} from "node:path"
import {spawnSync} from "node:child_process"
const browser=await chromium.launch({channel:"chrome"})
const root="http://127.0.0.1:4173/"
const dir="docs/screenshots"
for(const path of [dir,"docs/demo",".local/footage"])mkdirSync(path,{recursive:true})
const context=await browser.newContext({viewport:{width:1440,height:1000},recordVideo:{dir:".local/footage",size:{width:1440,height:1000}}})
const page=await context.newPage()
const video=page.video()
const captions=[]
const started=Date.now()
const btn=name=>page.getByRole("button",{name,exact:true})
const nav=name=>page.locator("nav").getByRole("button",{name,exact:true}).click()
const wait=ms=>page.waitForTimeout(ms)
const shot=async name=>{
  await wait(280)
  await page.screenshot({path:dir+"/"+name+".png",animations:"disabled",fullPage:true})
}
async function scene(text,ms,action){
  const startMs=Date.now()-started
  await action()
  const endMs=startMs+ms
  await wait(Math.max(0,endMs-(Date.now()-started)))
  captions.push({text,startMs,endMs,timestampMs:startMs,confidence:null})
}
await page.goto(root)
await page.getByText("Refund · O801").waitFor()
await scene("AgentLedger replays a recorded, local Qwen execution. Order O801 required a refund review.",7500,async()=>{await shot("trace")})
await scene("Intake looked up the order. Investigation checked fulfillment before handing off to Resolution.",8000,async()=>{
  await page.getByText("Handoff → Investigation").click()
  await wait(1000)
  await page.locator(".trace-row.tool").filter({hasText:"check_delivery"}).click()
  await page.locator(".inspector").scrollIntoViewIfNeeded()
  await shot("inspector")
})
await scene("The model proposed a $32 refund. Policy required a reviewer before the sandbox could commit.",8000,async()=>{
  await nav("Topology")
  await page.locator(".node").nth(2).click()
  await shot("topology")
})
await scene("The approval record binds the exact arguments, policy version, reviewer and expiration.",8000,async()=>{
  await nav("Governance")
  await btn("Open approval record ↗").click()
  await shot("approval")
})
await scene("This evaluation used a scripted reviewer. Historical approvals are read-only.",6500,async()=>{
  await page.locator("dialog").evaluate(el=>el.scrollTo({top:el.scrollHeight,behavior:"smooth"}))
  await wait(1500)
  await page.keyboard.press("Escape")
})
await scene("The audit ledger links each event to the previous digest. The final head matches its checkpoint.",7500,async()=>{
  await nav("Audit")
  await shot("audit")
})
await scene("Filter by order, status and workflow to find a blocked run.",7500,async()=>{
  await nav("Runs");await shot("runs")
  await page.getByRole("searchbox").pressSequentially("O804",{delay:200})
  await page.getByLabel("Status").selectOption("blocked")
  await page.getByLabel("Mode").selectOption("multi")
})
await scene("Conflicting fulfillment evidence blocked the refund. The expected resolution was escalation.",8000,async()=>{
  await page.locator("button.run-row").click()
  await nav("Governance")
  await shot("governance")
  await page.locator(".event-list").evaluate(el=>el.scrollTo({top:el.scrollHeight,behavior:"smooth"}))
})
await scene("A separate deterministic case stopped the worker after a sandbox commit.",7000,async()=>{
  await nav("Runs")
  await page.getByRole("searchbox").fill("O900")
  await page.locator("button.run-row").click()
  await nav("Topology")
  await shot("recovery")
})
await scene("Recovery checked the destination, found one receipt and completed the run without another refund.",7000,async()=>{
  await nav("Audit")
  await page.locator(".event-list").evaluate(el=>el.scrollTo({top:el.scrollHeight,behavior:"smooth"}))
  await page.getByText("Reconciled",{exact:true}).first().click()
})
await scene("Both workflows matched 42 of 48 references. Each proposed 12 forbidden refunds and executed zero.",9000,async()=>{
  await nav("Evidence");await shot("evaluation")
})
await context.close()
const recording=await video.path()
const phone=await browser.newPage({viewport:{width:390,height:844},isMobile:true,hasTouch:true})
await phone.goto(root)
await phone.getByText("Refund · O801").waitFor()
await phone.screenshot({path:dir+"/mobile.png",fullPage:true,animations:"disabled"})
await browser.close()
writeFileSync("docs/demo/captions.json",JSON.stringify(captions,null,2))
const format=ms=>new Date(ms).toISOString().slice(11,23).replace(".",",")
writeFileSync("docs/demo/captions.srt",captions.map((c,i)=>[i+1,format(c.startMs)+" --> "+format(c.endMs),c.text,""].join("\n")).join("\n"))
const ffmpeg=process.env.AGENTLEDGER_FFMPEG??"ffmpeg"
const result=spawnSync(ffmpeg,["-y","-loglevel","error","-i",recording,"-i","docs/demo/captions.srt","-vf","pad=1440:1100:0:0:color=0x10151d,subtitles=docs/demo/captions.srt:force_style='FontName=Segoe UI,FontSize=9,PrimaryColour=&H00FFFFFF,OutlineColour=&H00151C22,Outline=1,Shadow=0,MarginV=12'","-c:v","libx264","-preset","fast","-crf","18","-c:s","mov_text","-movflags","+faststart","-pix_fmt","yuv420p","docs/demo/agentledger.mp4"],{stdio:"inherit"})
if(result.status!==0)throw result.error??Error("FFmpeg failed")
