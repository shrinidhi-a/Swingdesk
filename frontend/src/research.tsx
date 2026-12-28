import {useEffect,useState} from 'react'
import {ArrowRight,ArrowUpRight,Bookmark,Check,ChevronRight,ExternalLink,ListFilter,Minus,Plus,Search,TrendingUp,TrendingDown,X,Zap,Undo2} from 'lucide-react'
import {type Data,type Save,type Stock,type Modal,type Company,type Bar,api,cash,date,match,num,signed,sizing,tone,universes} from './lib'
import {PriceChart,Spark} from './charts'
import {BroadScore} from './scoring'

export type Props={data:Data; open:(modal:Modal)=>void; save:Save; go:(page:string)=>void; paper:boolean}
export function Name({s}:{s:Company}){
  const ext=['ETERNAL','DRREDDY'].includes(s.symbol)?'png':'webp'
  const [missing,setMissing]=useState('')
  return <div className="name">{missing!==s.symbol?
    <img src={`/logos/${encodeURIComponent(s.symbol)}.${ext}`} alt="" loading="lazy" onError={()=>setMissing(s.symbol)}/>:
    <span className="monogram" aria-hidden="true">{s.symbol.slice(0,2)}</span>}
    <div className="identity"><b>{s.symbol}</b>
      <span className={`index-badge nifty-${s.size}`} title={`Member of ${universes.filter(n=>n>=s.size).reverse().map(n=>`Nifty ${n}`).join(', ')}`}>Nifty {s.size}</span>
      <small title={s.name}>{s.name.replace(' Ltd.','')}</small></div></div>
}

function Risk({s}:{s?:Stock}){
  if(s?.riskScore==null)return <span className="muted" title="Insufficient closing data">—</span>
  const score=s.riskScore, level=score<34?'Low':score<67?'Medium':'High'
  return <span className={`risk-badge risk-${level.toLowerCase()}`}
    title={`${level} relative volatility · ${score}/100 · 14-day ATR ${num(s.atrPct)}% of close`}>
    <b>{score}</b><span>{level}</span></span>
}
function Tag({s}:{s:Stock}){
  const [cls,Icon]=({
    Breakout:['positive',Zap],Pullback:['purple',Undo2],'Near breakout':['blue',TrendingUp],
    Momentum:['amber',TrendingUp],'Weak trend':['negative',TrendingDown]
  } as const)[s.setup as Stock['setup']]
  return <span className={'tag '+cls}><Icon size={14}/>{s.setup}</span>
}
function BookmarkButton({s,data,save}:{s:Company;data:Data;save:Save}){
  const saved=data.desk.watch.includes(s.symbol)
  const title=saved?'Remove from watchlist':'Add to watchlist'
  return <button className={'icon '+(saved?'purple':'')} title={title} aria-label={title+' '+s.symbol}
    onClick={e=>{e.stopPropagation();save('watch',{symbol:s.symbol},saved?'Removed from watchlist':'Saved to watchlist')}}>
    <Bookmark size={18} fill={saved?'currentColor':'none'}/></button>
}

function Universe({size,set}:{size:number;set:(n:number)=>void}){
  return <select aria-label="Index universe" value={size} onChange={e=>set(Number(e.target.value))}>
    {universes.map(n=><option key={n} value={n}>Nifty {n}</option>)}</select>
}

export function QuotePrice({data,symbol}:{data:Data;symbol:string}){
  const q=data.intraday.quotes[symbol]
  if(!q)return <>—</>
  const priority=data.desk.watch.includes(symbol)||[...data.real,...data.paper].some(l=>l.symbol===symbol)
  const stale=data.intraday.failed.includes(symbol)||Date.now()-Date.parse(q.at)>(priority?25:70)*60000
  return <>{cash(q.price)}<small className={stale?'amber':''}>{q.at.slice(11,16)} IST{stale?' · older':''}</small></>
}

function More({count,total,more}:{count:number;total:number;more:()=>void}){
  return count<total?<button className="more link" onClick={more}>Show more · {count} of {total}</button>:null
}

