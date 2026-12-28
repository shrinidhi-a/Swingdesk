import {useEffect,useState,type FormEvent} from 'react'
import {Download,FlaskConical,Play} from 'lucide-react'
import {api,cash,date,num,replay,signed,tone,universes,type Reading,type ConditionLabel} from './lib'
import {ScoreStudy,type Ranking,type Study} from './scoring'
import {ExitReport,ExitSettings,values,type Params,type Study as ExitStudy} from './exits'
import {NewsHistory} from './news'

type Strategy={id:string;name:string;rule:string;warmup:number;available:boolean}
export type Options={version:string;strategies:Strategy[];historical:string[];exitParams:Params}
type Curve={net:number;drawdown:number;equity:number[]}
type Trade={strategy:string;symbol:string;signal:string;condition:ConditionLabel;start:string;end:string;entry:number;exit:number;
  qty:number;stop:number;target:number;fees:number;pnl:number;reason:string}
type Result=Curve & {trades:Trade[];open:unknown[];skipped:number;stale:number;winRate:number|null;
  byCondition:Record<ConditionLabel,{trades:number;pnl:number;expectancy:number|null;winRate:number|null}>
  policies:Record<'scaled'|'bullish',Curve & {trades:number;stale:number;open:number}>
  factor:number|null;avgWin:number|null;avgLoss:number|null;expectancy:number|null}
type Period={dates:string[];coverage:number[];paused:number;benchmark:Curve;results:Record<string,Result>;
  conditions:Reading[];study:Study|null
  folds:{through:string;start:string;end:string;leader:string;returns:Record<string,number>;net:number|null}[]}
type NewsStudy={version:string;first:string|null;results:Record<string,{
  candidates:number;covered:number;directional:number;excluded:number;trades:number;net:number;drawdown:number;
  expectancy:number|null;stale:number;open:number;exclusions:{day:string;symbol:string;value:number}[]}>}
type Run={version:string;snapshot:string;config:{strategies:string[];universe:string;capital:number};
  conditions:{version:string;historical:boolean}
  ranking:Ranking|null
  data:{fingerprint:string;shocks:[string,string][];historical:boolean;warmup:number;universeSize:number;events:number};
  heldout:Period & {exits:ExitStudy;news:NewsStudy};training:Period}
type Names=Record<string,string>

const colors=['#6746e5','#078775','#c0711a','#596882']
export const fields=[
  ['capital','Starting cash (₹)',100000,1000,1e9,.01],
  ['risk','Risk per trade (%)',.5,.01,10,.01],
  ['allocation','Max per stock (%)',20,1,100,.01],
  ['slots','Max holdings',5,1,25,1],
  ['days','Max sessions',7,1,30,1],
  ['training','Training share (%)',60,40,80,1],
  ['slippage','Slippage (bps / side)',5,0,200,.01],
  ['brokerage','Brokerage (₹ / order)',0,0,500,.01],
] as const

