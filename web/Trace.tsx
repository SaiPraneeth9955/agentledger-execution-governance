import {useEffect,useMemo,useState} from "react"
import {duration,linkSpan,stageOf,title,short,stateColor,type Span,type Report,type EventRecord} from "./types"
import {Fields,Json,Status,type Navigate} from "./shared"

type Item={id:string;label:string;start:number;ms:number;kind:string;span?:Span;event?:EventRecord;parent?:string|null}
function timeline(report:Report){
  const zero=Math.min(report.events[0].time_ns,...report.spans.map(s=>s.start_ns))
  const items:Item[]=report.spans.map(s=>{
    const kind=s.name.startsWith("chat")?"model":s.name.startsWith("invoke_agent")?"agent":s.name.startsWith("execute_tool")?"tool":s.name.startsWith("policy")?"policy":"run"
    const stage=stageOf(report,s)
    const resumed=kind==="agent"&&report.events.some(e=>e.operation==="approved"&&e.time_ns<s.start_ns)
    const label=kind==="agent"?title(s.name.split(" ")[1])+(stage&&report.run.mode==="single"?" · "+stage:"")+(resumed?" · resumed":""):kind==="run"?"Run submission":s.name.replace("execute_tool ","").replace("chat ","Chat · ")
    return {id:s.id,label,start:(s.start_ns-zero)/1e6,ms:s.duration_ns/1e6,kind,span:s,parent:s.parent}
  })
  for(const e of report.events){
    if(!["handoff","approval_requested","approved","rejected","expired","retry","model_error","invalid_attempt","denied","uncertain","reconciled","tool_error","lease_expired","revalidation_failed","cancelled","tool_timeout"].includes(e.operation))continue
    const label=e.operation==="handoff"?"Handoff → "+title(e.payload.target):title(e.operation)
    const wait=e.payload.wait_ms??0
    const requested=wait?report.events.find(x=>x.operation==="approval_requested"):undefined
    const start=((requested?.time_ns??e.time_ns)-zero)/1e6
    items.push({id:e.id,label:wait?label+" · review wait":label,start,ms:wait,kind:e.operation==="handoff"?"handoff":stateColor(e.operation),event:e})
  }
  return items.sort((a,b)=>a.start-b.start||(a.event?.seq??0)-(b.event?.seq??0)||b.ms-a.ms)
}
export function Trace({report,nav,seq}:{report:Report;nav:Navigate;seq?:number}){
  const items=useMemo(()=>timeline(report),[report])
  const [folded,setFolded]=useState<string[]>([])
  const [zoom,setZoom]=useState(1)
  const [offset,setOffset]=useState(0)
  const [picked,setPicked]=useState("")
  const [chronology,setChronology]=useState(()=>window.matchMedia("(max-width:720px)").matches)
  const [detail,setDetail]=useState(false)
  const total=Math.max(1,...items.map(i=>i.start+i.ms))
  const current=items.find(i=>i.id===picked)??items.find(i=>i.event?.operation==="denied")??items.find(i=>i.span?.name==="execute_tool refund")??items.at(-1)
  useEffect(()=>{
    if(!seq)return
    const target=items.find(i=>i.event?.seq===seq)??items.find(i=>i.span && linkSpan(report,i.span).some(e=>e.seq===seq))
    if(target){setPicked(target.id);setDetail(true)}
  },[seq,report,items])
  const width=total/zoom
  const start=(total-width)*offset
  const rows=items.filter(i=>!i.parent||!folded.includes(i.parent))
  function select(i:Item){
    setPicked(i.id)
    setDetail(true)
    if(i.start<start||i.start>start+width)setOffset(Math.max(0,Math.min(1,(i.start-width/2)/(total-width))))
  }
  return <section className="trace-area">
    <div className="panel-head"><h2>Execution trace</h2><span className="quiet">{report.spans.length} spans · {report.events.length} events</span>
      <div className="tools"><button aria-pressed={chronology} onClick={()=>setChronology(!chronology)}>{chronology?"Waterfall":"Chronology"}</button>
      <button onClick={()=>setFolded(folded.length?[]:items.filter(i=>i.kind==="agent").map(i=>i.id))}>{folded.length?"Expand all":"Collapse all"}</button>
      {!chronology&&<><button aria-label="Zoom out" disabled={zoom===1} onClick={()=>setZoom(zoom/2)}>−</button><button onClick={()=>{setZoom(1);setOffset(0)}}>{zoom}×</button><button aria-label="Zoom in" disabled={zoom===16} onClick={()=>setZoom(zoom*2)}>+</button></>}</div>
    </div>
    {!chronology&&<div className="legend"><span className="blue">■ Agent</span><span className="model">■ Model</span><span className="green">■ Tool</span><span className="amber">■ Policy</span><span className="quiet">◆ Event</span>
      {zoom>1&&<label>Window <input type="range" min="0" max="1000" aria-label="Timeline position" value={Math.round(offset*1000)} onChange={e=>setOffset(Number(e.target.value)/1000)}/></label>}
    </div>}
    <div className={chronology?"chronology":"timeline"} tabIndex={0} role="region" aria-label="Trace rows">
      {!chronology&&<div className="scale"><span>Operation</span><div>{[0,1,2,3,4].map(n=><span key={n}>{duration(start+width*n/4)}</span>)}</div><span>Duration</span></div>}
      {rows.map(i=>{
        const expandable=i.kind==="agent"
        const left=(i.start-start)*100/width
        const size=i.ms*100/width
        const color=i.kind==="model"?"model":i.kind==="tool"?"green":i.kind==="policy"?"amber":i.kind==="agent"?"blue":i.kind
        const visible=left<=100 && left+size>=0
        return <div key={i.id} className={"trace-row "+i.kind+(current?.id===i.id?" selected":"")}>
          {expandable&&<button className="fold" aria-expanded={!folded.includes(i.id)} aria-label={"Toggle "+i.label} onClick={()=>setFolded(folded.includes(i.id)?folded.filter(x=>x!==i.id):[...folded,i.id])}>{folded.includes(i.id)?"›":"⌄"}</button>}
          <button className="trace-select" aria-pressed={current?.id===i.id} onClick={()=>select(i)}>
            <span className="operation"><b className={color}>{i.event?"◆":"■"}</b>{i.label}</span>
            {chronology?<code>{duration(i.start)}</code>:<span className="track">{visible&&<i className={color} style={{left:Math.max(0,left)+"%",width:Math.max(0,Math.min(100,left+size)-Math.max(0,left))+"%"}}/>}</span>}
            <code>{i.ms?duration(i.ms):"#"+i.event?.seq}</code>
          </button>
        </div>
      })}
    </div>
    {current&&<div className={"inspector "+(detail?"open":"")}>
      <div className="panel-head"><h2>{current.label}</h2><span className="quiet">{current.span?"Span "+short(current.id):"Event "+current.event?.seq}</span>
        {report.run.approval&&<button onClick={()=>nav("Governance")}>Approval ↗</button>}
        {report.run.receipt&&<button onClick={()=>nav("Audit",report.events.at(-1)?.seq)}>Receipt {short(report.run.receipt)} ↗</button>}
        {report.run.state==="blocked"&&<button onClick={()=>nav("Governance")}>Inspect denial ↗</button>}
        <button className="tools" onClick={()=>setDetail(!detail)}>{detail?"Hide details":"Inspect"}</button>
      </div>
      {detail&&<Inspector report={report} item={current} nav={nav}/>}
    </div>}
  </section>
}
function Inspector({report,item,nav}:{report:Report;item:Item;nav:Navigate}){
  const s=item.span
  const events=s?linkSpan(report,s):[item.event!]
  const stage=s&&stageOf(report,s)
  const action=events.find(e=>e.payload.arguments)
  const policy=events.find(e=>e.decision)
  const result=events.find(e=>["effect","tool","reconciled"].includes(e.operation))
  const related=report.events.filter(e=>e.operation==="attempt"&&e.time_ns<=(s?.start_ns??0) && e.payload.arguments.tool===s?.name.replace("execute_tool ","")).at(-1)
  const args=action?.payload.arguments??related?.payload.arguments
  return <div className="inspect-grid">
    <div><h3>Timing and correlation</h3><Fields data={{offset:duration(item.start),duration:item.ms?duration(item.ms):"Instant",span:s?.id,parent:s?.parent,trace:report.run.trace}}/></div>
    <div><h3>Recorded input</h3><Json value={item.kind==="model"?{order:report.run.order,stage,model:report.run.model,prompt:report.run.prompt,...(stage==="resolution"?report.input??{}:{})}:args??item.event?.payload??{order:report.run.order,stage}}/>
      {s&&item.kind==="model"&&<Fields data={{input_tokens:s.attributes["gen_ai.usage.input_tokens"],output_tokens:s.attributes["gen_ai.usage.output_tokens"]}}/>}
    </div>
    <div><h3>Redacted output</h3>{policy&&<Status state={policy.decision!}/>}<Json value={result?.payload??action?.payload??item.event?.payload??{events:events.length}}/>
      {events.map(e=><button key={e.id} onClick={()=>nav(e.decision?"Governance":"Audit",e.seq)}>#{e.seq} {title(e.operation)} ↗</button>)}
    </div>
  </div>
}
