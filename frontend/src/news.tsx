import {createContext,useContext,useEffect,useMemo,useState,type ReactNode} from 'react'
import {ArrowUpRight,Check,Newspaper,RefreshCw,Search} from 'lucide-react'
import {api,date,type Data} from './lib'
import type {Props} from './research'

type Story={id:string;title:string;url:string;source:string;feed:string;symbols:string[];
  published:string;seen:string;dateOnly:boolean}
type Health={status:string;count:number;at:string;success:string|null}
type EventItem={symbol:string;day:string;kind:string;title:string;url:string}
type Calendar={events:EventItem[];start:string;end:string;problems:string[]}
type Report={items:Story[];health:Record<string,Health>;shortlist:string[];updated:string|null;
  now:string;read:string[];sources:string[];disabled:string[];cadence:string;calendar:Calendar}
const empty:Report={items:[],health:{},shortlist:[],updated:null,now:'',read:[],sources:[],disabled:[],cadence:'',
  calendar:{events:[],start:'',end:'',problems:['Calendar']}}
const News=createContext({report:empty,read:new Set<string>(),bySymbol:new Map<string,Story[]>(),error:'',
  mark:(_ids:string[])=>{},reload:()=>{}})
export const useNews=()=>useContext(News)
const official=(x:Story)=>['NSE','BSE','RBI','SEBI'].includes(x.feed)
const time=(stamp?:string|null,dayOnly=false)=>stamp?date(stamp.slice(0,10))+(dayOnly?'':` · ${stamp.slice(11,16)} IST`):'Never'
const sourceName=(s:string)=>['Companies','Markets','Global'].includes(s)?`Google News · ${s}`:s
const routine=(x:Story)=>/trading window|newspaper publication|compliance certificate|loss of share certificate/i.test(x.title)
const top=(x:Story)=>!routine(x)&&!['NSE','BSE','Companies'].includes(x.feed)

export function NewsProvider({data,children}:{data:Data;children:ReactNode}){
  const [report,set]=useState(empty),[error,fail]=useState(''),[revision,retry]=useState(0)
  const reload=()=>retry(n=>n+1)
  useEffect(()=>{
    let active=true
    api<Report>('news').then(r=>{if(active){set(r);fail('')}})
      .catch(()=>{if(active)fail('News unavailable. Previously loaded headlines may be stale.')})
    return ()=>{active=false}
  },[revision,data.status.researchRev,data.status.marketRev,data.status.rev,data.status.today,data.status.afterOpen])
  const read=useMemo(()=>new Set(report.read),[report.read])
  const bySymbol=useMemo(()=>{
    const map=new Map<string,Story[]>()
    for(const x of report.items)for(const s of x.symbols){
      if(!map.has(s))map.set(s,[])
      map.get(s)!.push(x)
    }
    return map
  },[report.items])
  async function mark(ids:string[]){
    const pending=ids.filter(id=>!read.has(id))
    if(!pending.length)return
    set(r=>({...r,read:[...r.read,...pending]}))
    try{for(let i=0;i<pending.length;i+=1000)await api('news',{read:pending.slice(i,i+1000)})}
    catch{fail('Could not save read status.');reload()}
  }
  return <News.Provider value={{report,read,bySymbol,error,mark,reload}}>{children}</News.Provider>
}

function Stories({items}:{items:Story[]}){
  const {read,mark}=useNews()
  return <div className="stories">{items.map(x=><a key={x.id} target="_blank" href={x.url} rel="noreferrer"
    className={read.has(x.id)?'seen':''} onClick={()=>mark([x.id])}>
    <span><small><b className={official(x)?'purple':''}>{x.source}</b> · {time(x.published,x.dateOnly)}
      {!x.dateOnly&&x.published.slice(11,16)>='15:30'?' · After close':''}</small>
      {x.title}
      {x.symbols.length>0&&<small>{x.symbols.join(' · ')}</small>}</span>
    <ArrowUpRight size={16}/>
  </a>)}</div>
}

