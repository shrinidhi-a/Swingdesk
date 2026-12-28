import {useState} from 'react'
import {cash,date,num,signed,tone} from './lib'

export type Rule=Record<string,number>
export type Params=Record<string,[number,number,number,boolean]>
export type Levels={entry:number;stop:number;partialAt?:number;partialQty?:number;threshold?:number;atrDistance?:number;
  sold?:number;timeout?:number;weak?:boolean;declines?:number}
const rules:Record<string,[string,string,string,string]>={
  trail:['Trailing stop','Distance (%)','%','Raise the stop to this percentage below each close.'],
  partial:['Partial profit','Sell at 1R (%)','%','Sell this share of the lot at 1R, rounded down. Keep the original stop and final target.'],
  breakeven:['Breakeven','Gain required (R)','R','After a qualifying close, raise the stop to the fill price. Fees and gaps can still cause a loss.'],
  atr:['ATR trail','ATR multiple','×','Raise the stop using the closing price minus a multiple of the signal’s 14-session average true range.'],
  extend:['Extend winners','Extra sessions',' extra','At the time limit, allow one extension if the close is at least 1R above the fill.'],
  momentum:['Weak momentum','Lower closes',' declines','Sell at the next available open after consecutive declines, starting from the fill price.'],
}
export function policy(rule:Rule={},days=7){
  const key=Object.keys(rule)[0]
  return key?`${rules[key][0]} · ${rule[key]}${rules[key][2]}`:`Fixed 2R · ${days} sessions`
}
export function active(rule:Rule={},lot:Levels){
  if(lot.weak)return 'Sell next open'
  if(lot.timeout)return `Extended to ${lot.timeout} sessions`
  if(lot.sold)return `${lot.sold} sold at first exit`
  if(lot.partialAt)return `${lot.partialQty?`Sell ${lot.partialQty}`:'Partial exit'} at ${cash(lot.partialAt)}`
  if(rule.partial)return 'No partial at this size or entry'
  if(lot.atrDistance!=null)return `Trail by ${cash(lot.atrDistance)}`
  if(rule.breakeven&&lot.stop===lot.entry)return 'Stop at entry'
  if(lot.threshold)return `${rule.extend?'Extend':'Breakeven'} on close ≥ ${cash(lot.threshold)}`
  if(rule.momentum)return `${lot.declines||0} of ${rule.momentum} declines`
  return ''
}
function Parameter({name,params,initial}:{name:string;params:Params;initial?:number}){
  const [value,min,max,whole]=params[name]
  return <label>{rules[name][1]}<input type="number" required name={'exit-'+name} defaultValue={initial??value}
    {...{min,max}} step={whole?1:.01}/></label>
}
export function ExitFields({params,initial={}}:{params:Params;initial?:Rule}){
  const [key,select]=useState(Object.keys(initial)[0]||'')
  return <div className="exit-fields">
    <label>Exit policy<select name="policy" value={key} onChange={e=>select(e.target.value)}>
      <option value="">Fixed 2R</option>
      {Object.keys(params).map(k=><option key={k} value={k}>{rules[k][0]}</option>)}
    </select></label>
    {key&&<Parameter key={key} name={key} params={params} initial={initial[key]}/>}
    <small>{key?rules[key][3]:'Exit at the initial stop, the 2R target or the time limit.'}</small>
  </div>
}
export function values(form:FormData){
  const result:Rule={}
  form.forEach((v,k)=>{if(k.startsWith('exit-'))result[k.slice(5)]=Number(v)})
  return result
}
export function ExitSettings({params,busy}:{params:Params;busy:boolean}){
  return <details>
    <summary>Compare six exit policies on held-out dates</summary>
    <p>Every run includes the fixed 2R, seven-session baseline. Change one parameter per alternative below.
      R is the initial distance to the stop. Stop changes take effect the next session.</p>
    <fieldset disabled={busy}>{Object.keys(params).map(name=><div key={name}>
      <Parameter name={name} params={params}/><small>{rules[name][3]}</small>
    </div>)}</fieldset>
  </details>
}

type Event={kind:string;day:string;symbol:string;qty:number;price?:number;fee?:number;reason?:string;
  remaining?:number;pnl?:number;stop?:number;target?:number;previous?:number;timeout?:number;ambiguous?:boolean}
type Outcome={days:number;rule:Rule;net:number;drawdown:number;expectancy:number|null;closed:number;stale:number;
  avgWin:number|null;avgLoss:number|null;holding:number|null;exposure:number;realized:number;unrealized:number;
  openValue:number;open:(Levels & {symbol:string;qty:number;entry:number;mark:number;stop:number;target:number;age:number})[];events:Event[]}
