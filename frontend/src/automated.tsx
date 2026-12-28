import {useEffect,useRef,useState,type FormEvent,type ReactNode} from 'react'
import {Download,Pause,Play,Plus,Radar,Square,Trash2} from 'lucide-react'
import {api,cash,date,signed,tone,universes,type Data} from './lib'
import {fields,type Options} from './comparison'
import {Metrics} from './trading'
import {NewsBadge,NewsHistory} from './news'
import {active,changeText,ExitFields,policy,values,type Levels,type Rule} from './exits'

type Plan=Levels & {symbol:string;day:string;due:string;entry:number;stop:number;target:number;qty:number;budget:number;risk:number}
type Lot=Levels & {symbol:string;start:string;marked:string;entry:number;stop:number;target:number;qty:number;mark:number;age:number;buyFee:number}
type Entry={at:string;kind:string;symbol?:string;day?:string;due?:string;qty?:number;entry?:number;price?:number;fee?:number;
  pnl?:number;reason?:string;ambiguous?:boolean;previous?:number;stop?:number;timeout?:number;remaining?:number}
type Account={id:string;name:string;active:boolean;stopped?:string;current:boolean;version:string;last:string;plans:Plan[];book:Record<string,Lot>;
  equity:number;cash:number;realized:number;unrealized:number;events:Entry[];stale:string[];
  config:{universe:string;capital:number;slots:number;days:number;risk:number;allocation:number;brokerage:number;slippage:number;exitRule?:Rule};
  daily:{day:string;equity:number;pnl:number;stale:string[]}[]}
type Accounts={rev:number;accounts:Account[]}
const inputs=fields.filter(([key])=>key!=='training')
const mode=(a:Account)=>a.stopped?'Stopped':!a.current?'Version locked':a.active?'Running':'Paused'

function Setup({busy,start}:{busy:boolean;start:(payload:object)=>void}){
  const [options,load]=useState<Options>(),[error,fail]=useState('')
  const [strategy,choose]=useState('baseline')
  useEffect(()=>{api<Options>('strategies').then(load).catch(e=>fail(e.message))},[])
  function submit(e:FormEvent<HTMLFormElement>){
    e.preventDefault()
    const form=new FormData(e.currentTarget)
    start({action:'start',strategy,universe:form.get('universe'),exitRule:values(form),
      ...Object.fromEntries(inputs.map(([key])=>[key,Number(form.get(key))]))})
  }
  return <form className="card test comparison forward-form" onSubmit={submit}>
    <div className="flex"><Radar size={19} className="purple"/><h2>New paper portfolio</h2></div>
    <fieldset disabled={busy}>
      <label>Strategy<select value={strategy} onChange={e=>choose(e.target.value)}>
        {options?.strategies.map(s=><option key={s.id} value={s.id} disabled={!s.available}>
          {s.name}{!s.available?' · No timestamps':''}</option>)}</select></label>
      <label>Universe<select name="universe">{universes.map(n=><option key={n}>Nifty {n}</option>)}</select></label>
      <p>{options?.strategies.find(s=>s.id===strategy)?.rule} All entries require a close above the 50-day average.</p>
    </fieldset>
    <fieldset disabled={busy}>
      {inputs.map(([name,label,value,min,max,step])=><label key={name}>{label}
        <input type="number" required {...{name,min,max,step}} defaultValue={value}/></label>)}
      {options&&<ExitFields params={options.exitParams}/>}
    </fieldset>
    <div className="compare-action">
      <p>Settings are fixed for each portfolio. Plans saved before 9:15 AM IST apply to that session only.
        Gaps can exceed your risk limit. You can pause at any time.</p>
      <button className="btn primary" disabled={busy||!options}><Play size={15}/>Start simulation</button>
    </div>
    {error&&<p className="negative">{error}</p>}
  </form>
}

