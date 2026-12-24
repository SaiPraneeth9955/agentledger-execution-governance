import {readFileSync, mkdirSync,writeFileSync} from "node:fs"
const read = name=>JSON.parse(readFileSync("evidence/"+name+".json","utf8"))
const rows=readFileSync("evidence/heldout-v2.jsonl","utf8").trim().split("\n").map(JSON.parse)
const protocol=read("protocol-v2")
const cases=new Map(protocol.heldout.map(c=>[c.id,c]))
const runs=rows.map(row=>{
  const {report,mode,group,id,ms,success}=row
  const source=cases.get(id)
  if(!report.verified || report.run.order!==id || report.run.mode!==mode)throw Error(id)
  return {...report,group,ms,success,reference:source.expected,
    input:{order:id,delivery:source.order.delivery,paid_cents:source.order.paid_cents},
    policy:protocol.policy}
})
mkdirSync("public",{recursive:true})
const recovery=read("recovery")
if(!recovery.verified||recovery.effects!==1)throw Error("recovery")
runs.push(recovery)
writeFileSync("public/evidence.json",JSON.stringify({runs,summary:read("summary"),benchmark:read("benchmark-v2")}))