export function Briefing({go}:Pick<Props,'go'>){
  const {report,error}=useNews()
  const items=report.items.filter(top).slice(0,6)
  return <section className="card"><div className="section-head"><h2>Market briefing</h2><Newspaper size={18}/></div>
    <small>Last check · {time(report.updated)}</small>
    {error&&<p className="amber">{error}</p>}
    {items.length?<Stories items={items}/>:<p>No recent stories. Open News to check sources.</p>}
    <button className="link" onClick={()=>go('News')}>Explore news <ArrowUpRight size={15}/></button></section>
}

export function NewsSettings(){
  const {report:r,reload}=useNews()
  const [message,set]=useState('')
  return <details className="news-options"><summary>News sources &amp; schedule</summary>
    <p>Trading days · 07:30, 08:45, 09:10, 16:00, 17:30, 20:00 and 22:00 IST. Morning &amp; evening uses 09:10 and 17:30. Automatic checks require Auto-scan. Manual only also disables stock lookups on open.</p>
    <fieldset key={r.disabled.join()+r.cadence} onChange={()=>set('')}>
      <select aria-label="News schedule" defaultValue={r.cadence}>{['All windows','Morning & evening','Manual only'].map(s=><option key={s}>{s}</option>)}</select>
      {r.sources.map(s=><label className="toggle" key={s}><input type="checkbox" value={s} defaultChecked={!r.disabled.includes(s)}/>{sourceName(s)}</label>)}
      <button className="btn" type="button" disabled={!r.now} onClick={async e=>{
        const group=e.currentTarget.closest('fieldset')!
        const disabled=Array.from(group.querySelectorAll<HTMLInputElement>('input:not(:checked)'),x=>x.value)
        try{await api('news',{disabled,cadence:group.querySelector('select')!.value});set('News preferences saved.');reload()}
        catch{set('Unable to save news preferences.')}
      }}>Save news preferences</button>
    </fieldset><small role="status">{message}</small>
  </details>
}

function Sources(){
  const {report:r}=useNews()
  const entries=Object.entries(r.health)
  const issues=entries.filter(([s,h])=>!r.disabled.includes(s.startsWith('Stock:')?'Companies':s)&&['Stale','Unavailable'].includes(h.status))
  return <details className="news-options"><summary>Source status · {issues.length?`${issues.length} need attention`:`${entries.length} checked`}</summary>
    <p>Empty means no recent matching stories. Stale means the newest item is over seven days old. Outages leave cached stories in place. Disabled sources retain prior observations.</p>
    {entries.map(([s,h])=><div className="flex spread" key={s}>
      <b>{sourceName(s.replace('Stock:',''))}</b><small>{r.disabled.includes(s.startsWith('Stock:')?'Companies':s)?'Disabled':h.status} · {h.count} matched · Last success {time(h.success)}</small>
    </div>)}
  </details>
}

