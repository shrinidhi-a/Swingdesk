import {useEffect,useState} from 'react'
import {ArrowRight,ArrowUpRight,Bookmark,Check,ChevronRight,ExternalLink,ListFilter,Minus,Plus,Search,TrendingUp,TrendingDown,X,Zap,Undo2} from 'lucide-react'
import {type Data,type Save,type Stock,type Modal,api,cash,date,match,num,signed,sizing,tone} from './lib'
import {PriceChart,Spark} from './charts'

export type Props={data:Data; open:(modal:Modal)=>void; save:Save; go:(page:string)=>void; paper:boolean}
export function Name({s}:{s:Stock}){
  const ext=['ETERNAL','DRREDDY'].includes(s.symbol)?'png':'webp'
  return <div className="name"><img src={`/logos/${s.symbol}.${ext}`} alt="" />
    <div><b>{s.symbol}</b><small>{s.name.replace(' Ltd.','')}</small></div></div>
}
function Tag({s}:{s:Stock}){
  const [cls,Icon]=({
    Breakout:['positive',Zap],Pullback:['purple',Undo2],'Near breakout':['blue',TrendingUp],
    Momentum:['amber',TrendingUp],'Weak trend':['negative',TrendingDown]
  } as const)[s.setup as Stock['setup']]
  return <span className={'tag '+cls}><Icon size={14}/>{s.setup}</span>
}
function BookmarkButton({s,data,save}:{s:Stock;data:Data;save:Save}){
  const saved=data.desk.watch.includes(s.symbol)
  const title=saved?'Remove from watchlist':'Add to watchlist'
  return <button className={'icon '+(saved?'purple':'')} title={title} aria-label={title+' '+s.symbol}
    onClick={e=>{e.stopPropagation();save('watch',{symbol:s.symbol},saved?'Removed from watchlist':'Saved to watchlist')}}>
    <Bookmark size={18} fill={saved?'currentColor':'none'}/></button>
}

export function Scanner({data,open,save,go,mode}:{mode:string}&Props){
  const home=mode==='Overview',watch=mode==='Watchlist'
  const [filter,setFilter]=useState(''),[sector,setSector]=useState(''),[query,setQuery]=useState('')
  const [sort,setSort]=useState('Setup score')
  const [qualified,setQualified]=useState(false)
  const all=data.market.stocks
  const rows=all.filter(s=>(!home&&!qualified || s.eligible) && (!watch || data.desk.watch.includes(s.symbol)) &&
    (!sector||s.sector===sector)&&(!filter||s.setup===filter)&&match(s,query))
  if(sort==='Setup score')rows.sort((a,b)=>b.score-a.score)
  if(sort==='Daily gain')rows.sort((a,b)=>b.change-a.change)
  if(sort==='Daily loss')rows.sort((a,b)=>a.change-b.change)
  if(sort==='Symbol')rows.sort((a,b)=>a.symbol.localeCompare(b.symbol))
  const shown=home?rows.slice(0,5):rows
  return <section className="card table-card">
    <div className="section-head">
      <div className="flex"><h2>{home?'Top setups':watch?'Saved stocks':'Nifty 50 stocks'}</h2><span className="count">{shown.length}</span></div>
      {home?<button className="link" onClick={()=>go('Screener')}>View screener <ArrowRight size={16}/></button>:
        <label className="inline-search"><Search size={15}/><input placeholder="Filter stocks" value={query} onChange={e=>setQuery(e.target.value)}/></label>}
    </div>
    {!home&&<div className="filters">
      <ListFilter size={18}/>
      <select aria-label="Sector" value={sector} onChange={e=>setSector(e.target.value)}><option value="">All sectors</option>
        {[...new Set(all.map(s=>s.sector))].sort().map(s=><option key={s}>{s}</option>)}</select>
      <select aria-label="Setup" value={filter} onChange={e=>setFilter(e.target.value)}><option value="">All setups</option>
        {[...new Set(all.map(s=>s.setup))].map(s=><option key={s}>{s}</option>)}</select>
      <select aria-label="Sort" value={sort} onChange={e=>setSort(e.target.value)}>
        {['Setup score','Daily gain','Daily loss','Symbol'].map(s=><option key={s}>{s}</option>)}</select>
      <label className="toggle"><input type="checkbox" checked={qualified} onChange={e=>setQualified(e.target.checked)}/>Qualified only</label>
    </div>}
    {!!shown.length?<div className="scroll"><table className="stocks">
      <thead><tr><th>Stock</th><th>Close</th><th>Change</th><th className="spark">Trend · 20D</th><th>Setup</th>
        <th>Score</th><th>Entry</th><th>Stop loss</th><th>Target</th><th/></tr></thead>
      <tbody>{shown.map(s=><tr key={s.symbol} onClick={()=>open({kind:'detail',symbol:s.symbol})}>
        <td><button className="plain"><Name s={s}/></button></td><td>{cash(s.price)}</td><td className={tone(s.change)}>{signed(s.change)}</td>
        <td className="spark"><Spark rows={s.rows}/></td><td><Tag s={s}/></td>
        <td><div className="score" title={s.eligible?'Qualified':'Outside plan rules'}><b>{s.score}</b>
          <i><span style={{width:s.score+'%',backgroundColor:s.eligible?'#13b689':'#b8bdcc'}}/></i></div></td>
        <td>{s.eligible?cash(s.entry):'—'}</td><td className={s.eligible?'negative':''}>{s.eligible?cash(s.stop):'—'}</td>
        <td className={s.eligible?'positive':''}>{s.eligible?cash(s.target):'—'}</td>
        <td><BookmarkButton s={s} data={data} save={save}/></td></tr>)}</tbody>
    </table></div>:<div className="empty">{watch&&!data.desk.watch.length?'Bookmark stocks in the screener to track them here.':home?'No stocks met the setup rules for this close.':'No matches. Try another filter.'}
      {watch&&<button className="link" onClick={()=>go('Screener')}>Open screener <ArrowRight size={16}/></button>}</div>}
    <div className="note">A setup needs a score of 65+ and a close above the 50-day average. Scores count rule matches. <button className="inline-link" onClick={()=>go('Backtest')}>Check historical results</button> before using these levels.</div>
  </section>
}

