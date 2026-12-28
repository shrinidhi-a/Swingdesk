import {useEffect,useState} from 'react'
import {MonitorPlay,RefreshCw,ShieldCheck,Users} from 'lucide-react'
import {api,date} from './lib'

type AuditEvent={at:string; kind:'start'|'page'|'action'|'end'; label:string}
type AuditSession={
  id:string; kind:'private'|'demo'; username:string; role:string;
  started:string; lastSeen:string; expires:string;
  ended:string|null; endReason:string|null;
  ip:string; agent:string; browser:string; os:string;
  requests:number; events:AuditEvent[]
}
type AuditAttempt={
  id:string; at:string; username:string; role:string; event:string; detail:string;
  ip:string; agent:string; browser:string; os:string
}
type Report={
  now:string
  stats:{activePrivate:number;activeDemo:number;privateToday:number;demoToday:number;
    attemptsToday:number;privateTotal:number;demoTotal:number;demoAverageSeconds:number|null}
  sessions:AuditSession[]
  attempts:AuditAttempt[]
  limits:{sessions:number;attempts:number;events:number}
}

const stamp=(at?:string|null)=>at?`${date(at.slice(0,10),true)} · ${at.slice(11,19)} IST`:'—'
const clock=(at:string)=>at.slice(11,19)
function duration(seconds:number|null|undefined){
  if(seconds==null)return '—'
  const value=Math.max(0,Math.round(seconds))
  const hours=Math.floor(value/3600),minutes=Math.floor(value%3600/60),rest=value%60
  return hours?`${hours}h ${minutes}m`:minutes?`${minutes}m ${rest}s`:`${rest}s`
}
const span=(start:string,end:string)=>Math.max(0,(Date.parse(end)-Date.parse(start))/1000)
const endLabels:Record<string,string>={
  signed_out:'Signed out',expired:'Expired',replaced:'Replaced',session_limit:'Session limit',restart:'Service restarted'
}
const attemptLabels:Record<string,string>={
  failed:'Failed',blocked:'Throttled',invalid:'Invalid request'
}
const roleLabel=(role:string)=>role==='admin'?'Administrator':role==='member'?'Member':role==='guest'?'Demo visitor':'Unknown account'
const status=(session:AuditSession)=>session.ended?(endLabels[session.endReason||'']||'Ended'):'Active'

function Stat({label,value,highlight=false}:{label:string;value:string|number;highlight?:boolean}){
  return <div className="card"><small>{label}</small><strong className={highlight?'positive':''}>{value}</strong></div>
}

