import {useEffect,useState} from "react"
import {createRoot} from "react-dom/client"
import {Trace} from "./Trace"
import {Audit,Governance,Topology} from "./Investigation"
import {Discovery,Evaluation} from "./Discovery"
import {Drawer,Status,type Navigate} from "./shared"
import {duration,elapsed,short,title,views,type Evidence,type Report,type Session,type View} from "./types"
import "./style.css"

const loopback=location.hostname==="127.0.0.1"&&location.port==="8090"
const getUrl=()=>new URLSearchParams(location.hash.slice(1))
async function api(token:string,path:string,body?:object,signal?:AbortSignal){
  const response=await fetch(path,{headers:{Authorization:"Bearer "+token,"Content-Type":"application/json"},method:body?"POST":"GET",body:body&&JSON.stringify(body),signal,cache:"no-store"})
  if(!response.ok)throw Error("Local request failed · HTTP "+response.status)
  return response.json()
}

function App(){
  const [data,setData]=useState<Evidence>()
  const [session,setSession]=useState<Session>()
  const [local,setLocal]=useState<Report[]>([])
  const [view,setView]=useState<View>("Trace")
  const [id,setId]=useState("")
  const [seq,setSeq]=useState<number>()
  const [drawer,setDrawer]=useState<"connect"|"submit"|"compare">()
  const [comparison,setComparison]=useState<Report>()
  const [busy,setBusy]=useState(false)
  const [message,setMessage]=useState("")
  const runs=session?local:data?.runs??[]
  const report=runs.find(r=>r.run.id===id)
  const active=report?.run
  const [error,setError]=useState("")
  useEffect(()=>{
    fetch("./evidence.json").then(r=>r.json()).then((bundle:Evidence)=>{
      setData(bundle)
      const params=getUrl()
      const target=bundle.runs.find(r=>r.run.id===params.get("run"))??bundle.runs.find(r=>r.run.order==="O801"&&r.run.mode==="multi")!
      setId(target.run.id)
      const requested=params.get("view") as View
      if(views.includes(requested))setView(requested)
    }).catch(()=>setError("Saved evidence could not be loaded."))
  },[])
  useEffect(()=>{
    if(!session||!id)return
    const controller=new AbortController()
    const refresh=async()=>{
      const updated:Report=await api(session.token,"/runs/"+id,undefined,controller.signal)
      setLocal(old=>old.map(r=>r.run.id===id&&r.events.length<=updated.events.length?updated:r))
      return updated.run.state
    }
    async function subscribe(){
      while(!controller.signal.aborted){
        const res=await fetch("/runs/"+id+"/events",{headers:{Authorization:"Bearer "+session!.token},signal:controller.signal})
        if(!res.ok||!res.body)throw Error("Local stream unavailable.")
        const reader=res.body.getReader()
        let text=""
        const decoder=new TextDecoder()
        for(;;){
          const {done,value}=await reader.read()
          if(done)break
          text+=decoder.decode(value,{stream:true})
          if(text.includes("\n\n")){
            text=text.slice(text.lastIndexOf("\n\n")+2)
            await refresh()
          }
        }
          const state=await refresh()
          if(["completed","failed","blocked","cancelled"].includes(state))return
      }
    }
    subscribe().catch(e=>{if(!controller.signal.aborted)setError(e.message)})
    return ()=>controller.abort()
  },[id,session])
  const nav:Navigate=(next,n)=>{
    setView(next);setSeq(n);setError("");setMessage("")
    if(!session&&id)history.replaceState(null,"","#view="+next+"&run="+id)
    window.scrollTo(0,0)
  }
  function pick(r:Report){
    setId(r.run.id);setView("Trace");setSeq(undefined)
    if(!session)history.replaceState(null,"","#view=Trace&run="+r.run.id)
    window.scrollTo(0,0)
  }
  async function loadLocal(s:Session){
    const list=await api(s.token,"/runs")
    const results=await Promise.all(list.map((r:{id:string})=>api(s.token,"/runs/"+r.id)))
    setLocal(results)
    setId(results[0]?.run.id??"")
    setView("Runs");setDrawer(undefined);setSession(s)
  }
  async function connect(token:string){
    try{
      const who=await api(token,"/session")
      await loadLocal({...who,token});setError("")
    }catch(e){setError(String(e))}
  }
  async function act(path:string,body:object={}){
    if(!session||busy)return
    setBusy(true);setError("")
    try{
      const result=await api(session.token,"/runs/"+id+path,body)
      if(path==="/sandbox"){setComparison(result.replay);setDrawer("compare")}
      else{
        const updated=await api(session.token,"/runs/"+id)
        setLocal(old=>old.map(r=>r.run.id===id?updated:r))
        setMessage(title(result.status??result.state??result.action))
      }
    }catch(e){setError(String(e))}finally{setBusy(false)}
  }
  async function submit(form:FormData){
    if(!session)return
    setBusy(true)
    try{
      const result=await api(session.token,"/runs",Object.fromEntries(form))
      const r=await api(session.token,"/runs/"+result.id)
      setLocal(old=>[r,...old]);setDrawer(undefined);pick(r)
    }catch(e){setError(String(e))}finally{setBusy(false)}
  }
  const canOperate=session?.role==="operator"
  return <>
    <header>
      <div className="brand"><i/>AgentLedger</div>
      <nav aria-label="Workspaces">{views.map(v=><button key={v} aria-current={view===v?"page":undefined} onClick={()=>nav(v)}>{v}</button>)}</nav>
      <div className="source">
        <span>{session?session.name+" · "+session.role:"Saved evidence"}</span>
        {loopback&&<button onClick={()=>session?location.reload():setDrawer("connect")}>{session?"Disconnect":"Local runtime"}</button>}
      </div>
    </header>
    <main>
      <div role="status" className="feedback">{error||message}</div>
      {!data&&!error&&<p>Loading evidence…</p>}
      {data&&<>
        {view==="Runs"&&<>{canOperate&&<button className="primary submit" onClick={()=>setDrawer("submit")}>New run +</button>}<Discovery runs={runs} active={id} pick={pick}/></>}
        {view==="Evidence"&&<Evaluation data={data}/>}
        {view!=="Runs"&&view!=="Evidence"&&report&&active&&<>
          <div className="run-head">
            <div><button className="run-link" onClick={()=>nav("Runs")}>Runs &nbsp; / &nbsp; {short(id)} &nbsp; ▾</button>
            <h1>{report.group==="review"?"Refund":title(report.group??active.result??"Execution")} · {active.order}</h1></div>
            <Status state={active.state}/>
            <div className="meta"><span>{title(active.mode)} · {report.fixture?"Deterministic fixture":active.model+" · "+active.prompt}</span><code>{duration(elapsed(report))}</code></div>
          </div>
          {canOperate&&<div className="actions">
            {["queued","retrying"].includes(active.state)&&<button className="primary" disabled={busy} onClick={()=>act("/execute")}>Execute</button>}
            {["queued","retrying","running"].includes(active.state)&&<button onClick={()=>act("/control/pause")}>Pause</button>}
            {active.state==="paused"&&<button onClick={()=>act("/control/resume")}>Resume</button>}
            {["queued","running","retrying","paused","waiting"].includes(active.state)&&<button onClick={()=>act("/control/cancel")}>Cancel</button>}
            {["running","committing","outcome_unknown"].includes(active.state)&&<button onClick={()=>act("/recover")}>Reconcile</button>}
            <button disabled={busy} onClick={()=>act("/sandbox")}>Isolated re-execution</button>
          </div>}
          <div key={active.id+view+seq} className="workspace">
            {view==="Trace"&&<Trace report={report} nav={nav} seq={seq}/>}
            {view==="Topology"&&<Topology report={report} nav={nav} seq={seq}/>}
            {view==="Governance"&&<Governance report={report} nav={nav} seq={seq} session={session} act={act} busy={busy}/>}
            {view==="Audit"&&<Audit report={report} nav={nav} seq={seq}/>}
          </div>
        </>}
        {!report&&view!=="Runs"&&view!=="Evidence"&&<p>Select a run in <button onClick={()=>nav("Runs")}>Runs</button></p>}
      </>}
    </main>
    <footer><span>{session?"Local runtime · "+session.tenant:"Read only · "+(report?.fixture?"Deterministic fixture":"Scripted evaluation")}</span>{active&&<code>Trace {active.trace}</code>}</footer>
    {drawer==="connect"&&<Drawer label="Connect to local runtime" close={()=>setDrawer(undefined)}>
      <form onSubmit={e=>{e.preventDefault();connect(String(new FormData(e.currentTarget).get("token")))}}>
        <label>Local bearer token<input type="password" name="token" autoComplete="off" required/></label>
        <button className="primary">Connect</button>
      </form>{error&&<p role="alert">{error}</p>}
    </Drawer>}
    {drawer==="submit"&&<Drawer label="New sandbox run" close={()=>setDrawer(undefined)}>
      <form onSubmit={e=>{e.preventDefault();submit(new FormData(e.currentTarget))}}>
        <label>Order<input name="order" defaultValue="O1" required/></label>
        <label>Customer<input name="customer" defaultValue="buyer" required/></label>
        <label>Request<textarea name="text" maxLength={400} defaultValue="Please refund my lost parcel" required/></label>
        <label>Workflow<select name="mode"><option value="multi">Multi-agent</option><option value="single">Single-agent</option></select></label>
        <button disabled={busy} className="primary">Queue run</button>
      </form>{error&&<p role="alert">{error}</p>}
    </Drawer>}
    {drawer==="compare"&&comparison&&active&&<Drawer label="Isolated execution" close={()=>setDrawer(undefined)}>
      <p>New run and separate sandbox. Model outputs may differ. Approvals require a new decision.</p>
      {[active,comparison.run].map((r,i)=><div key={r.id}><h3>{i?"Re-execution":"Original"}</h3><code>{r.id}</code><p>{r.model} · {r.prompt} · {r.result}</p><Status state={r.state}/></div>)}
    </Drawer>}
  </>
}
createRoot(document.getElementById("root")!).render(<App/>)