export function NewsPage({data}:Props){
  const {report:r,error,read,mark,reload}=useNews()
  const [tab,choose]=useState('Top stories'),[query,search]=useState(''),[sector,select]=useState('')
  const [source,filter]=useState(''),[age,limit]=useState(7),[unread,toggle]=useState(false)
  const [count,more]=useState(30),[message,say]=useState('')
  const [eventKind,kind]=useState('')
  const holdings=new Set(data.real.map(l=>l.symbol))
  const tabs:Record<string,(x:Story)=>boolean>={
    'Top stories':top,'All news':()=>true,'My holdings':x=>x.symbols.some(s=>holdings.has(s)),
    Watchlist:x=>x.symbols.some(s=>data.desk.watch.includes(s)),Shortlist:x=>x.symbols.some(s=>r.shortlist.includes(s)),
    Announcements:official,Sectors:x=>!!x.symbols.length,Global:x=>x.feed==='Global','Upcoming events':()=>false
  }
  const q=query.toLowerCase().trim()
  const items=r.items.filter(x=>tabs[tab](x)&&(!unread||!read.has(x.id))&&
    (!source||x.source===source)&&(!sector||x.symbols.some(s=>data.companies[s]?.sector===sector))&&
    Date.parse(r.now)-Date.parse(x.published)<=age*86400000&&(!q||[x.title,...x.symbols,...x.symbols.map(s=>data.companies[s]?.name)].join(' ').toLowerCase().includes(q)))
  const busy=data.status.researching
  const calendar=r.calendar,events=calendar.events.filter(x=>(!eventKind||x.kind===eventKind)&&
    (!sector||data.companies[x.symbol]?.sector===sector)&&[x.title,x.symbol,data.companies[x.symbol]?.name].join(' ').toLowerCase().includes(q))
  const upcoming=tab==='Upcoming events'
  return <><section className="card bulletin">
    <div className="section-head"><div><h2>Market news</h2><small>Last check · {time(r.updated)}</small></div>
      <button className="btn primary" disabled={busy} onClick={async()=>{
        say('')
        try{await api('refresh',{task:'news'});window.dispatchEvent(new Event('swingdesk:refresh'));reload()}
        catch(e){say((e as Error).message)}
      }}><RefreshCw className={busy?'spin':''} size={15}/>{busy?'Refreshing…':'Refresh news'}</button></div>
    {(message||error)&&<p className="amber">{message||error}</p>}
    {r.updated&&Date.parse(r.now)-Date.parse(r.updated)>86400000&&<p className="amber">News check is over a day old. Refresh for current coverage.</p>}
    <Sources/><NewsSettings/>
  </section>
  <section className="card bulletin">
    <div className="story-tabs">{Object.keys(tabs).map(k=><button key={k} aria-pressed={tab===k} onClick={()=>{choose(k);more(30)}}>{k}</button>)}</div>
    <div className="filters" onChange={()=>more(30)}>
      <label className="inline-search"><Search size={15}/><input placeholder="Headline or company" value={query} onChange={e=>search(e.target.value)}/></label>
      <select aria-label="News sector" value={sector} onChange={e=>select(e.target.value)}><option value="">All sectors</option>
        {[...new Set(Object.values(data.companies).map(s=>s.sector))].sort().map(k=><option key={k}>{k}</option>)}</select>
      {upcoming?<select aria-label="Event type" value={eventKind} onChange={e=>kind(e.target.value)}><option value="">All events</option>
        {['Results','Board meeting','Ex-date'].map(k=><option key={k}>{k}</option>)}</select>:<>
      <select aria-label="Publisher" value={source} onChange={e=>filter(e.target.value)}><option value="">All publishers</option>
        {[...new Set(r.items.map(x=>x.source))].sort().map(k=><option key={k}>{k}</option>)}</select>
      <select aria-label="News period" value={age} onChange={e=>limit(+e.target.value)}>{[1,3,7].map(k=><option key={k} value={k}>{k===1?'24 hours':k+' days'}</option>)}</select>
      <label className="toggle"><input type="checkbox" checked={unread} onChange={e=>toggle(e.target.checked)}/>Unread</label></>}
    </div>
    {upcoming?<>
      <p>NSE · Next 60 days. Results indicate a scheduled board discussion. Dates may change. Verify the filing before trading.</p>
      {!!calendar.problems.length&&<p className="amber">Stale or unavailable: {calendar.problems.join(', ')}. Cached dates may be incomplete.</p>}
      {!!calendar.start&&<b>Next seven sessions · {date(calendar.start)} – {date(calendar.end)}</b>}
      <div className="stories">{events.map(x=><a key={x.symbol+x.day+x.title} href={x.url} target="_blank" rel="noreferrer">
        <span><small className={x.day<=calendar.end?'amber':'purple'}>{date(x.day,true)} · {x.symbol} · {x.kind}
          {x.day>=calendar.start&&x.day<=calendar.end?' · Within holding window':''}</small>{x.title}</span><ArrowUpRight size={16}/></a>)}</div>
      {!events.length&&<p>No matching dates in current coverage.</p>}
    </>:<>
    <div className="flex spread"><small>{items.length} stories · IST</small>
      <button className="link" disabled={!items.some(x=>!read.has(x.id))} onClick={()=>mark(items.map(x=>x.id))}><Check size={15}/>Mark filtered read</button></div>
    <Stories items={items.slice(0,count)}/>
    {!items.length&&<div className="empty">{r.now?'No matching headlines. Try another view or check source status.':error||'Loading news…'}</div>}
    {items.length>count&&<button className="link more" onClick={()=>more(count+30)}>Show more · {count} of {items.length}</button>}
    </>}
  </section></>
}