export function Intraday({data,open,save}:Props){
  const [size,setSize]=useState(500),[query,setQuery]=useState(''),[group,setGroup]=useState('All stocks')
  const [sort,setSort]=useState('Top gainers'),[count,setCount]=useState(50)
  const {intraday:day,market}=data
  const positions=new Set([...data.real,...data.paper].map(l=>l.symbol))
  const watched=new Set(data.desk.watch)
  const stocks=new Map(market.stocks.map(s=>[s.symbol,s]))
  const showTriggers=market.date===data.expected&&market.date<day.date
  const rows=Object.values(data.companies).filter(s=>s.size<=size&&match(s,query)).map(s=>{
    const q=day.quotes[s.symbol],stock=stocks.get(s.symbol),entry=showTriggers&&stock?.eligible?stock.entry:undefined
    return {s,q,entry,touched:q&&entry&&q.high>=entry,tracked:positions.has(s.symbol)||watched.has(s.symbol)}
  }).filter(r=>group==='All stocks'||(group==='Watchlist & positions'?r.tracked:group==='Entry touched'?r.touched:!r.q))
  rows.sort((a,b)=>sort==='Symbol'?a.s.symbol.localeCompare(b.s.symbol):
    !a.q||!b.q?Number(!!b.q)-Number(!!a.q):sort==='Latest quote'?b.q.at.localeCompare(a.q.at):
    sort==='Top gainers'?b.q.change-a.q.change:a.q.change-b.q.change)
  return <section className="card table-card">
    <div className="section-head"><div className="flex"><h2>Session quotes</h2><span className="count">{rows.length}</span></div>
      <label className="inline-search"><Search size={15}/><input aria-label="Filter quotes" placeholder="Filter stocks" value={query} onChange={e=>setQuery(e.target.value)}/></label></div>
    <div className="filters">
      <Universe size={size} set={setSize}/>
      <select aria-label="Show quotes" value={group} onChange={e=>setGroup(e.target.value)}>
        {['All stocks','Watchlist & positions','Entry touched','Missing quotes'].map(g=><option key={g}>{g}</option>)}</select>
      <select aria-label="Sort quotes" value={sort} onChange={e=>setSort(e.target.value)}>
        {['Top gainers','Top losers','Latest quote','Symbol'].map(g=><option key={g}>{g}</option>)}</select>
    </div>
    <div className="note">Today’s quotes: {Object.keys(day.quotes).length}/{data.symbols.length} · Full scan: {day.full?day.full.slice(11,16)+' IST':'—'} · Watchlist &amp; positions: {day.focus?day.focus.slice(11,16)+' IST':'—'}
      {!!day.failed.length&&<b className="amber"> · {day.failed.length} unavailable or retained</b>}
      <br/>Prices may be delayed. {market.date===data.expected&&market.date<day.date?'“Touched” means today’s high reached the prior close’s trigger.':'Triggers are hidden until the next session with a current prior close.'} Confirm execution with your broker.</div>
    {rows.length?<div className="scroll"><table className="quotes">
      <thead><tr><th>Stock</th><th>Last / IST</th><th>Day change</th><th>Risk score</th><th>Low</th><th>High</th><th>Entry trigger</th><th/></tr></thead>
      <tbody>{rows.slice(0,count).map(({s,q,entry,touched})=>
        <tr key={s.symbol} onClick={()=>open({kind:'detail',symbol:s.symbol})}>
          <td><button className="plain"><Name s={s}/></button></td><td><QuotePrice data={data} symbol={s.symbol}/></td>
          <td className={q?tone(q.change):'muted'}>{q?signed(q.change):'—'}</td>
          <td><Risk s={stocks.get(s.symbol)}/></td>
          <td>{q?cash(q.low):'—'}</td><td>{q?cash(q.high):'—'}</td>
          <td>{entry?cash(entry):'—'}{touched&&<small className="positive">Touched</small>}</td>
          <td><BookmarkButton s={s} data={data} save={save}/></td>
        </tr>)}</tbody></table></div>:<div className="empty">No stocks match these filters.</div>}
    <More count={count} total={rows.length} more={()=>setCount(count+50)}/>
    <div className="note">Risk score uses the {date(market.date,true)} close. Higher scores mean higher volatility relative to the other scored stocks.<br/>09:15–15:30 IST on regular NSE days · All 500 hourly · Watchlist and open actual and paper positions every 15 minutes. Older quotes are flagged after 70 or 25 minutes respectively, or when a refresh fails. Scores and alerts use completed sessions.</div>
  </section>
}

