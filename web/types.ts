export type Payload = Record<string, any>
export interface EventRecord {
  id: string; run: string; seq: number; operation: string; agent: string; actor: string
  decision: string|null; time_ns: number; previous: string; digest: string; payload: Payload
}
export interface Span {
  id: string; parent: string|null; name: string; start_ns: number; duration_ns: number
  trace: string; status: string; attributes: Payload
}
export interface Run {
  id:string; order:string; model:string; prompt:string; agent:string; actor:string; tenant:string
  trace:string; state:string; mode:string; tools:number; calls:number; seq:number
  result?:string; receipt?:string; origin?:string; proposal?:Payload
  approval?:{id:string; status:string; reviewer:string; binding:string; expires:number; created:number; version:number}
}
export interface Report {
  run:Run; events:EventRecord[]; spans:Span[]; verified:boolean; anchor:{seq:number;digest:string}|null
  group?:string; ms?:number; success?:boolean; reference?:Payload; input?:Payload; policy?:Payload; fixture?:boolean
}
export interface Evidence { runs:Report[]; summary:Payload; benchmark:Payload }
export interface Session {name:string;role:string;tenant:string;token:string}
export type View = "Runs"|"Trace"|"Topology"|"Governance"|"Audit"|"Evidence"
export const views:View[]=["Runs","Trace","Topology","Governance","Audit","Evidence"]
export const title=(s:string)=>s.replaceAll("_"," ").replace(/^./,c=>c.toUpperCase())
export const short=(s:string)=>s?.slice(0,8) || "—"
export const duration=(ms:number)=>ms>=1000 ? (ms/1000).toFixed(2)+" s" : ms.toFixed(2)+" ms"
export const currency=(cents:number)=>"$"+(cents/100).toFixed(2)
export const elapsed=(r:Report)=>r.ms??(r.events.at(-1)!.time_ns-r.events[0].time_ns)/1e6
export const policies=(r:Report)=>r.events.filter(e=>e.operation==="policy")
export const stateColor=(s:string)=>["blocked","failed","DENY","denied","invalid_attempt","model_error"].includes(s)?"red": ["waiting","retrying","outcome_unknown","REQUIRE_APPROVAL","uncertain","approval_requested"].includes(s)?"amber": ["completed","ALLOW","approved","effect","reconciled"].includes(s)?"green":"blue"
export const formatTime=(ns:number)=>new Date(ns/1e6).toISOString().replace("T"," ").slice(0,-1)+" UTC"
export function linkSpan(report:Report,span:Span) {
  const start=span.start_ns, end=start+span.duration_ns
  const inside=report.events.filter(e=>e.time_ns>=start && e.time_ns<=end)
  if(span.name.startsWith("chat ")){
    const attempt=report.events.find(e=>e.time_ns>=end && ["attempt","invalid_attempt","model_error"].includes(e.operation))
    return attempt?[attempt]:[]
  }
  return inside
}
export const stageOf=(report:Report,s:Span)=>{
  const root=report.spans.find(p=>p.id===s.parent)
  const start=root?.start_ns??s.start_ns
  return report.events.filter(e=>e.time_ns<=start && e.operation==="claimed").at(-1)?.payload.stage
}
