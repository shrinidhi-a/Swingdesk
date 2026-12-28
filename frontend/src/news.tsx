import {createContext,useContext,useEffect,useMemo,useRef,useState,type ReactNode} from 'react'
import {ArrowUpRight,Check,Newspaper,RefreshCw,Search,X} from 'lucide-react'
import {api,date,tone,type Data} from './lib'
import type {Props} from './research'

type Story={id:string;title:string;url:string;source:string;feed:string;symbols:string[];
  published:string;seen:string;dateOnly:boolean;category:string;sentiment:string;impact:string;reliability:string;points:number;reason:string}
type Score={value:number|null;conflict:boolean;evidence:string[]}
const points=(n:number)=>n>0?`+${n}`:String(n)
type Health={status:string;count:number;at:string;success:string|null}
type EventItem={symbol:string;day:string;kind:string;title:string;url:string}
type Calendar={events:EventItem[];start:string;end:string;problems:string[]}
type Report={items:Story[];health:Record<string,Health>;shortlist:string[];updated:string|null;
  now:string;read:string[];sources:string[];disabled:string[];cadence:string;calendar:Calendar;scores:Record<string,Score>}
const empty:Report={items:[],health:{},shortlist:[],updated:null,now:'',read:[],sources:[],disabled:[],cadence:'',
  calendar:{events:[],start:'',end:'',problems:['Calendar']},scores:{}}
const News=createContext({report:empty,read:new Set<string>(),bySymbol:new Map<string,Story[]>(),error:'',
  mark:(_ids:string[])=>{},reload:()=>{},inspect:(_symbol:string,_at?:string)=>{}})
export const useNews=()=>useContext(News)
const official=(x:Story)=>['NSE','BSE','RBI','SEBI'].includes(x.feed)
const time=(stamp?:string|null,dayOnly=false)=>stamp?date(stamp.slice(0,10))+(dayOnly?'':` · ${stamp.slice(11,16)} IST`):'Never'
const sourceName=(s:string)=>['Companies','Markets','Global'].includes(s)?`Google News · ${s}`:s
const routine=(x:Story)=>/trading window|newspaper publication|compliance certificate|loss of share certificate/i.test(x.title)
const top=(x:Story)=>!routine(x)&&!['NSE','BSE','Companies'].includes(x.feed)

export function NewsProvider({data,children}:{data:Data;children:ReactNode}){
  const [{symbol,at},show]=useState({symbol:'',at:''})
  const inspect=(symbol:string,at='')=>show({symbol,at})
  const dialog=useRef<HTMLDialogElement>(null)
  useEffect(()=>{if(symbol)dialog.current?.showModal()},[symbol])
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
  return <News.Provider value={{report,read,bySymbol,error,mark,reload,inspect}}>{children}
    {symbol&&<dialog ref={dialog} onClose={()=>inspect('')} aria-label="Company news">
      <div className="dialog-head"><h2>{symbol} · News</h2>
        <button className="icon" aria-label="Close news" onClick={()=>dialog.current?.close()}><X size={18}/></button></div>
      <div className="dialog-body">{at?<PastNews key={symbol+at} symbol={symbol} at={at}/>:<CompanyNews symbol={symbol}/>}</div></dialog>}
  </News.Provider>
}

export function NewsHistory({symbol,at}:{symbol:string;at:string}){
  const {inspect}=useNews()
  return <button className="story-badge purple" type="button" onClick={()=>inspect(symbol,at)}>
    <Newspaper size={12}/> {at.length===10?'Pre-open news':'News at save'}</button>
}

function PastNews({symbol,at}:{symbol:string;at:string}){
  const [result,set]=useState<{score:Score;items:Story[];first:string|null;version:string}>()
  const [error,fail]=useState('')
  const cutoff=at.length===10?at+'T09:15:00+05:30':at
  useEffect(()=>{
    let active=true
    api<NonNullable<typeof result>>('news-history?'+new URLSearchParams({symbol,at:cutoff}))
      .then(r=>{if(active)set(r)}).catch(e=>{if(active)fail(e.message)})
    return ()=>{active=false}
  },[symbol,cutoff])
  return <div className="company-news">
    <b>Before {date(cutoff.slice(0,10),true)} · {cutoff.slice(11,19)} IST</b>
    <p>Previous seven days. Both publication and first observation must precede the cutoff.
      {at.length===10?' Daily fills use the session open because the execution minute is unknown.':''}</p>
    {result?<><Evidence score={result.score} items={result.items}/>
      <small>{result.version} · {result.first?'Retained observations begin '+time(result.first):'No archive coverage before this time'}</small>
      {result.items.length?<Stories items={result.items} historical/>:<p>No recorded evidence for this company in the window. Coverage is unknown.</p>}
    </>:<p>{error||'Loading archived headlines…'}</p>}
  </div>
}