export function Scanner({data,open,save,go,mode}:{mode:string}&Props){
  const home=mode==='Overview',watch=mode==='Watchlist'
  const [filter,setFilter]=useState(''),[sector,setSector]=useState(''),[query,setQuery]=useState('')
  const [sort,setSort]=useState('Setup score')
  const [qualified,setQualified]=useState(false)
  const [size,setSize]=useState(500),[count,setCount]=useState(50)
  const all=data.market.stocks
  const pending=watch&&!qualified&&!filter?data.desk.watch.map(symbol=>data.companies[symbol])
    .filter(s=>s&&s.size<=size&&(!sector||s.sector===sector)&&match(s,query)&&!all.some(stock=>stock.symbol===s.symbol)):[]
  const rows=all.filter(s=>s.size<=size&&(!home&&!qualified || s.eligible) && (!watch || data.desk.watch.includes(s.symbol)) &&
    (!sector||s.sector===sector)&&(!filter||s.setup===filter)&&match(s,query))
  if(sort==='Setup score')rows.sort((a,b)=>b.score-a.score)
  if(sort==='Broad score')rows.sort((a,b)=>(b.broad?.total??-1)-(a.broad?.total??-1)||b.relative-a.relative||
    (a.symbol<b.symbol?-1:a.symbol>b.symbol?1:0))
  if(sort==='Lowest risk')rows.sort((a,b)=>(a.riskScore??101)-(b.riskScore??101))
  if(sort==='Highest risk')rows.sort((a,b)=>(b.riskScore??-1)-(a.riskScore??-1))
  if(sort==='Daily gain')rows.sort((a,b)=>b.change-a.change)
  if(sort==='Daily loss')rows.sort((a,b)=>a.change-b.change)
  if(sort==='Symbol')rows.sort((a,b)=>a.symbol.localeCompare(b.symbol))
  const shown=rows.slice(0,home?5:count)
  return <section className="card table-card">
    <div className="section-head">
      <div className="flex"><h2>{home?'Top setups':watch?'Saved stocks':`Nifty ${size} stocks`}</h2><span className="count">{home?shown.length:rows.length+pending.length}</span></div>
      {home?<button className="link" onClick={()=>go('Screener')}>View screener <ArrowRight size={16}/></button>:
        <label className="inline-search"><Search size={15}/><input placeholder="Filter stocks" value={query} onChange={e=>setQuery(e.target.value)}/></label>}
    </div>
    {!home&&<div className="filters">
      <Universe size={size} set={setSize}/>
      <ListFilter size={18}/>
      <select aria-label="Sector" value={sector} onChange={e=>setSector(e.target.value)}><option value="">All sectors</option>
        {[...new Set(all.map(s=>s.sector))].sort().map(s=><option key={s}>{s}</option>)}</select>
      <select aria-label="Setup" value={filter} onChange={e=>setFilter(e.target.value)}><option value="">All setups</option>
        {[...new Set(all.map(s=>s.setup))].map(s=><option key={s}>{s}</option>)}</select>
      <select aria-label="Sort" value={sort} onChange={e=>setSort(e.target.value)}>
        {['Setup score','Broad score','Lowest risk','Highest risk','Daily gain','Daily loss','Symbol'].map(s=><option key={s}>{s}</option>)}</select>
      <label className="toggle"><input type="checkbox" checked={qualified} onChange={e=>setQualified(e.target.checked)}/>Qualified only</label>
    </div>}
    {!home&&sort==='Broad score'&&<div className="note">Experimental ranking · Coverage appears below each broad score. Qualification and levels still use the setup score.</div>}
    {!!shown.length?<div className="scroll"><table className="stocks">
      <thead><tr><th>Stock</th><th>Close</th><th className="daily-change">Change</th><th className="spark">Trend · 20D</th><th className="setup">Setup</th>
        <th title="Original setup score">Score</th>
        {!home&&<th title="Experimental broad score / data coverage" className={sort==='Broad score'?'purple':''}>Broad</th>}
        <th title="0–100 · Higher means more volatile">Risk<span className="risk-label"> score</span></th>
        <th className="level">Entry</th><th className="level">Stop loss</th><th className="level">Target</th><th/></tr></thead>
      <tbody>{shown.map(s=><tr key={s.symbol} onClick={()=>open({kind:'detail',symbol:s.symbol})}>
        <td><button className="plain"><Name s={s}/></button></td>
        <td>{cash(s.price)}<small className={'compact-change '+tone(s.change)}>{signed(s.change)}</small></td>
        <td className={'daily-change '+tone(s.change)}>{signed(s.change)}</td>
        <td className="spark"><Spark rows={s.rows}/></td><td className="setup"><Tag s={s}/></td>
        <td><div className="score" title={s.eligible?'Qualified':'Outside plan rules'}><b>{s.score}</b>
          <i><span style={{width:s.score+'%',backgroundColor:s.eligible?'#13b689':'#b8bdcc'}}/></i></div></td>
        {!home&&<td className="broad-cell" title="Broad score / data coverage">{s.broad?
          <><b className="purple">{num(s.broad.total,1)}</b><small>{s.broad.coverage}%</small></>:'—'}</td>}
        <td><Risk s={s}/></td>
        <td className="level">{s.eligible?cash(s.entry):'—'}</td><td className={'level '+(s.eligible?'negative':'')}>{s.eligible?cash(s.stop):'—'}</td>
        <td className={'level '+(s.eligible?'positive':'')}>{s.eligible?cash(s.target):'—'}</td>
        <td><BookmarkButton s={s} data={data} save={save}/></td></tr>)}</tbody>
    </table></div>:pending.length?null:<div className="empty">{watch&&!data.desk.watch.length?'Bookmark stocks in the screener to track them here.':home?'No stocks met the setup rules for this close.':'No matches. Try another filter.'}
      {watch&&<button className="link" onClick={()=>go('Screener')}>Open screener <ArrowRight size={16}/></button>}</div>}
    {pending.map(s=>
      <button className="result" key={s.symbol} onClick={()=>open({kind:'detail',symbol:s.symbol})}>
        <Name s={s}/><span>Awaiting daily history</span></button>)}
    {!home&&<More count={count} total={rows.length} more={()=>setCount(count+50)}/>}
    <div className="note"><b>Risk score (0–100)</b> ranks recent volatility across scored Nifty 500 stocks. Higher means more volatile.
      {!home&&<><br/><b>Broad</b> shows the experimental score and data coverage. Open a stock for all eight contributions. Scores rank stocks and do not estimate win probability.
        {data.market.ranking.error&&<span className="amber"> {data.market.ranking.error}</span>}</>}
      <br/>A setup needs a score of 65+ and a close above the 50-day average. <button className="inline-link" onClick={()=>go('Backtest')}>Check historical results</button> before using these levels.
      <br/><button className="inline-link" onClick={()=>go('Intraday')}>View intraday prices</button> · {Object.keys(data.intraday.quotes).length} quotes today · May be delayed.</div>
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
  const [history,setHistory]=useState<Bar[]>()
  const [failed,setFailed]=useState(false)
  useEffect(()=>{
    let active=true
    api<Bar[]>('history?symbol='+encodeURIComponent(s.symbol)).then(rows=>{
      if(active&&rows.at(-1)?.[0]===data.market.date)setHistory(rows)
    }).catch(()=>{if(active)setFailed(true)})
    return ()=>{active=false}
  },[s.symbol,data.market.scanned])
  return <>
    <div className="detail-head"><Name s={s}/><BookmarkButton s={s} data={data} save={save}/></div>
    <div className="flex detail-info">{s.sector} · {date(data.market.date,true)} <span className={tone(s.change)}>{signed(s.change)} at close</span></div>
    {data.intraday.quotes[s.symbol]&&<div className="banner">Intraday · <QuotePrice data={data} symbol={s.symbol}/> · May be delayed</div>}
    {history?<PriceChart series={{[s.symbol]:history}} stock/>:<p>{failed?'Chart unavailable.':'Loading chart…'}</p>}
    <div className="section-head"><h2>Risk score</h2><Risk s={s}/></div>
    <p>The 14-session average true range is <b>{num(s.atrPct)}% of the closing price</b>. The score ranks that percentage across {data.market.stocks.length} stocks at this close, from 0 (least volatile) to 100 (most volatile). It does not predict the chance of a loss.</p>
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
    <BroadScore stock={s} market={data.market}/>
    <Research key={s.symbol} symbol={s.symbol}/>
    <div className="foot"><button className="btn primary" onClick={()=>open({kind:'Log trade',symbol:s.symbol})}><Plus size={16}/> Log {paper?'paper ':''}trade</button></div>
  </>
}