export function Comparison({close}:{close:string}){
  const [options,load]=useState<Options>(),[run,setRun]=useState<Run>()
  const [busy,setBusy]=useState(false),[error,fail]=useState('')
  const [progress,update]=useState('')
  const [pair,setPair]=useState(['baseline','breakout'])
  const [group,setGroup]=useState('Nifty 500')
  useEffect(()=>{api<Options>('strategies').then(load).catch(e=>fail(e.message))},[])
  if(!options)return <div className="card empty" role="status">{error||'Loading strategies…'}</div>
  const names:Names=Object.fromEntries(options.strategies.map(s=>[s.id,s.name]))
  names.walk='Walk-forward'
  names.index='Nifty 50'
  async function submit(e:FormEvent<HTMLFormElement>){
    e.preventDefault()
    const form=new FormData(e.currentTarget)
    setBusy(true);fail('');setRun(undefined);update('')
    try{
      setRun(await replay<Run>('compare',{universe:group,strategies:pair,start:form.get('start'),end:form.get('end'),exitValues:values(form),
        ...Object.fromEntries(fields.map(([key])=>[key,Number(form.get(key))]))},update))
    }catch(e){fail((e as Error).message)}finally{setBusy(false)}
  }
  return <>
    <form className="card test comparison" onChange={()=>{setRun(undefined);fail('')}} onSubmit={submit}>
      <div className="flex"><FlaskConical className="purple" size={19}/><h2>Compare two strategies</h2></div>
      <fieldset disabled={busy} className="strategy-pair">
        {pair.map((key,i)=><label key={i}>Strategy {i?'B':'A'}
          <select value={key} onChange={e=>setPair(pair.map((k,j)=>j===i?e.target.value:k))}>
            {options.strategies.map(s=><option key={s.id} value={s.id} disabled={!s.available}>
              {s.name}{!s.available?' · No timestamps':''}</option>)}
          </select>
          <small>{options.strategies.find(s=>s.id===key)?.rule}</small>
        </label>)}
        <label>Universe<select value={group} onChange={e=>setGroup(e.target.value)}>
          {universes.map(n=><option key={n}>Nifty {n}</option>)}</select>
          <small>{options.historical.includes(group)?'Dated member lists':'Current members · Survivorship bias'}</small>
        </label>
      </fieldset>
      {pair.includes('broad')&&<p>Broad score uses eight factors. Missing inputs, including undated fundamentals, receive half weight.
        The extra ranking test compares both scores on identical candidates and varies momentum and sector weights.</p>}
      <fieldset disabled={busy}>
        {fields.slice(0,4).map(([name,label,value,min,max,step])=><label key={name}>{label}
          <input type="number" required {...{name,min,max,step}} defaultValue={value}/></label>)}
      </fieldset>
      <details>
        <summary>Dates, holding period & costs</summary>
        <fieldset disabled={busy}>
          <label>First entry date<input type="date" name="start" max={close}/></label>
          <label>End date<input type="date" name="end" max={close}/></label>
          {fields.slice(4).map(([name,label,value,min,max,step])=><label key={name}>{label}
            <input type="number" required {...{name,min,max,step}} defaultValue={value}/></label>)}
        </fieldset>
        <p>Blank dates use all completed sessions after warm-up. Both rules require a close above SMA50.
          Broad score ranks by points first. All rules then rank by 20-session relative strength and symbol. Entries expire the next session.
          Stops take priority on ambiguous bars. Delivery and same-day charges include estimated STT, stamp duty, exchange and SEBI fees and GST.
          Slippage applies on both sides (1 bp = 0.01%). Excludes dividends, DP charges and income tax.</p>
      </details>
      <ExitSettings params={options.exitParams} busy={busy}/>
      <div className="compare-action">
        <p>Train on the earlier sessions, then test on later dates with fresh cash. Compare both with Nifty 50 and a strategy chosen from prior results.</p>
        <button className="btn primary" disabled={busy||pair[0]===pair[1]}><Play size={16}/>{busy?'Simulating…':'Run comparison'}</button>
      </div>
      {pair[0]===pair[1]&&<p role="alert">Choose two different strategies.</p>}
      {(busy||run)&&progress&&<p role="status">{progress}</p>}
      {error&&<p className="negative" role="alert">{error}</p>}
    </form>
    {run&&<Report run={run} names={names}/>}
  </>
}

function download(run:Run){
  const link=document.createElement('a')
  link.href=URL.createObjectURL(new Blob([JSON.stringify(run,null,2)],{type:'application/json'}))
  link.download=`swingdesk-${run.version}-${run.snapshot}.json`
  link.click()
  setTimeout(()=>URL.revokeObjectURL(link.href),1000)
}

function NewsComparison({part,names}:{part:Run['heldout'];names:Names}){
  const {news,results}=part
  const amount=(v:number|null)=>v==null?'—':cash(v)
  return <section className="card table-card report">
    <div className="section-head"><h2>Held-out news filter</h2><small>{news.version}</small></div>
    <div className="note">Skip candidates with a News Score ≤ −20 just before the 09:15 IST open.
      Same rankings, costs, sizing rules and exits. Unknowns stay eligible. Only headlines published and first seen before entry day’s open count.
      {' '}{news.first?`Retained observations start ${date(news.first.slice(0,10),true)}.`:'No retained observations.'}</div>
    <div className="scroll"><table><thead><tr>{['Strategy','Filter','Net return','Drawdown','Closed trades','Expectancy'].map(h=><th key={h}>{h}</th>)}</tr></thead>
      <tbody>{Object.entries(news.results).flatMap(([k,r])=>[results[k],r].map((v,i)=><tr key={k+i}>
        <td>{names[k]}</td><td>{i?'On':'Off'}</td><td>{signed(v.net)}</td><td>{signed(v.drawdown)}</td>
        <td>{typeof v.trades==='number'?v.trades:v.trades.length}</td><td>{amount(v.expectancy)}</td></tr>))}</tbody>
    </table></div>
    {Object.entries(news.results).map(([k,r])=><div className="note" key={k}>
      <b>{names[k]}</b> · {r.candidates} candidate sessions · {r.covered} with news · {r.directional} scored · {r.candidates-r.covered} unknown · {r.excluded} excluded.
      {(r.stale>0||r.open>0)&&` Filtered: ${r.stale} missing marks, ${r.open} positions open.`}
      <p className="amber">{!r.excluded?'No exclusions. This period cannot show whether the filter helps.':
        'Coverage depends on the companies followed. Repeated signals may concern the same event. Treat differences as exploratory.'}</p>
      {!!r.excluded&&<details><summary>Review exclusions · first 20</summary>
        {r.exclusions.slice(0,20).map(x=><div className="flex" key={x.day+x.symbol}>{x.day} · {x.symbol} · {x.value}
          <NewsHistory symbol={x.symbol} at={x.day}/></div>)}</details>}
    </div>)}
  </section>
}