function risks(calendar:Calendar,symbol:string){
  return calendar.events.filter(x=>x.symbol===symbol&&x.day>=calendar.start&&x.day<=calendar.end)
}

export function NewsBadge({symbol}:{symbol:string}){
  const {report,bySymbol,read,inspect}=useNews()
  const items=bySymbol.get(symbol)||[],unread=items.filter(x=>!read.has(x.id)).length
  const risk=risks(report.calendar,symbol)[0]
  const value=report.scores?.[symbol]?.value
  if(!risk&&!items.length)return null
  return <button className={'story-badge '+(risk?'amber':unread?'purple':'muted')}
    title={`${items.length} headlines · ${unread} unread${risk?' · '+risk.kind+' '+risk.day:''}`}
    aria-label={`News for ${symbol}`} onClick={e=>{e.stopPropagation();inspect(symbol)}}>
    <Newspaper size={12}/> {unread?`${unread} new`:items.length}{value!=null&&<span className={tone(value)}> · {points(value)}</span>}{risk&&` · ${risk.kind} ${date(risk.day)}`}</button>
}

function Evidence({score,items}:{score?:Score;items:Story[]}){
  const value=score?.value
  return <details className="news-options">
    <summary>News Score · <b className={tone(value??0)}>{value==null?'Insufficient evidence':points(value)}</b>
      {score?.conflict&&' · Conflicting signals'}</summary>
    <p>−100 to +100 · Rule-based research only. The strongest item per category and direction counts.
      High / medium / low impact starts at 40 / 20 / 5 points. Official sources get full weight,
      direct publishers 75% and aggregated reports 50%. After 24 hours weight drops to 65%, after three days to 35%.
      Neutral, mixed and uncertain items add no points. Trading scores and orders are independent.</p>
    {items.filter(x=>score?.evidence.includes(x.id)).map(x=><p key={x.id}>
      <b className={tone(x.points)}>{points(x.points)}</b> · {x.category} · <a className="link" href={x.url} target="_blank" rel="noreferrer">{x.source} · {time(x.published,x.dateOnly)}</a> · {x.reason}</p>)}
  </details>
}

export function CompanyNews({symbol,compact=false}:{symbol:string;compact?:boolean}){
  const {report,bySymbol,error,inspect}=useNews()
  const c=report.calendar,items=bySymbol.get(symbol)||[]
  const events=c.events.filter(x=>x.symbol===symbol)
  return <div className="company-news">
    <div className="flex spread"><b>Company news · 7 days</b>
      {compact&&<button className="link" onClick={()=>inspect(symbol)}>View all ({items.length})</button>}</div>
    <Evidence score={report.scores?.[symbol]} items={items}/>
    {(error||!!c.problems.length)&&<small className="amber">{error||'Calendar incomplete or stale. Verify event dates.'}</small>}
    {events.map(x=><a className="event-line" key={x.day+x.title} href={x.url} rel="noreferrer" target="_blank">
      {x.kind} · {date(x.day,true)}{x.day>=c.start&&x.day<=c.end?' · Next 7 sessions':''} <ArrowUpRight size={13}/></a>)}
    {items.length?<Stories items={compact?items.slice(0,2):items}/>:<small>No matching cached news. Coverage may be incomplete.</small>}
  </div>
}

