import {useEffect,useRef,useState,type FormEvent} from 'react'
import {ChevronRight,Save} from 'lucide-react'
import {api,cash,date,num,signed,sum,tone,universes} from './lib'
import type {Options} from './comparison'
import {BookmarkButton,Name,type Props} from './research'
import {CompanyNews,NewsHistory} from './news'
import {active,ExitFields,policy,values,type Levels,type Rule} from './exits'

type Config={strategy:string;universe:string;sectorLimit:number;correlation:number;exitRule?:Rule;avoidEvents?:string}
type Plan=Levels & {symbol:string;sector:string;setup:string;price:number;score:number;volatility:number;turnover:number;
  relative:number;points:number;entry:number;limit:number;stop:number;first:number;target:number;upside:number;
  qty:number|null;cost:number|null;loss:number|null;ratio:number;
  history:{start:string;end:string;count:number;insufficient:boolean;win:number|null;mean:number|null}}
type Review={status:string;matches:{name:string;price:number;qty:number;pnl:number|null;remaining?:number;exitRule?:Rule;days?:number}[]}
type List={id:string;saved?:string;eligible:true;config:Config;day:string;due:string;condition:string;version:string;scale:number;rule:string;
  cash:number|null;limits:{risk:number;allocation:number;capital:number};plans:Plan[];reason:string}
type Report={rev:number;config:Config;result:List|{eligible:false;reason:string};frozen:List|null;
  history:{day:string;id:string;saved:string}[];review:Record<string,Review>}

function Sizing({list}:{list:List}){
  const {cash:available,limits,plans,scale}=list
  if(available==null)return <p className="amber">No capital set for this list. Set capital in Sizing settings to calculate quantities and planned losses.</p>
  const planned=sum(plans,x=>x.cost||0)
  const loss=sum(plans,x=>x.loss||0)
  return <div>
    <p>Actual book · {cash(available)} available · <b>{cash(planned)} planned</b> · {cash(available-planned)} unallocated</p>
    {plans.length>0&&<p>Risk limit per trade: <b>{cash(limits.capital*limits.risk*scale/100)}</b> ({cash(limits.capital)} × {limits.risk}% × {scale*100}%).
      {' '}Combined planned loss: {cash(loss)}.</p>}
  </div>
}

function Candidate({plan:x,rank,list,review,props,archive}:{plan:Plan;rank:number;list:List;review?:Review;props:Props;archive:boolean}){
  const {data,open,save}=props,s=data.companies[x.symbol],h=x.history
  const rule=list.config.exitRule
  return <article className="card pick">
    <div className="flex spread">
      <div className="flex"><span className="count">{rank}</span>
        {s?<button onClick={()=>open({kind:'detail',symbol:s.symbol})}><Name s={s}/></button>:<b>{x.symbol}</b>}
        {s&&<BookmarkButton s={s} data={data} save={save}/>}
      </div>
      <div className="flex"><span className="tag purple">{x.setup}</span>
        <b className="positive">{signed(x.upside)} to target</b>
        {s&&<button className="link" onClick={()=>open({kind:'detail',symbol:s.symbol})}>
          {archive?'Latest stock details':'Stock details'}<ChevronRight size={15}/></button>}</div>
    </div>
    <p>{x.sector} · {list.config.strategy==='broad'?'Broad':'Setup'} score {x.score}/100 ·
      {' '}{x.relative>=0?'+':''}{num(x.relative)} pp vs Nifty 50 over 20 sessions · ₹{num(x.turnover,1)} cr median turnover · Volatility {x.volatility}/100</p>
    <div className="pick-levels">
      <div><small>Trigger</small><b>{cash(x.entry)}</b></div>
      <div><small>Max entry</small><b>{cash(x.limit)}</b></div>
      <div><small>Stop</small><b className="negative">{cash(x.stop)}</b></div>
      <div><small>Final target</small><b className="positive">{cash(x.target)}</b></div>
      <div><small>Net reward/risk</small><b>{num(x.ratio)} : 1</b></div>
      <div><small>Shares</small><b>{x.qty==null?'Unsized':num(x.qty,0)}</b></div>
      <div><small>Planned loss</small><b>{x.loss==null?'—':cash(x.loss)}</b></div>
    </div>
    <small>Exit: {policy(rule)}{rule&&` · ${active(rule,x)||'Adjust after each close'} · ${rule.extend?'7 sessions before extension':'7 sessions'}`}</small>
    {!archive&&<CompanyNews symbol={x.symbol} compact/>}
    {list.saved&&<NewsHistory symbol={x.symbol} at={list.saved}/>}
    {archive&&<div className="sources"><b>{review?.status||'Awaiting the completed session'}</b>
      {review&&<p>{review.matches.length?'Independent paper activity':'No matching paper purchases.'}</p>}
      {review?.matches.map((v,i)=><p key={i}>{v.name} · {v.qty} shares at {cash(v.price)}
        {v.exitRule&&` · ${policy(v.exitRule,v.days)}`}{v.remaining!=null&&` · ${v.remaining} open`}
        {v.pnl!=null&&<> · Realized <b className={tone(v.pnl)}>{cash(v.pnl)}</b></>}</p>)}</div>}
    <details>
      <summary>Plan &amp; evidence <span>{h.count} historical trades{h.insufficient?' · Insufficient evidence':''}</span></summary>
      <div className="pick-notes">
        <div><b>Why this setup</b>
          <p>{list.rule} Closed above its 50-day average and passed the turnover and exposure checks.</p>
          <p>Close {cash(x.price)} · Rank score {num(x.points,1)}/100. Use only on {date(list.due,true)}.
          Skip if the opening gap or slippage takes entry above {cash(x.limit)}, the stop may precede the trigger, or the trigger is missed.</p>
          <p>First checkpoint {cash(x.first)}. {rule?'Levels assume a trigger fill with slippage. Recheck after a gap.':'Model exit at stop, final target or session seven’s close.'}
            {x.cost!=null&&` Budget at maximum entry: ${cash(x.cost)} including fees.`} Gaps can exceed planned loss.</p></div>
        <div><b>Same stock and chart setup</b>
          <p>{date(h.start,true)} – {date(h.end,true)} · {h.count} closed trades.
            {h.mean!=null&&h.win!=null&&<> Win rate {num(h.win,1)}% · Mean net return <b className={tone(h.mean)}>{signed(h.mean)}</b>.</>}</p>
          <p>Includes estimated NSE charges, 5 bps slippage per side and ₹0 brokerage. This sample ignores portfolio limits and the daily ranking.
            {h.insufficient&&<span className="amber"> Fewer than 20 trades. Evidence is limited.</span>}</p></div>
      </div>
    </details>
  </article>
}