function Report({run,names}:{run:Run;names:Names}){
  const [held,setHeld]=useState(true)
  const part=held?run.heldout:run.training
  const {dates,results,benchmark,coverage,folds}=part
  const {data,config}=run
  const keys=Object.keys(results)
  const amount=(v:number|null)=>v===null?'—':cash(v)
  return <>
    <div className="flex spread report-nav">
      <div className="mode">
        <button className={held?'on':''} aria-pressed={held} onClick={()=>setHeld(true)}>Held-out test</button>
        <button className={!held?'on':''} aria-pressed={!held} onClick={()=>setHeld(false)}>Training</button>
      </div>
      <button className="link" onClick={()=>download(run)}><Download size={16}/>Export run</button>
    </div>
    <section className="card table-card report">
      <div className="section-head"><h2>{held?'Held-out':'Training'} performance</h2>
        <small>{date(dates[1],true)} – {date(dates.at(-1)!,true)} · {dates.length-1} sessions</small></div>
      <div className="scroll"><table className="compare-table">
        <thead><tr><th>{config.universe} · {cash(config.capital,0)}</th>{keys.map(k=><th key={k}>{names[k]}</th>)}<th>Nifty 50</th></tr></thead>
        <tbody>
          <tr><td>Net return</td>{[...keys.map(k=>results[k]),benchmark].map((r,i)=>
            <td key={i} className={tone(r.net)}><b>{signed(r.net)}</b></td>)}</tr>
          <tr><td>Max drawdown</td>{[...keys.map(k=>results[k]),benchmark].map((r,i)=><td key={i}>{signed(r.drawdown)}</td>)}</tr>
          <tr><td>Final equity</td>{[...keys.map(k=>results[k]),benchmark].map((r,i)=><td key={i}>{cash(r.equity.at(-1)!)}</td>)}</tr>
          {Object.entries({
            'Closed trades':(r:Result)=>r.trades.length,'Win rate':(r:Result)=>r.winRate===null?'—':num(r.winRate)+'%',
            'Profit factor':(r:Result)=>r.factor===null?'—':num(r.factor),
            'Average win':(r:Result)=>amount(r.avgWin),'Average loss':(r:Result)=>amount(r.avgLoss),
            'Expectancy / trade':(r:Result)=>amount(r.expectancy),
          }).map(([label,format])=><tr key={label}><td>{label}</td>{keys.map(k=><td key={k}>{format(results[k])}</td>)}<td>—</td></tr>)}
        </tbody>
      </table></div>
      <div className="note">
        {held&&<>Walk-forward picks the higher prior return before each of three test windows. Existing holdings keep their exits.<br/></>}
        {run.training.paused+run.heldout.paused>0&&<div className="amber">Low data coverage paused new entries for {run.training.paused} training and {run.heldout.paused} test sessions.</div>}
        Nifty 50 tracks the price index from the previous close. Trading statistics use closed trades after estimated charges.
        {keys.some(k=>!results[k].trades.length)&&<b> A portfolio with no trades provides no performance evidence.</b>}
      </div>
    </section>
    {held&&<ExitReport study={run.heldout.exits} names={names}/>}
    {held&&run.heldout.news&&<NewsComparison part={run.heldout} names={names}/>}
    <Equity key={String(held)} part={part} names={names}/>
    {part.study&&run.ranking&&<ScoreStudy study={part.study} ranking={run.ranking}/>}
    <Exposure part={part} names={names} rules={run.conditions}/>
    {!!folds.length&&<section className="card table-card report">
      <div className="section-head"><h2>Walk-forward selections</h2></div>
      <div className="scroll"><table><thead><tr>
        <th>Trained through</th>{config.strategies.map(k=><th key={k}>{names[k]}</th>)}<th>Selected</th><th>Test window</th><th>Window return</th>
      </tr></thead><tbody>{folds.map(f=><tr key={f.start}><td>{date(f.through,true)}</td>
        {config.strategies.map(k=><td key={k}>{signed(f.returns[k])}</td>)}<td>{names[f.leader]}</td>
        <td>{date(f.start,true)} – {date(f.end,true)}</td><td>{f.net===null?'—':signed(f.net)}</td></tr>)}</tbody></table></div>
      <div className="note">Selection uses cumulative returns through the preceding close. Each window adds more history. Trying many rules on the same test dates can overstate performance.</div>
    </section>}
    <section className="card report">
      <div className="section-head"><h2>Data coverage</h2><small>{run.version} · Snapshot {date(run.snapshot,true)}</small></div>
      <div className="note">
        <b>{Math.min(...coverage)}–{Math.max(...coverage)} of {data.universeSize}</b> stocks had {data.warmup} consecutive sessions of usable history.
        {' '}{part.paused} sessions paused new entries below 80% coverage. {data.historical?'Dated membership lists supplied.':'Today’s constituents introduce survivorship bias.'}
        {config.strategies.includes('earnings')&&<> {data.events} dated earnings events across the run. Event coverage may be incomplete.</>}
        <br/>{data.shocks.length} possible corporate actions in the full lookback. Price jumps of 30% or more reset history. Verify splits and distributions before interpreting results.
        {!!data.shocks.length&&<div>{data.shocks.map(([s,d])=>`${s} · ${date(d,true)}`).join(' / ')}</div>}
        {keys.filter(k=>results[k].stale>0).map(k=><div className="amber" key={k}>{names[k]}: {results[k].stale} missing position marks carried forward · {results[k].open.length} unclosed at period end.</div>)}
        <br/>Data ID {data.fingerprint.slice(0,12)} · Export includes the settings, daily values and simulated fills for both periods.
      </div>
    </section>
    <Ledger key={String(held)} results={results} names={names}/>
  </>
}