export function Research({symbol=''}:{symbol?:string}){
  const [result,set]=useState<{items:Record<string,string>;news:{url:string;title:string;date:string}[]}>()
  useEffect(()=>{
    let active=true
    api<NonNullable<typeof result>>('research?symbol='+encodeURIComponent(symbol))
      .then(res=>{if(active)set(res)}).catch(()=>set({items:{},news:[]}))
    return ()=>{active=false}
  },[symbol])
  return <div className="news">
    {symbol&&<><div className="section-head"><h2>Fundamentals</h2>
      <a className="link" target="_blank" rel="noreferrer" href={`https://www.screener.in/company/${encodeURIComponent(symbol)}/consolidated/`}>Screener.in <ExternalLink size={14}/></a></div>
      {result&&Object.keys(result.items).length?<div className="tiles">{Object.entries(result.items).map(([k,v])=>
        <div key={k}>{k}<b>{v}</b></div>)}</div>:<p>{result?'Ratios unavailable. Use the source link to check the latest filings.':'Fetching ratios…'}</p>}</>}
    <div className="section-head"><h2>{symbol?'Company news':'Market news'}</h2><small>Google News</small></div>
    {!result?<p>Fetching headlines…</p>:result.news.length?result.news.map(n=><a key={n.url} href={n.url} rel="noreferrer" target="_blank">
      <span>{n.title}<small>{n.date.slice(5,16)}</small></span><ArrowUpRight size={16}/></a>):<p>No recent headlines available.</p>}
  </div>
}

export function Detail({data,open,save,paper,s}:{s:Stock}&Props){
  const size=sizing(data,s,paper)
  return <>
    <div className="detail-head"><Name s={s}/><BookmarkButton s={s} data={data} save={save}/></div>
    <div className="flex detail-info">{s.sector} · {date(data.market.date,true)} <span className={tone(s.change)}>{signed(s.change)} at close</span></div>
    <PriceChart series={{[s.symbol]:s.rows}} stock/>
    <div className="section-head"><h2>Next session</h2><Tag s={s}/></div>
    {s.eligible?<><div className="tiles">
      <div>Entry trigger<b>{cash(s.entry)}</b></div><div>Stop loss<b className="negative">{cash(s.stop)}</b></div>
      <div>Target<b className="positive">{cash(s.target)}</b></div><div>Risk : reward<b>1 : 2</b></div>
    </div>
    <p>Trigger 0.1% above the session high. Risk per share is the larger of 1% of entry or 1.25 × the 14-day average true range. Verify tick sizes, price gaps and news with your broker.</p>
    {data.desk.capital?<p><b>{paper?'Paper':'Actual'} size limit: {size} shares</b> · {cash(size*s.entry)} exposure · {cash(size*(s.entry-s.stop))} planned risk before fees and gaps.</p>:
      <button className="link" onClick={()=>open({kind:'Settings'})}>Set capital and risk to calculate position size <ChevronRight size={15}/></button>}</>:
      <p>Outside the setup rules for this close. No entry, stop or target proposed.</p>}
    <div className="section-head"><h2>Score breakdown</h2><b className="purple">{s.score} / 100</b></div>
    <div className="tiles"><div>20 DMA<b>{num(s.sma20)}</b></div><div>50 DMA<b>{num(s.sma50)}</b></div><div>RSI (14)<b>{s.rsi}</b></div><div>Volume<b>{s.vol}×</b></div></div>
    <div className="checks">{s.checks.map(([label,v,ok])=><div key={label} className="flex">
      {ok?<Check size={16} className="positive"/>:<Minus size={16} className="muted"/>}{label}<b>+{ok?v:0}</b></div>)}</div>
    <Research key={s.symbol} symbol={s.symbol}/>
    <div className="foot"><button className="btn primary" onClick={()=>open({kind:'Log trade',symbol:s.symbol})}><Plus size={16}/> Log {paper?'paper ':''}trade</button></div>
  </>
}

export function StockSearch({data,open}:Props){
  const [q,set]=useState('')
  const items=data.market.stocks.filter(s=>match(s,q))
  return <><label className="inline-search large"><Search size={18}/><input autoFocus placeholder="Search NSE stocks…" value={q}
    onKeyDown={e=>{if(e.key==='Enter'&&items.length)open({kind:'detail',symbol:items[0].symbol})}}
    onChange={e=>set(e.target.value)}/>{q&&<button className="plain" onClick={()=>set('')}><X size={16}/></button>}</label>
    {items.map(s=><button className="result" key={s.symbol} onClick={()=>open({kind:'detail',symbol:s.symbol})}>
      <Name s={s}/><span>{cash(s.price)}<small className={tone(s.change)}>{signed(s.change)}</small></span></button>)}
    {!items.length&&<div className="empty">No matches in the Nifty 50 scan.</div>}</>
}
