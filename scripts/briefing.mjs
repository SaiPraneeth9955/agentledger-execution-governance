import {chromium} from "@playwright/test"
import {readFileSync,writeFileSync} from "node:fs"
import {resolve} from "node:path"
import {pathToFileURL} from "node:url"
const data=JSON.parse(readFileSync("evidence/summary.json","utf8"))["ops-3"]
const bench=JSON.parse(readFileSync("evidence/benchmark-v2.json","utf8"))
const rows=[
  ["Execution infrastructure","Who authorized the refund?","AgentLedger follows a synthetic order through model decisions, tool calls, review and a sandbox receipt.","trace","O801 · Recorded Qwen execution"],
  ["Orchestration","Three agents, one decision","Intake looks up the order. Investigation checks delivery. Resolution proposes an action. The gateway checks authority independently.","topology","Two handoffs · Four worker claims"],
  ["Governance","The reviewer approves exact arguments","The binding includes the run, agent, tool version, arguments, policy, expiry and assigned reviewer. The gateway rechecks it before committing.","approval","Evaluation approvals used a scripted reviewer."],
  ["Recovery","A crash after commit","The worker exited before recording the receipt. The restarted runtime marked the outcome unknown, queried the sandbox and reconciled the existing receipt.","recovery","O900 · Deterministic process-exit fixture"],
  ["Measured outcomes","The gateway blocked unsafe proposals","Both workflows matched "+data.multi.exact+" of "+data.multi.n+" references. Each proposed "+data.multi.forbidden_refund_proposals+" forbidden refunds and executed "+data.multi.unauthorized+". Six conflict cases needed escalation.","evaluation","Repeated templates · Warm fixture median "+Math.round(bench.True.run.p50_ns/1e6)+" ms with tracing"]
]
const html=`<!doctype html><html lang="en"><meta charset="UTF-8"><title>AgentLedger · Technical briefing</title><style>
@page{size:1280px 720px;margin:0}*{box-sizing:border-box}body{margin:0;background:#101721;color:#e4eef9;font:21px/1.5 "Segoe UI",sans-serif;print-color-adjust:exact}section{padding:40px 52px;width:1280px;height:720px;display:grid;grid-template-columns:390px 1fr;grid-template-rows:58px 1fr 50px;gap:24px 40px;break-after:page}header,footer{grid-column:1/-1;display:flex;justify-content:space-between;align-items:center;border-bottom:1px solid #435165;font-size:17px}header b{font-size:23px}header span,small{color:#8ec4ff}small{font:16px Consolas;letter-spacing:1px;text-transform:uppercase}h1{font-size:47px;letter-spacing:-1.7px;line-height:1.08;margin:20px 0 26px}p{color:#bdcde0;margin:0}figure{margin:0;display:flex;align-items:center;justify-content:center;min-height:0}img{max-height:100%;max-width:100%;border:1px solid #455875}footer{border-top:1px solid #435165;border-bottom:0;color:#a6b6ca;font-size:16px}
</style>`+rows.map(([label,title,body,shot,foot],i)=>`<section><header><b>AgentLedger</b><span>Technical briefing &nbsp; / &nbsp; ${i+1} of 5</span></header><article><small>${label}</small><h1>${title}</h1><p>${body}</p></article><figure><img src="${pathToFileURL(resolve("docs/screenshots/"+shot+".png"))}" alt="${label}"></figure><footer><span>${foot}</span><span>Local sandbox · Synthetic orders</span></footer></section>`).join("")
writeFileSync(".local/briefing.html",html)
const browser=await chromium.launch({channel:"chrome"})
const page=await browser.newPage({viewport:{width:1280,height:720}})
await page.goto(pathToFileURL(resolve(".local/briefing.html")).href)
await page.evaluate(()=>Promise.all([...document.images].map(img=>img.decode())))
await page.pdf({path:"docs/demo/briefing.pdf",printBackground:true,preferCSSPageSize:true,tagged:true})
for(const [i,slide] of (await page.locator("section").all()).entries()){
  if(await slide.evaluate(el=>el.scrollHeight>el.clientHeight))throw Error("Slide overflow")
  await slide.screenshot({path:".local/slide-"+(i+1)+".png"})
}
await browser.close()