function Exposure({part,names,rules}:{part:Period;names:Names;rules:Run['conditions']}){
  const keys=Object.keys(part.results)
  const [key,choose]=useState(keys[0])
  const current=part.results[key]??part.results[keys[0]]
  const buckets=Object.keys(current.byCondition) as ConditionLabel[]
  const missing=part.conditions.filter(r=>r.score===null).length
  return <section className="card table-card report exposure" aria-label="Market condition comparison">
    <div className="section-head"><h2>Market conditions at entry</h2>
      <select aria-label="Strategy for market conditions" value={part.results[key]?key:keys[0]} onChange={e=>choose(e.target.value)}>
        {keys.map(k=><option key={k} value={k}>{names[k]}</option>)}</select>
    </div>
    <div className="scroll"><table>
      <thead><tr><th>Entry policy</th><th>Net return</th><th>vs unfiltered</th><th>Max drawdown</th><th>Closed trades</th></tr></thead>
      <tbody>{([['Unfiltered',current],['Scale by condition',current.policies.scaled],['Bullish only',current.policies.bullish]] as const)
        .map(([label,r])=>{
          const change=r.net-current.net
          return <tr key={label}><td>{label}</td><td className={tone(r.net)}>{signed(r.net)}</td>
            <td className={tone(change)}>{label==='Unfiltered'?'—':`${change>0?'+':''}${num(change)} pp`}</td>
            <td>{signed(r.drawdown)}</td><td>{typeof r.trades==='number'?r.trades:r.trades.length}</td></tr>
        })}</tbody>
    </table></div>
    <div className="note">Scaling uses the full risk and allocation limits in bullish conditions, half in sideways conditions and no new entries in bearish conditions.
      Bullish only skips sideways entries too. Both pause on insufficient data and keep existing exits. Differences are in percentage points (pp).
      {missing>0&&<div className="amber">{missing} of {part.conditions.length} sessions had insufficient condition data.</div>}
      {Object.entries(current.policies).map(([policy,r])=>r.stale>0&&<div className="amber" key={policy}>
        {policy==='scaled'?'Scaled':'Bullish only'}: {r.stale} missing marks carried forward · {r.open} unclosed positions.</div>)}
    </div>
    <div className="scroll"><table>
      <thead><tr><th>Unfiltered entries</th><th>Sessions</th><th>Closed trades</th><th>Win rate</th><th>Mean P&L</th><th>Total P&L</th></tr></thead>
      <tbody>{buckets.map(label=>{
        const r=current.byCondition[label]
        return <tr key={label}><td>{label}</td><td>{part.conditions.filter(c=>c.label===label).length}</td><td>{r.trades}</td>
          <td>{r.winRate===null?'—':num(r.winRate)+'%'}</td><td>{r.expectancy===null?'—':cash(r.expectancy)}</td>
          <td className={tone(r.pnl)}>{r.trades?cash(r.pnl):'—'}</td></tr>
      })}</tbody>
    </table></div>
    <div className="note">{rules.version} · Each trade uses the prior close’s condition. The two filtered portfolios simulate cash and sizing independently.
      {key==='walk'&&part.results.walk&&' Both reuse the unfiltered walk-forward selections.'}
      {!rules.historical&&' Breadth uses current Nifty 500 membership, which introduces survivorship bias.'}
      {' '}Export the run for daily readings. Small samples can be misleading.</div>
  </section>
}