export function Shortlist(props:Props){
  const {status,desk}=props.data
  const [options,setOptions]=useState<Options>(),[report,show]=useState<Report>()
  const [selected,select]=useState(''),[error,fail]=useState(''),[busy,wait]=useState(false)
  const [notice,notify]=useState(''),[reload,retry]=useState(0)
  const request=useRef(0)
  useEffect(()=>{
    const id=++request.current
    fail('');wait(true)
    Promise.all([api<Report>('shortlist'+(selected?'?symbol='+selected:'')),api<Options>('strategies')])
      .then(([r,o])=>{if(id===request.current){show(r);setOptions(o)}})
      .catch(e=>{if(id===request.current){show(undefined);fail(e.message)}})
      .finally(()=>{if(id===request.current)wait(false)})
    return ()=>{request.current++}
  },[selected,status.marketRev,status.rev,status.researchRev,status.afterOpen,status.today,desk.rev,reload])
  async function submit(e:FormEvent<HTMLFormElement>){
    e.preventDefault()
    const fields=new FormData(e.currentTarget)
    const config={strategy:fields.get('strategy'),universe:fields.get('universe'),exitRule:values(fields),avoidEvents:fields.get('avoidEvents'),
      sectorLimit:Number(fields.get('sectorLimit')),correlation:Number(fields.get('correlation'))}
    const id=++request.current
    wait(true);fail('');notify('')
    try{
      const r=await api<Report>('shortlist',{config,rev:report!.rev,deskRev:desk.rev,marketRev:status.marketRev})
      if(id!==request.current)return
      show(r);notify(r.result.eligible?'Settings and shortlist saved.':'Settings saved for the next eligible close.')
    }catch(e){if(id===request.current)fail((e as Error).message)}
    finally{if(id===request.current)wait(false)}
  }
  function navigate(value:string){show(undefined);select(value);notify('')}
  const warning=error&&<div className="banner caution" role="alert">{error}
    <button className="link" onClick={()=>{navigate('');retry(n=>n+1)}}>Reload</button></div>
  if(!report||!options)return warning||<p>Checking the latest close…</p>
  const {history,frozen}=report,r=frozen||report.result,config=r.eligible?r.config:report.config
  const rule=(id:string)=>options.strategies.find(s=>s.id===id)
  const saved=r.eligible?history.find(h=>h.id===r.id):undefined
  const completed=history.filter(h=>h.day<props.data.market.date)
  const previous=completed[completed.findIndex(h=>h.id===selected)+1]
  return <>
    {warning}
    <section className="card test shortlist">
      <h2>{selected?'Saved shortlist':frozen?'Today’s saved shortlist':'Next session'} {r.eligible&&<>· {date(r.due,true)}</>}</h2>
      {!selected&&!frozen?<form key={report.rev} onSubmit={submit} onChange={()=>notify('')}>
        <fieldset disabled={busy}>
          <label>Strategy<select name="strategy" defaultValue={config.strategy}>
            {options.strategies.map(s=><option key={s.id} value={s.id} disabled={!s.available}>{s.name}</option>)}</select></label>
          <label>Universe<select name="universe" defaultValue={config.universe}>
            {universes.map(n=><option key={n}>Nifty {n}</option>)}</select></label>
          <label>Max per sector<select name="sectorLimit" defaultValue={config.sectorLimit}>
            {[1,2,3,4,5].map(n=><option key={n}>{n}</option>)}</select></label>
          <label>Block correlation ≥<select name="correlation" defaultValue={config.correlation}>
            {[60,70,80,90,0].map(n=><option key={n} value={n}>{n?(n/100).toFixed(2):'Off'}</option>)}</select></label>
          <ExitFields params={options.exitParams} initial={config.exitRule}/>
          <label>Exclude during hold<select name="avoidEvents" defaultValue={config.avoidEvents||''}>
            <option value="">No exclusions</option><option value="Results">Results</option><option value="All">All scheduled events</option></select></label>
          <button className="btn primary"><Save size={16}/>{r.eligible?'Apply & save':'Save settings'}</button>
        </fieldset>
      </form>:selected?<button className="link" onClick={()=>navigate('')}>Return to latest</button>
        :<p>Plans are frozen at the open. Trigger checks use the completed daily candle. You can change the list after the next close.</p>}
      {notice&&<small role="status" className="positive">{notice}</small>}
      {r.eligible&&<>
        <div className="flex spread"><b>{r.plans.length} of 5 · {rule(config.strategy)?.name} · {config.universe}</b>
          <span>{r.condition} · {r.scale*100}% of sizing limits</span></div>
        <Sizing list={r}/>
        {config.avoidEvents&&<small>Excluded: {config.avoidEvents==='All'?'all scheduled events':'results'} in the next {7+(config.exitRule?.extend||0)} sessions. Check the latest calendar before entry.</small>}
        <details><summary>Selection rules &amp; costs</summary>
          <p>{r.rule} Requires a close above the 50-day average and ₹5 crore median daily turnover.
            Scores combine setup or broad score, relative performance, volatility, liquidity and net reward/risk.
            Max {config.sectorLimit} per sector · {config.correlation?`Exclude 20-session return correlations ≥ ${config.correlation/100}`:'Correlation filter off'}.
            Limits include actual holdings and higher-ranked plans. A lower sector limit reduces exposure to stocks that may move together.</p>
          <p>Risk {r.limits.risk}% · Allocation {r.limits.allocation}% per stock before market scaling.
            Allocation is a ceiling. Share counts round down to stay within the cash, allocation and risk limits.
            Size, loss and net reward/risk use the maximum entry with estimated delivery fees and 5 bps exit slippage, ₹0 brokerage.
            Target upside uses the trigger plus 5 bps before fees. It is not an expected return.</p>
          {config.exitRule&&<p>The policy changes historical exits. Ranking keeps the original entry signals and final target.
            Partial reward/risk uses both sales where quantities allow. Stop updates apply from the next session.</p>}
          <small>{r.version}</small></details>
        <small>Signal: {date(r.day,true)} close · {saved?`Saved ${date(saved.saved.slice(0,10),true)} at ${saved.saved.slice(11,16)} IST`:'Current preview · Apply & save to keep this version'}.
          {' '}Research only. No live triggers or orders. Check prices with your broker.</small>
      </>}
    </section>
    {(!r.eligible||!r.plans.length)&&<section className="card test shortlist"><h2>No new candidates</h2>
      <p>{r.reason}</p></section>}
    {r.eligible&&r.plans.map((x,i)=><Candidate key={r.id+x.symbol} plan={x} rank={i+1} list={{...r,saved:r.saved||saved?.saved}}
      review={report.review[x.symbol]} props={props} archive={!!selected||!!frozen}/>)}
    {previous&&<button className="link" disabled={busy} onClick={()=>navigate(previous.id)}>
      Review {date(previous.day,true)} close · {previous.saved.slice(11,16)} IST</button>}
  </>
}