function Performance({accounts,selected,select}:{accounts:Account[];selected:string;select:(id:string)=>void}){
  const [monthly,period]=useState(false),[when,pick]=useState('')
  const key=(day:string)=>monthly?day.slice(0,7):day
  const dates=[...new Set(accounts.flatMap(a=>a.daily.map(d=>key(d.day))))].sort().reverse()
  const current=dates.includes(when)?when:dates[0]
  return <section className="card table-card report forward-report">
    <div className="section-head"><h2>Portfolio comparison</h2>
      <div className="flex">
        <div className="mode">{['Daily','Monthly'].map((label,i)=><button key={label} className={monthly===!!i?'on':''}
          aria-pressed={monthly===!!i} onClick={()=>{period(!!i);pick('')}}>{label}</button>)}</div>
        {!!dates.length&&<select aria-label="Performance period" value={current} onChange={e=>pick(e.target.value)}>
          {dates.map(d=><option key={d} value={d}>{monthly?d:date(d,true)}</option>)}</select>}
      </div>
    </div>
    <div className="scroll"><table className="compare-table"><thead><tr>
      <th>Portfolio</th><th>Status now</th><th>Closing equity</th><th>Period P&amp;L</th><th>Period return</th><th>Since start</th>
    </tr></thead><tbody>{accounts.map((a,i)=>{
      const rows=a.daily.filter(d=>key(d.day)===current),first=rows[0],last=rows[rows.length-1]
      const base=first&&first.equity-first.pnl
      const net=last&&last.equity-base
      return <tr key={a.id} className={a.id===selected?'chosen':''}>
        <td><button className="link" aria-pressed={a.id===selected} onClick={()=>select(a.id)}>#{i+1} {a.name}</button>
          <small>{a.config.universe} · {cash(a.config.capital,0)} · {policy(a.config.exitRule,a.config.days)}</small></td>
        <td><span className={'tag '+(a.active&&a.current?'positive':'amber')}>{mode(a)}</span></td>
        <td>{last?cash(last.equity):'—'}{rows.some(r=>r.stale.length)&&<small className="amber">Stale marks</small>}</td>
        <td className={tone(net)}>{last?cash(net):'—'}</td>
        <td className={tone(net)}>{base?signed(100*net/base):'—'}</td>
        <td>{last?signed(100*(last.equity/a.config.capital-1)):'—'}</td>
      </tr>
    })}</tbody></table></div>
    <div className="note">Select a portfolio to inspect its latest plans and ledger. Returns use recorded closes after estimated costs. A dash means no close was recorded for the period.</div>
  </section>
}

function Table({title,columns,children}:{title:string;columns:string[];children:ReactNode}){
  return <section className="card table-card report"><div className="section-head"><h2>{title}</h2></div>
    <div className="scroll forward-scroll"><table><thead><tr>{columns.map(c=><th key={c}>{c}</th>)}</tr></thead>
      <tbody>{children}</tbody></table></div></section>
}

