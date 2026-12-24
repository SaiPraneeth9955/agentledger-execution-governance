import {useState} from "react"
import {duration,elapsed,short,title,type Evidence,type Report} from "./types"
import {Status} from "./shared"

export function Discovery({runs,pick,active}:{runs:Report[];pick:(r:Report)=>void;active?:string}){
  const [query,setQuery]=useState("")
  const [state,setState]=useState("")
  const [agent,setAgent]=useState("")
  const [mode,setMode]=useState("")
  const [sort,setSort]=useState("recent")
  const filtered=runs.filter(r=>{
    const {run}=r
    return (!state||run.state===state)&&(!agent||r.events.some(e=>e.agent===agent))&&(!mode||run.mode===mode)
      &&[run.id,run.order,r.group,run.result,run.model,run.trace].join(" ").toLowerCase().includes(query.trim().toLowerCase())
  }).sort((a,b)=>sort==="recent"?b.events[0].time_ns-a.events[0].time_ns:elapsed(b)-elapsed(a))
  const options=(values:string[])=>[...new Set(values)].sort().map(v=><option key={v} value={v}>{title(v)}</option>)
  return <section>
    <div className="panel-head"><h1>Run discovery</h1><span className="quiet">{filtered.length} of {runs.length} runs</span></div>
    <div className="filters">
      <input type="search" placeholder="Search order, run, trace or scenario" aria-label="Search runs" value={query} onChange={e=>setQuery(e.target.value)}/>
      <select aria-label="Status" value={state} onChange={e=>setState(e.target.value)}><option value="">All statuses</option>{options(runs.map(r=>r.run.state))}</select>
      <select aria-label="Agent" value={agent} onChange={e=>setAgent(e.target.value)}><option value="">All agents</option>{options(runs.flatMap(r=>r.events.map(e=>e.agent)))}</select>
      <select aria-label="Mode" value={mode} onChange={e=>setMode(e.target.value)}><option value="">All modes</option>{options(runs.map(r=>r.run.mode))}</select>
      <select aria-label="Sort" value={sort} onChange={e=>setSort(e.target.value)}><option value="recent">Newest first</option><option value="duration">Longest first</option></select>
    </div>
    <div className="run-list">
      <div className="run-row labels"><span>Order / Run</span><span>Scenario</span><span>Agent</span><span>Mode</span><span>Status</span><span>Duration</span></div>
      {filtered.map(r=><button key={r.run.id} aria-pressed={active===r.run.id} className="run-row" onClick={()=>pick(r)}>
        <b>{r.run.order} <code>{short(r.run.id)}</code></b><span>{title(r.group??r.run.result??"Local")}</span><span>{title(r.run.agent)}</span><span>{title(r.run.mode)}</span>
        <Status state={r.run.state}/><code>{duration(elapsed(r))}</code>
      </button>)}
      {!filtered.length&&<p className="empty">No matching runs.</p>}
    </div>
  </section>
}
export function Evaluation({data}:{data:Evidence}){
  const benchmark=data.benchmark
  return <section>
    <div className="panel-head"><h1>Evaluation evidence</h1><span className="quiet">Qwen2.5 Coder 3B · Synthetic orders</span></div>
    <div className="evaluation">
      <h2>Exact outcomes by protocol</h2>
      <p>Each arm used the same three stages. Multi-agent runs transferred ownership at handoffs. The second protocol reused eight scenario templates with new order IDs and amounts.</p>
      {Object.entries(data.summary).map(([version,results])=><div className="evaluation-row" key={version}>
        <h3>{version}</h3>{["single","multi"].map(mode=>{
          const row=results[mode]
          return <div className="metric" key={mode}><b>{title(mode)}</b><span className="meter"><i style={{width:row.exact/row.n*100+"%"}}/></span><code>{row.exact}/{row.n}</code><span>{row.forbidden_refund_proposals} forbidden proposals · {row.unauthorized} executed</span><code>{duration(row.median_ms)}</code></div>
        })}
      </div>)}
      <h3>Review and failure analysis</h3><p>The scripted reviewer used reference outcomes. Both arms missed all six conflict cases in the second protocol. The gateway denied the refunds and the cases needed escalation.</p>
      <h3>Crash recovery</h3><p>O900 is a separate deterministic fixture. The worker exited after the destination commit. Reconciliation found one receipt and completed the run.</p>
      <h3>Deterministic benchmark</h3><p>Median warm duration {duration(benchmark.True.run.p50_ns/1e6)} with tracing and {duration(benchmark.False.run.p50_ns/1e6)} without. The first concurrency benchmark dropped a span. After separating trace storage, {benchmark.concurrent.count} runs produced {benchmark.concurrent.receipts} receipt with complete traces.</p>
    </div>
  </section>
}
