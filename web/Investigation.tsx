import {useState} from "react"
import {currency,policies,short,formatTime,stateColor,title,type Report,type EventRecord,type Session} from "./types"
import {Drawer,EventDetail,Export,Fields,Json,Status,type Navigate} from "./shared"

type Props={report:Report;nav:Navigate;seq?:number}
export function Topology({report,nav,seq}:Props){
  const events=report.events
  const nodes=events.filter(e=>["claimed","approved","rejected","approval_requested","denied","effect","uncertain","reconciled","retry","model_error","tool_error","cancelled","invalid_attempt","expired","revalidation_failed"].includes(e.operation))
  const [selected,setSelected]=useState(seq??nodes.at(-1)?.seq??1)
  const active=events.find(e=>e.seq===selected)??events[0]
  const claims=events.filter(e=>e.operation==="claimed")
  const decisions=policies(report)
  return <section>
    <div className="panel-head"><h2>Execution path</h2><span className="quiet">{events.filter(e=>e.operation==="handoff").length} handoffs · {claims.length} claims</span></div>
    <div className="map" role="region" aria-label="Recorded workflow" tabIndex={0}>
      {claims.map((claim,index)=>{
        const next=claims[index+1]?.seq??Infinity
        const segment=events.filter(e=>e.seq>=claim.seq&&e.seq<next)
        const attempt=segment.find(e=>e.operation==="attempt")
        const decision=decisions.find(e=>e.seq>=claim.seq&&e.seq<next)
        const child=segment.filter(e=>nodes.includes(e)&&e!==claim)
        return <div className="path" key={claim.id}>
          <button className="node" aria-pressed={selected===claim.seq} onClick={()=>setSelected(claim.seq)}>
            <small>{claim.agent} · #{claim.seq}</small>
            <strong>{title(claim.payload.stage)}</strong>
            <code>{attempt?.payload.arguments.tool??claim.payload.state}</code>
            {decision&&<Status state={decision.decision!}/>}
          </button>
          {child.map(e=><button className={"branch "+stateColor(e.operation)} key={e.id} aria-pressed={e.seq===selected} onClick={()=>setSelected(e.seq)}>
            {title(e.operation)} · #{e.seq}
          </button>)}
          {segment.some(e=>e.operation==="handoff")&&<span className="connector">Handoff</span>}
        </div>
      })}
      {!claims.length&&<button className="node" onClick={()=>setSelected(1)}>Submitted · #{events[0].seq}</button>}
    </div>
    <div className="split">
      <div className="event-list"><h3>Execution history</h3>{events.map(e=><EventButton key={e.id} event={e} selected={e.seq===selected} pick={setSelected}/>)}</div>
      <EventDetail report={report} event={active} nav={nav}/>
    </div>
  </section>
}
function EventButton({event:e,selected,pick}:{event:EventRecord;selected:boolean;pick:(n:number)=>void}){
  return <button className="event" aria-pressed={selected} onClick={()=>pick(e.seq)}>
    <code>{String(e.seq).padStart(2,"0")}</code><span>{title(e.agent)}</span><b className={stateColor(e.decision??e.operation)}>{title(e.operation)}</b>
    <code>{e.decision??e.payload.tool??e.payload.target??e.payload.state}</code>
  </button>
}
export function Governance({report,nav,seq,session,act,busy}:{session?:Session;act:(path:string,body?:object)=>void;busy:boolean}&Props){
  const {run,events}=report
  const last=policies(report).at(-1)
  const [selected,setSelected]=useState(seq??last?.seq??events.at(-1)!.seq)
  const [review,setReview]=useState(false)
  const current=events.find(e=>e.seq===selected)??events[0]
  const rule=current.decision?current:last
  const proposal=rule?.payload.arguments
  const approval=run.approval
  const live=!!session
  const pending=live&&run.state==="waiting"&&approval?.status==="pending"
  const canAct=pending&&session?.role==="reviewer"&&session.name===approval?.reviewer
  const evidence=rule?.payload.evidence??report.input
  const limits=report.policy??rule?.payload
  const denied=run.state==="blocked"
  return <section>
    <div className="incident">
      <div><div className="eyebrow">{run.order} · {short(run.id)} / Policy v{rule?.payload.version??"—"}</div>
      <h2 className={stateColor(run.state)}>{denied?"Action blocked":pending?"Review required":report.fixture?"Recovered after commit":approval?"Approval record":"Policy inspection"}</h2>
      <p>{proposal?.tool} {proposal?.cents>0&&currency(proposal.cents)} {rule&&"· "+title(rule.payload.rule)} {run.receipt&&"· Receipt "+short(run.receipt)}</p></div>
      {approval&&<button className="primary" onClick={()=>setReview(true)}>{pending?"Review request":"Open approval record"} ↗</button>}
    </div>
    <div className="split">
      <div className="event-list"><h3>Event stream · {events.length}</h3>
        {events.map(e=><EventButton key={e.id} event={e} selected={e.seq===selected} pick={setSelected}/>)}
      </div>
      <div>
        {rule&&<div className="detail rule-detail">
          <div className="eyebrow">Policy / Event {rule.seq}</div>
          <h2>{title(rule.payload.rule)}</h2><Status state={rule.decision!}/>
          <Fields data={{tool:proposal.tool,order:proposal.order,amount:currency(proposal.cents),delivery:evidence?.delivery,paid:evidence?.paid_cents&&currency(evidence.paid_cents),threshold:limits?.threshold!=null?currency(limits.threshold):"—",limit:limits?.limit!=null?currency(limits.limit):"—"}}/>
        </div>}
        <EventDetail event={current} report={report} nav={nav}/>
      </div>
    </div>
    {review&&approval&&<Drawer label={pending?"Review proposed action":"Historical approval"} close={()=>setReview(false)}>
      <div className="eyebrow">{pending?"Local request":report.fixture?"Deterministic fixture · Read only":live?"Local record · Read only":"Scripted evaluation · Read only"}</div>
      <h2>Refund {currency(run.proposal!.cents)} · {run.order}</h2>
      <Status state={approval.status}/>
      <Fields data={{workspace:run.tenant,agent:run.agent,tool:"refund v"+last?.payload.tool_version,policy:"threshold v"+approval.version,reviewer:approval.reviewer,expires:formatTime(approval.expires*1e9),binding:approval.binding}}/>
      <h3>Canonical arguments</h3><Json value={run.proposal}/>
      <h3>Authorization evidence</h3>
      <Fields data={{delivery:evidence?.delivery,paid:evidence?.paid_cents&&currency(evidence.paid_cents),threshold:currency(limits?.threshold),limit:currency(limits?.limit)}}/>
      <p>{pending?"Only the assigned reviewer can decide. The gateway checks the binding again before execution.":live?"Recorded decision. This request is closed.":"A scripted reviewer evaluated the reference outcome. This record cannot authorize a new action."}</p>
      {canAct&&<div className="actions">{[false,true].map(approve=><button key={String(approve)} disabled={busy||Date.now()>=approval.expires*1000} className={approve?"primary":""} onClick={()=>act("/approvals/"+approval.id,{approve})}>{approve?"Approve refund":"Reject"}</button>)}</div>}
    </Drawer>}
  </section>
}
export function Audit({report,nav,seq}:Props){
  const [selected,setSelected]=useState(seq??report.events.at(-1)!.seq)
  const current=report.events.find(e=>e.seq===selected)??report.events[0]
  return <section>
    <div className="panel-head"><h2>Audit ledger</h2><Status state={report.verified?"verified":"failed"}/><span className="quiet">{report.events.length} events · SHA-256</span><div className="tools"><Export report={report}/></div></div>
    <div className="anchor"><span>Trusted checkpoint · #{report.anchor?.seq??"—"}</span><code>{report.anchor?.digest}</code></div>
    <div className="split">
      <div className="event-list">{report.events.map(e=><EventButton key={e.id} event={e} selected={e.seq===selected} pick={setSelected}/>)}</div>
      <EventDetail event={current} report={report} nav={nav}/>
    </div>
  </section>
}