function Detail({a,index,busy,change,fail}:{a:Account;index:number;busy:boolean;change:(payload:object)=>void;fail:(e:string)=>void}){
  const c=a.config,lots=Object.values(a.book)
  const dialog=useRef<HTMLDialogElement>(null)
  const [action,confirm]=useState<'stop'|'delete'>()
  useEffect(()=>{
    if(action)dialog.current?.showModal()
  },[action])
  async function download(){
    try{
      const file=await api<Account>('automated?symbol='+a.id)
      const link=document.createElement('a')
      link.href=URL.createObjectURL(new Blob([JSON.stringify(file,null,2)],{type:'application/json'}))
      link.download=`paper-${a.id.slice(0,8)}-${a.last||'new'}.json`
      link.click();URL.revokeObjectURL(link.href)
    }catch(e){fail((e as Error).message)}
  }
  return <>
    <section className="card test forward-detail">
      <div className="flex spread"><h2>#{index} {a.name} · {c.universe}</h2>
        <div className="actions"><button className="link" onClick={download}><Download size={16}/>Export ledger</button>
          {a.current&&!a.stopped&&<button className="btn" disabled={busy} onClick={()=>change({id:a.id,action:a.active?'pause':'resume'})}>
            {a.active?<Pause size={15}/>:<Play size={15}/>}{a.active?'Pause':'Resume'}</button>}
          {!a.stopped&&<button className="btn" disabled={busy} onClick={()=>confirm('stop')}><Square size={15}/>Stop</button>}
          <button className="btn negative" disabled={busy} onClick={()=>confirm('delete')}><Trash2 size={15}/>Delete</button>
        </div>
      </div>
      <p>{mode(a)} · {a.last?'Through '+date(a.last,true):a.stopped?'No recorded closes':'Waiting for the next eligible close'} · {cash(c.capital)} starting cash
        {' '}· {c.risk}% risk · {c.allocation}% per stock · {lots.length}/{c.slots} held · {c.slippage} bps per side · {cash(c.brokerage)} brokerage</p>
      <p><b>Exit: {policy(c.exitRule,c.days)}</b>{c.exitRule&&` · ${c.days} sessions before any extension · 2R target`}</p>
      <small>{a.version} · {a.stopped?`Stopped ${date(a.stopped.slice(0,10),true)} at ${a.stopped.slice(11,16)} IST. Final balances are frozen.`
        :a.current?'Pausing freezes lots and suspends plans. Resume before the open to keep pending plans.':'Rules changed. Start a new simulation to continue testing.'}</small>
      {!!a.stale.length&&<p className="amber">Last known prices retained for {a.stale.join(', ')}.{!a.stopped&&' New plans held until marks are current.'}</p>}
    </section>
    {action&&<dialog ref={dialog} aria-labelledby="portfolio-confirm" onCancel={()=>confirm(undefined)}>
      <div className="dialog-head"><h2 id="portfolio-confirm">{action==='stop'?'Stop':'Delete'} paper portfolio?</h2></div>
      <div className="dialog-body">
        <b>#{index} {a.name} · {c.universe} · {cash(c.capital)} starting cash</b>
        <p>{action==='stop'
          ?'This ends the simulation permanently and cancels pending plans. Open lots stay at their last recorded prices. You can still compare results and export the ledger.'
          :'This permanently removes this simulation, its plans, lots and full ledger from Swingdesk. Export the ledger first if you want a copy. You cannot undo this in the app.'}</p>
        <div className="actions">
          <button className="btn" onClick={()=>confirm(undefined)}>Cancel</button>
          <button className="btn danger" disabled={busy} onClick={()=>{
            confirm(undefined);change({id:a.id,action,confirmed:true})
          }}>{action==='stop'?'Stop portfolio':'Delete portfolio'}</button>
        </div>
      </div>
    </dialog>}
    <Metrics values={[['Equity',cash(a.equity)],['Cash',cash(a.cash)],['Realized P&L',cash(a.realized),a.realized],['Unrealized P&L',cash(a.unrealized),a.unrealized]]}/>
    {a.plans.length>0&&<Table title={`${a.active&&a.current?'Saved':'Suspended'} plans · ${date(a.plans[0].due,true)}`}
      columns={['Stock','Max qty','Trigger','Stop','Target','Reserved','Risk budget']}>
      {a.plans.map(p=><tr key={p.symbol}><td>{p.symbol}<NewsBadge symbol={p.symbol}/></td><td>{p.qty}</td><td>{cash(p.entry)}</td>
        <td>{cash(p.stop)}</td><td>{cash(p.target)}<small>{active(c.exitRule,p)}</small></td><td>{cash(p.budget)}</td><td>{cash(p.risk)}</td></tr>)}
    </Table>}
    {lots.length>0&&<Table title={a.stopped?'Lots at stop':'Open simulated lots'} columns={['Stock','Entry date','Qty','Entry','Stop','Target','Mark','Sessions','Open P&L']}>
      {lots.map(l=><tr key={l.symbol}><td>{l.symbol}<NewsBadge symbol={l.symbol}/></td><td>{date(l.start,true)}</td><td>{l.qty}</td><td>{cash(l.entry)}</td>
        <td>{cash(l.stop)}</td><td>{cash(l.target)}<small>{active(c.exitRule,l)}</small></td><td>{cash(l.mark)} · {date(l.marked)}</td><td>{l.age} / {l.timeout??c.days}</td>
        <td>{cash((l.mark-l.entry)*l.qty-l.buyFee)}</td></tr>)}
    </Table>}
    <Table title="Activity · latest 50 events" columns={['Recorded (IST)','Event','Stock','Session','Qty','Price / trigger','Fees','Net P&L','Details']}>
      {[...a.events].reverse().map((e,i)=><tr key={i}>
        <td>{date(e.at.slice(0,10),true)} · {e.at.slice(11,19)}</td>
        <td>{e.kind} {e.ambiguous&&<span className="tag amber">Ambiguous</span>}</td>
        <td>{e.symbol||'—'}{e.symbol&&<NewsHistory symbol={e.symbol} at={e.kind==='Plan'||!e.day||e.at.slice(0,10)<e.day?e.at:e.day}/>}</td><td>{e.due||e.day||'—'}</td><td>{e.qty??'—'}</td>
        <td>{e.entry||e.price?cash((e.entry??e.price)!):'—'}</td><td>{e.fee!=null?cash(e.fee):'—'}</td>
        <td>{e.pnl!=null?cash(e.pnl):'—'}</td><td>{e.reason||'—'}{changeText(e)}{e.remaining!=null?` · ${e.remaining} left`:''}</td></tr>)}
    </Table>
  </>
}

