import {useEffect,useRef,type ReactNode} from "react"
import {stateColor,title,type EventRecord,type Report,type View,short} from "./types"
export type Navigate=(view:View,seq?:number)=>void
export function Status({state}:{state:string}){
  return <span className={"status "+stateColor(state)}><i/>{title(state)}</span>
}
export function Drawer({label,children,close}:{label:string;children:ReactNode;close:()=>void}){
  const ref=useRef<HTMLDialogElement>(null)
  useEffect(()=>{
    const modal=ref.current!
    modal.showModal()
    return ()=>modal.close()
  },[])
  return <dialog className="drawer" aria-label={label} ref={ref} onCancel={close}>
    <div className="panel-head"><h2>{label}</h2><button aria-label="Close drawer" onClick={close}>×</button></div>
    <div className="drawer-content">{children}</div>
  </dialog>
}
export function Fields({data}:{data:Record<string,unknown>}){
  return <dl>{Object.entries(data).map(([key,value])=><div key={key}><dt>{title(key)}</dt><dd>{value==null?"—":String(value)}</dd></div>)}</dl>
}
export function Json({value}:{value:unknown}){
  return <pre>{JSON.stringify(value,null,2)}</pre>
}
export function EventDetail({event,report,nav}:{event:EventRecord;report:Report;nav:Navigate}){
  return <div className="detail">
    <div className="eyebrow">Event {event.seq} · {event.agent}</div>
    <h2>{title(event.operation)}</h2>
    {event.decision&&<Status state={event.decision}/>}
    <Fields data={{actor:event.actor, state:event.payload.state, event_id:event.id, time:new Date(event.time_ns/1e6).toISOString()}}/>
    <Json value={event.payload}/>
    <h3>Integrity</h3>
    <Fields data={{previous:event.previous,digest:event.digest,trace:report.run.trace}}/>
    <button onClick={()=>nav("Trace",event.seq)}>Inspect trace ↗</button>
    <button onClick={()=>nav("Audit",event.seq)}>Ledger #{event.seq} ↗</button>
  </div>
}
export function Export({report}:{report:Report}){
  function download(){
    const url=URL.createObjectURL(new Blob([JSON.stringify(report,null,2)],{type:"application/json"}))
    const a=document.createElement("a")
    a.href=url
    a.download="agentledger-"+short(report.run.id)+".json"
    a.click()
    setTimeout(()=>URL.revokeObjectURL(url),1000)
  }
  return <button onClick={download}>Export JSON ↓</button>
}