export function NewsAlerts({data}:Pick<Props,'data'>){
  const {report,read}=useNews()
  const tracked=new Set([...data.desk.watch,...data.real.map(l=>l.symbol),...data.paper.map(l=>l.symbol),...report.shortlist])
  const items=report.items.filter(x=>!read.has(x.id)&&official(x)&&!routine(x)&&x.symbols.some(s=>tracked.has(s)))
  const events=report.calendar.events.filter(x=>tracked.has(x.symbol)&&x.day>=report.calendar.start&&x.day<=report.calendar.end)
  return <section className="card bulletin"><h2>Upcoming events &amp; unread disclosures</h2>
    <small>Holdings, watchlist and latest shortlist · Next 7 sessions and recent official notices</small>
    {!!report.calendar.problems.length&&<small className="amber">Calendar coverage incomplete.</small>}
    {events.map(x=><a className="event-line" key={x.symbol+x.day+x.title} href={x.url} rel="noreferrer" target="_blank">
      {x.symbol} · {x.kind} · {date(x.day,true)} <ArrowUpRight size={13}/></a>)}
    <Stories items={items.slice(0,15)}/>
    {!events.length&&!items.length&&<p>No matching alerts in available coverage.</p>}
  </section>
}

export const newsFilters=['Any news','Unread news','Official only','High impact','Positive','Negative','Last 24 hours','Last 3 days','Upcoming results','Exclude results','Exclude events']
export function useNewsFilter(value:string){
  const {report,read,bySymbol}=useNews()
  return (s:string)=>{
    const rows=bySymbol.get(s)||[],c=report.calendar,events=risks(c,s)
    const results=events.some(x=>x.kind==='Results')
    switch(value){
      case 'Any news':return !!rows.length
      case 'Unread news':return rows.some(x=>!read.has(x.id))
      case 'Official only':return rows.some(official)
      case 'High impact':return rows.some(x=>x.impact==='High')
      case 'Positive':case 'Negative':return rows.some(x=>x.sentiment===value)
      case 'Last 24 hours':case 'Last 3 days':return rows.some(x=>Date.parse(report.now)-Date.parse(x.published)<=(value==='Last 24 hours'?1:3)*86400000)
      case 'Upcoming results':return results
      case 'Exclude results':return !!report.now&&!c.problems.includes('NSE meetings')&&!results
      case 'Exclude events':return !c.problems.length&&!events.length
      default:return true
    }
  }
}

function Stories({items,historical=false}:{items:Story[];historical?:boolean}){
  const {read,mark}=useNews()
  return <div className="stories">{items.map(x=><a key={x.id} target="_blank" href={x.url} rel="noreferrer"
    className={historical||read.has(x.id)?'seen':''} onClick={()=>{if(!historical)mark([x.id])}}>
    <span><small><b className={official(x)?'purple':''}>{x.source}</b> · {time(x.published,x.dateOnly)}
      {!x.dateOnly&&x.published.slice(11,16)>='15:30'?' · After close':''}</small>
      {x.title}
      {historical&&<small>First seen · {time(x.seen)}</small>}
      <small><b className={tone(x.points)}>{x.sentiment}</b> · {x.impact} impact · {x.category} · {x.reliability}
        {x.sentiment!=='Neutral'&&` · ${x.reason}`}</small>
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
  const [sentiment,setSentiment]=useState(''),[impact,setImpact]=useState('')
  const holdings=new Set(data.real.map(l=>l.symbol))
  const tabs:Record<string,(x:Story)=>boolean>={
    'Top stories':top,'All news':()=>true,'My holdings':x=>x.symbols.some(s=>holdings.has(s)),
    Watchlist:x=>x.symbols.some(s=>data.desk.watch.includes(s)),Shortlist:x=>x.symbols.some(s=>r.shortlist.includes(s)),
    Announcements:official,Sectors:x=>!!x.symbols.length,Global:x=>x.feed==='Global','Upcoming events':()=>false
  }
  const q=query.toLowerCase().trim()
  const items=r.items.filter(x=>tabs[tab](x)&&(!unread||!read.has(x.id))&&
    (!sentiment||x.sentiment===sentiment)&&(!impact||x.impact===impact)&&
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
      <select aria-label="Sentiment" value={sentiment} onChange={e=>setSentiment(e.target.value)}><option value="">All sentiments</option>
        {['Positive','Negative','Mixed','Neutral','Uncertain'].map(k=><option key={k}>{k}</option>)}</select>
      <select aria-label="Impact" value={impact} onChange={e=>setImpact(e.target.value)}><option value="">All impacts</option>
        {['High','Medium','Low'].map(k=><option key={k}>{k}</option>)}</select>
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