export function StockSearch({data,open}:Props){
  const [q,set]=useState('')
  const scored=new Map(data.market.stocks.map(s=>[s.symbol,s]))
  const items=[...data.market.stocks,...Object.values(data.companies).filter(s=>!scored.has(s.symbol))].filter(s=>match(s,q))
  return <><label className="inline-search large"><Search size={18}/><input autoFocus placeholder="Search NSE stocks…" value={q}
    onKeyDown={e=>{if(e.key==='Enter'&&items.length)open({kind:'detail',symbol:items[0].symbol})}}
    onChange={e=>set(e.target.value)}/>{q&&<button className="plain" onClick={()=>set('')}><X size={16}/></button>}</label>
    {items.map(s=><button className="result" key={s.symbol} onClick={()=>open({kind:'detail',symbol:s.symbol})}>
      <Name s={s}/>{scored.has(s.symbol)?<span>{cash(scored.get(s.symbol)!.price)}<small className={tone(scored.get(s.symbol)!.change)}>{signed(scored.get(s.symbol)!.change)}</small></span>:<span>Awaiting daily history</span>}</button>)}
    {!items.length&&<div className="empty">No matches in the Nifty 500.</div>}</>
}

export function PendingDetail({data,save,open,s}:{s:Company}&Props){
  return <><div className="detail-head"><Name s={s}/><BookmarkButton s={s} data={data} save={save}/></div>
    <p>Intraday · <QuotePrice data={data} symbol={s.symbol}/></p>
    <p>No score for this close. A setup needs current prices and at least 51 trading sessions of history.</p>
    <Research symbol={s.symbol}/>
    <button className="btn" onClick={()=>open({kind:'Log trade',symbol:s.symbol})}>Log trade</button></>
}