function Equity({part,names}:{part:Period;names:Names}){
  const [hover,point]=useState<number>()
  const series:Record<string,Curve>={...part.results,index:part.benchmark}
  const values=Object.values(series).flatMap(r=>r.equity)
  const low=Math.min(...values),span=Math.max(1,Math.max(...values)-low)
  const end=part.dates.length-1,at=hover??end
  const x=(i:number)=>1000*i/end
  const y=(n:number)=>190-180*(n-low)/span
  return <section className="card report">
    <div className="section-head"><h2>Portfolio equity</h2><small>{date(part.dates[at],true)}</small></div>
    <div className="equity">
      <div className="flex">{Object.keys(series).map((key,i)=><span key={key}>
        <i style={{background:key==='index'?colors[3]:colors[i]}}/>{names[key]} <b>{cash(series[key].equity[at],0)}</b></span>)}</div>
      <div className="equity-plot">
      <div className="equity-scale">{[1,.75,.5,.25,0].map(f=><span key={f}>{cash(low+span*f,0)}</span>)}</div>
      <svg width="100%" height="200" viewBox="0 0 1000 200" preserveAspectRatio="none" role="img" aria-label="Simulated portfolio values in rupees by session"
        onPointerLeave={()=>point(undefined)} onPointerMove={e=>{
          const box=e.currentTarget.getBoundingClientRect()
          point(Math.max(0,Math.min(end,Math.round((e.clientX-box.left)/box.width*end))))
        }}>
        {[10,55,100,145,190].map(n=><path key={n} d={`M0 ${n}H1000`} stroke="#e8e9f0"/>)}
        {Object.entries(series).map(([key,r],i)=><polyline key={key} points={r.equity.map((v,j)=>`${x(j)},${y(v)}`).join(' ')}
          fill="none" stroke={key==='index'?colors[3]:colors[i]} strokeWidth="2" vectorEffect="non-scaling-stroke"
          strokeDasharray={key==='index'?'6 5':key==='walk'?'3 4':undefined}/>)}
        {hover!==undefined&&<path d={`M${x(at)} 0V200`} stroke="#8a91a1" vectorEffect="non-scaling-stroke"/>}
      </svg>
      <div className="flex spread"><small>{date(part.dates[0],true)}</small><small>{date(part.dates[end],true)}</small></div>
      </div>
    </div>
  </section>
}

function Ledger({results,names}:{results:Period['results'];names:Names}){
  const [key,choose]=useState(Object.keys(results)[0]),[limit,show]=useState(20)
  const result=results[key]
  return <section className="card table-card report">
    <div className="section-head"><h2>Simulated exits</h2>
      <select aria-label="Portfolio trades" value={key} onChange={e=>{choose(e.target.value);show(20)}}>
        {Object.keys(results).map(k=><option key={k} value={k}>{names[k]}</option>)}</select>
    </div>
    {!result.trades.length?<div className="empty">No completed trades in this period.</div>:<div className="scroll"><table>
      <thead><tr>{['Stock','Signal','Condition','From','To','Qty','Entry','Exit','Reason','Charges','Net P&L'].map(label=><th key={label}>{label}</th>)}</tr></thead>
      <tbody>{result.trades.slice(-limit).reverse().map(t=><tr key={t.start+t.symbol}>
        <td>{t.symbol}</td><td>{date(t.signal,true)}</td><td>{t.condition}</td><td>{date(t.start,true)}</td><td>{date(t.end,true)}</td>
        <td>{t.qty}</td><td>{cash(t.entry)}</td><td>{cash(t.exit)}</td><td>{t.reason}</td>
        <td>{cash(t.fees)}</td><td className={tone(t.pnl)}>{cash(t.pnl)}</td>
      </tr>)}</tbody>
    </table></div>}
    {limit<result.trades.length&&<button className="link more" onClick={()=>show(limit+50)}>Show more</button>}
    <div className="note">{result.skipped} signals skipped for cash, risk or holding limits. Slippage is included in prices.</div>
  </section>
}