export function Automated({data}:{data:Data}){
  const [state,set]=useState<Accounts>(),[error,fail]=useState(''),[busy,wait]=useState(false)
  const [selected,select]=useState(''),[adding,add]=useState(false)
  const accounts=state?.accounts||[],account=accounts.find(a=>a.id===selected)||accounts[0]
  useEffect(()=>{
    let active=true
    api<Accounts>('automated').then(next=>{if(active)set(old=>old&&old.rev>next.rev?old:next)})
      .catch(e=>{if(active)fail(e.message)})
    return ()=>{active=false}
  },[data.status.rev,data.status.marketRev])
  async function change(payload:object){
    wait(true);fail('')
    try{
      const next=await api<Accounts>('automated',{...payload,rev:state!.rev})
      set(next)
      if(next.accounts.length>accounts.length){select(next.accounts[next.accounts.length-1].id);add(false)}
    }catch(e){fail((e as Error).message)}
    finally{wait(false);window.dispatchEvent(new Event('swingdesk:refresh'))}
  }
  return <>
    <div className="card test forward-detail">
      <div className="flex spread"><span className="tag purple">Simulation only · {accounts.length?`${accounts.filter(a=>a.active&&a.current).length} running`:'Off'}</span>
        {!!account&&<button className="btn" onClick={()=>{add(!adding);fail('')}} disabled={busy}>{!adding&&<Plus size={15}/>}{adding?'Cancel':'New portfolio'}</button>}</div>
      <p>Test strategies with virtual cash at each completed close. No broker orders or changes to your manual journals.
        {!data.desk.auto&&<b className="amber"> Auto-scan is off. Run a closing scan manually to advance portfolios.</b>}</p>
      <details><summary>How fills work</summary><p>Plans expire after one trading session. Buys use the higher of the open or trigger, plus slippage.
        A gap to the target skips entry. If a low could precede entry, the trade is skipped and flagged. For open positions,
        gaps use the open and conflicting levels use the stop. Time exits use the close. Estimated fees and slippage apply on both sides.</p></details>
    </div>
    {error&&<div className="banner caution" role="alert">{error}</div>}
    {!state&&!error&&<p>Loading simulations…</p>}
    {state&&(!account||adding)&&<Setup busy={busy} start={change}/>}
    {account&&<>
      <Performance accounts={accounts} selected={account.id} select={select}/>
      <Detail key={account.id+':'+state!.rev} a={account} index={accounts.indexOf(account)+1} busy={busy} change={change} fail={fail}/>
    </>}
  </>
}