export type Study=Record<string,Record<string,Outcome>>
const amount=(n?:number|null)=>n==null?'—':cash(n)
export function changeText(e:{previous?:number;stop?:number;timeout?:number}){
  if(e.previous==null)return ''
  return e.stop!=null?` · ${cash(e.previous)} → ${cash(e.stop)}`:` · ${e.previous} → ${e.timeout} sessions`
}
export function ExitReport({study,names}:{study:Study;names:Record<string,string>}){
  const [strategy,choose]=useState(Object.keys(study)[0]),[key,pick]=useState('fixed')
  const results=study[strategy],selected=results[key]
  return <section className="card table-card report exit-report">
    <div className="section-head"><h2>Exit policies · held-out test</h2>
      <select aria-label="Strategy for exit comparison" value={strategy} onChange={e=>choose(e.target.value)}>
        {Object.keys(study).map(k=><option key={k} value={k}>{names[k]}</option>)}</select>
    </div>
    <div className="scroll"><table className="compare-table">
      <thead><tr>{['Exit policy','Net return','vs fixed','Drawdown','Closed','Net / trade','Avg win','Avg loss','Avg sessions','Avg exposure'].map(h=><th key={h}>{h}</th>)}</tr></thead>
      <tbody>{Object.entries(results).map(([id,r])=>{
        const delta=r.net-results.fixed.net
        return <tr key={id} className={key===id?'chosen':''}>
          <td><button className="link" aria-pressed={key===id} onClick={()=>pick(id)}>{policy(r.rule,r.days)}</button></td>
          <td className={tone(r.net)}><b>{signed(r.net)}</b></td>
          <td className={tone(delta)}>{id==='fixed'?'—':`${delta>0?'+':''}${num(delta)} pp`}</td>
          <td>{signed(r.drawdown)}</td><td>{r.closed}</td><td>{amount(r.expectancy)}</td>
          <td>{amount(r.avgWin)}</td><td>{amount(r.avgLoss)}</td><td>{r.holding==null?'—':num(r.holding,1)}</td><td>{num(r.exposure,1)}%</td>
        </tr>
      })}</tbody>
    </table></div>
    <div className="note">Choose a policy to inspect its fills. Each account receives the same ranked signals. Cash and occupied slots can change which entries fill.
      Returns include open positions at the final close. Net expectancy and holding time use fully closed trades. Exposure averages the invested share of closing equity.
      {results.fixed.days!==results.trail.days&&` Alternatives use ${results.trail.days} sessions before any extension.`}</div>
    <div className="exit-focus">
      <b>{names[strategy]} · {policy(selected.rule,selected.days)}</b>
      <div className="flex"><span>Realized <b className={tone(selected.realized)}>{cash(selected.realized)}</b></span>
        <span>Unrealized <b className={tone(selected.unrealized)}>{cash(selected.unrealized)}</b></span>
        <span>{selected.open.length} open · {cash(selected.openValue)} invested</span></div>
      {selected.closed<20&&<small className="amber">Fewer than 20 completed trades. Evidence is limited.</small>}
      {!!selected.stale&&<small className="amber">{selected.stale} missing marks carried forward.</small>}
      {selected.open.map(l=><small key={l.symbol}>{l.symbol} · {l.qty} at {cash(l.entry)} · Mark {cash(l.mark)} · Stop {cash(l.stop)} · Target {cash(l.target)} · Session {l.age} {active(selected.rule,l)}</small>)}
    </div>
    <details key={strategy+key}><summary>Fills and level changes · {selected.events.length} events</summary>
      <div className="scroll forward-scroll"><table><thead><tr>
        {['Session','Stock','Event','Qty','Price','Fees','Realized','Details'].map(h=><th key={h}>{h}</th>)}
      </tr></thead><tbody>{selected.events.slice().reverse().map((e,i)=><tr key={i}>
        <td>{date(e.day,true)}</td><td>{e.symbol}</td><td>{e.kind}</td><td>{e.qty}</td><td>{amount(e.price)}</td>
        <td>{amount(e.fee)}</td><td>{amount(e.pnl)}</td><td>{e.kind==='Buy'?`Stop ${amount(e.stop)} · Target ${amount(e.target)}`:e.reason}
          {changeText(e)}{e.ambiguous?' · Ambiguous':''}{e.remaining!=null?` · ${e.remaining} left`:''}</td>
      </tr>)}</tbody></table></div>
    </details>
  </section>
}