export function Admin(){
  const [report,setReport]=useState<Report>()
  const [error,fail]=useState('')
  const [busy,wait]=useState(false)
  const [refresh,bump]=useState(0)
  const [privateShown,showPrivate]=useState(20)
  const [attemptsShown,showAttempts]=useState(20)
  const [demoShown,showDemo]=useState(12)
  useEffect(()=>{
    let active=true
    let first=true
    async function load(){
      if(first){first=false;wait(true)}
      try{
        const next=await api<Report>('admin')
        if(active){setReport(next);fail('')}
      }catch(e){
        if(active)fail((e as Error).message)
      }finally{if(active)wait(false)}
    }
    load()
    const timer=window.setInterval(load,30000)
    return ()=>{active=false;window.clearInterval(timer)}
  },[refresh])
  if(!report){
    return error?<div className="banner caution" role="alert">{error}</div>
      :<p className="admin-loading">Loading sign-in history and demo activity…</p>
  }
  const privateSessions=report.sessions.filter(s=>s.kind==='private')
  const demoVisits=report.sessions.filter(s=>s.kind==='demo')
  const stats=report.stats
  return <div className="admin-page">
    {error&&<div className="banner caution" role="alert">{error}</div>}
    <div className="metrics admin-stats">
      <Stat label="Active private sessions" value={stats.activePrivate} highlight={stats.activePrivate>0}/>
      <Stat label="Active demo visits" value={stats.activeDemo} highlight={stats.activeDemo>0}/>
      <Stat label="Private sign-ins today" value={stats.privateToday}/>
      <Stat label="Demo visits today" value={stats.demoToday}/>
      <Stat label="Rejected attempts today" value={stats.attemptsToday}/>
      <Stat label="Private sign-ins recorded" value={stats.privateTotal}/>
      <Stat label="Demo visits recorded" value={stats.demoTotal}/>
      <Stat label="Average completed demo visit" value={duration(stats.demoAverageSeconds)}/>
    </div>

    <section className="card table-card admin-card">
      <div className="section-head">
        <div><h2><Users size={17}/> Private sign-in history</h2>
          <small>Successful sign-ins, last activity and how each session ended. Times in IST.</small></div>
        <button className="btn" disabled={busy} onClick={()=>bump(n=>n+1)}>
          <RefreshCw className={busy?'spin':''} size={15}/>{busy?'Refreshing…':'Refresh'}</button>
      </div>
      {privateSessions.length?<div className="scroll"><table className="admin-table">
        <thead><tr>{['Account','Signed in','Last active','Status','Ended','Duration','IP address','Device'].map(h=><th key={h}>{h}</th>)}</tr></thead>
        <tbody>{privateSessions.slice(0,privateShown).map(s=><tr key={s.id}>
          <td><b>{s.username}</b><small><span className={'tag '+(s.role==='admin'?'purple':'')}>{roleLabel(s.role)}</span></small></td>
          <td>{stamp(s.started)}</td>
          <td>{stamp(s.lastSeen)}</td>
          <td><span className={'tag '+(s.ended?'':'positive')}>{status(s)}</span></td>
          <td>{s.ended?stamp(s.ended):<>Expires {stamp(s.expires)}</>}</td>
          <td>{duration(span(s.started,s.ended||report.now))}</td>
          <td><code>{s.ip||'—'}</code></td>
          <td>{s.browser} · {s.os}<small className="admin-agent" title={s.agent}>{s.agent||'—'}</small></td>
        </tr>)}</tbody>
      </table></div>:<div className="empty"><Users size={30}/><b>No private sign-ins recorded yet.</b></div>}
      {privateSessions.length>privateShown&&<button className="link more" onClick={()=>showPrivate(n=>n+25)}>
        Show more · {privateShown} of {privateSessions.length}</button>}
      <small className="admin-foot">Updated {stamp(report.now)}. Private page views are not recorded; sign-in, session status and client details are.</small>
    </section>

    <section className="card table-card admin-card">
      <div className="section-head">
        <div><h2><ShieldCheck size={17}/> Rejected sign-in attempts</h2>
          <small>Wrong credentials, throttled requests and malformed sign-ins. Passwords are never recorded.</small></div>
      </div>
      {report.attempts.length?<div className="scroll"><table className="admin-table">
        <thead><tr>{['Attempted at','Username','Role','Result','Details','IP address','Device'].map(h=><th key={h}>{h}</th>)}</tr></thead>
        <tbody>{report.attempts.slice(0,attemptsShown).map(a=><tr key={a.id}>
          <td>{stamp(a.at)}</td>
          <td><b>{a.username||'—'}</b></td>
          <td>{roleLabel(a.role)}</td>
          <td><span className={'tag '+(a.event==='failed'?'negative':'amber')}>{attemptLabels[a.event]||a.event}</span></td>
          <td>{a.detail}</td>
          <td><code>{a.ip||'—'}</code></td>
          <td>{a.browser} · {a.os}<small className="admin-agent" title={a.agent}>{a.agent||'—'}</small></td>
        </tr>)}</tbody>
      </table></div>:<div className="empty"><ShieldCheck size={30}/><b>No rejected sign-ins recorded.</b></div>}
      {report.attempts.length>attemptsShown&&<button className="link more" onClick={()=>showAttempts(n=>n+25)}>
        Show more · {attemptsShown} of {report.attempts.length}</button>}
    </section>

    <section className="card table-card admin-card">
      <div className="section-head">
        <div><h2><MonitorPlay size={17}/> Demo visits and usage</h2>
          <small>Each visitor receives a temporary, isolated workspace. Pages and actions are recorded only for demo visits.</small></div>
        <span className="tag purple">{stats.activeDemo} active</span>
      </div>
      {demoVisits.length?<div className="admin-visits">{demoVisits.slice(0,demoShown).map(s=>{
        const pages=[...new Set(s.events.filter(e=>e.kind==='page').map(e=>e.label.replace(/^Opened /,'')))]
        const actions=s.events.filter(e=>e.kind==='action')
        return <article className="admin-visit" key={s.id}>
          <div className="admin-visit-head">
            <div className="flex">
              <span className={'tag '+(s.ended?'':'positive')}>{status(s)}</span>
              <b>{stamp(s.started)}</b>
              <small>· {duration(span(s.started,s.ended||report.now))}</small>
            </div>
            <code className="admin-visit-id">Visit {s.id}</code>
          </div>
          <div className="admin-visit-meta">
            <div><small>Last active</small><b>{stamp(s.lastSeen)}</b></div>
            <div><small>{s.ended?'Ended':'Expires'}</small><b>{stamp(s.ended||s.expires)}</b></div>
            <div><small>API requests</small><b>{s.requests}</b></div>
            <div><small>Client</small><b>{s.ip||'Unknown IP'}</b><small>{s.browser} · {s.os}</small></div>
          </div>
          <div className="admin-visit-usage">
            <div><small>Pages opened</small>{pages.length?<div className="admin-chips">{pages.map(page=><span key={page}>{page}</span>)}</div>:<small className="muted">No pages opened yet</small>}</div>
            <small>{actions.length} action{actions.length===1?'':'s'} recorded</small>
          </div>
          <details className="admin-timeline">
            <summary>Complete usage timeline · {s.events.length} events</summary>
            <ol>{s.events.map((event,i)=><li key={i}>
              <time>{clock(event.at)}</time><span className={'admin-event '+event.kind}>{event.kind}</span><span>{event.label}</span>
            </li>)}</ol>
          </details>
          <small className="admin-agent" title={s.agent}>Device detail: {s.agent||'—'}</small>
        </article>
      })}</div>:<div className="empty"><MonitorPlay size={30}/><b>No demo visits recorded yet.</b></div>}
      {demoVisits.length>demoShown&&<button className="link more" onClick={()=>showDemo(n=>n+12)}>
        Show older visits · {demoShown} of {demoVisits.length}</button>}
    </section>

    <div className="card admin-retention">
      <b>History retention</b>
      <p>The latest {report.limits.sessions.toLocaleString()} sessions, {report.limits.attempts.toLocaleString()} rejected sign-ins and up to {report.limits.events} events per demo visit are kept in encrypted backups. Times are shown in IST. Refreshes automatically every 30 seconds.</p>
    </div>
  </div>
}
