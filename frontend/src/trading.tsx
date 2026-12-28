import {useState,type FormEvent} from 'react'
import {ArrowRight,ChartNoAxesCombined,FlaskConical,Pencil,Play,Plus,Trash2} from 'lucide-react'
import {api,cash,date,num,signed,sum,tone,universes,type Data,type Fill,type Modal} from './lib'
import {type Props} from './research'
import {Comparison} from './comparison'

export function Mode({paper,setPaper}:{paper:boolean;setPaper:(value:boolean)=>void}){
  return <div className="mode"><button className={!paper?'on':''} onClick={()=>setPaper(false)}>Actual</button>
    <button className={paper?'on':''} onClick={()=>setPaper(true)}>Paper</button></div>
}
function NumberBox({name,label,value,min=0,max,step=.01,optional=false}:{
  name:string;label:string;value?:number;min?:number;max?:number;step?:number;optional?:boolean
}){
  return <label>{label}<input type="number" name={name} step={step} min={min} max={max} required={!optional}
    placeholder={optional?'Optional':'0'} defaultValue={value}/></label>
}
function fields(e:FormEvent<HTMLFormElement>){
  e.preventDefault()
  const form=new FormData(e.currentTarget)
  return {n:(name:string)=>Number(form.get(name)),s:(name:string)=>String(form.get(name))}
}
export function TradeForm({data,save,modal,paper,setPaper}:Props&{modal:Modal;setPaper:(v:boolean)=>void}){
  const [symbol,setSymbol]=useState(modal.symbol||'')
  const [side,setSide]=useState(modal.side||'Buy')
  const s=data.market.stocks.find(s=>s.symbol===symbol)
  const owned=sum((paper?data.paper:data.real).filter(f=>f.symbol===symbol),f=>f.remaining)
  return <form onSubmit={e=>{
    const {n,s}=fields(e)
    save('fill',{paper,symbol,side,price:n('price'),qty:n('qty'),day:s('day'),fees:n('fees'),stop:n('stop'),
      target:n('target'),note:s('note')},paper?'Paper trade saved':'Trade logged')
  }}>
    <div className="flex spread"><Mode paper={paper} setPaper={setPaper}/><small>No orders are sent</small></div>
    <div className="pair">
      <label>Stock<select value={symbol} required onChange={e=>setSymbol(e.target.value)}>
        <option value="">Choose a stock</option>{data.symbols.map(s=><option key={s}>{s}</option>)}</select></label>
      <label>Side<select value={side} onChange={e=>setSide(e.target.value)}><option>Buy</option><option>Sell</option></select></label>
    </div>
    <div className="pair"><NumberBox name="qty" label="Shares" min={1} step={1}/><NumberBox name="price" label="Fill price (₹)" min={.01}/></div>
    <div className="pair"><label>Trade date<input type="date" name="day" defaultValue={data.today} required max={data.today}/></label>
      <NumberBox name="fees" label="Total charges (₹)" value={0}/></div>
    {side==='Buy'?<><div className="pair" key={symbol}><NumberBox name="stop" optional label="Stop alert (₹)"/><NumberBox name="target" optional label="Target alert (₹)"/></div>
      {s?.eligible&&<small>Model levels for entry at {cash(s.entry)}: stop {cash(s.stop)} · target {cash(s.target)}. Set levels for your actual fill.</small>}</>:
      <small>{owned} shares currently held. Sales match the earliest buys first (FIFO).</small>}
    <label>Journal notes<textarea name="note" placeholder="Why did you take this trade?" maxLength={500}/></label>
    <button className="btn primary">Save {paper?'paper ':''}trade</button>
  </form>
}
export function Levels({lot,save}:Props&{lot:Fill}){
  return <form onSubmit={e=>{const {n}=fields(e);save('levels',{id:lot.id,stop:n('stop'),target:n('target')},'Alerts updated')}}>
    <b>{lot.symbol} · {lot.remaining} shares at {cash(lot.price)}</b>
    <p>Daily highs and lows are checked after the market closes, starting the session after purchase. Leave a field blank to disable it.</p>
    <div className="pair"><NumberBox name="stop" label="Stop (₹)" optional value={lot.stop||undefined}/>
      <NumberBox name="target" label="Target (₹)" optional value={lot.target||undefined}/></div>
    <button className="btn primary">Save levels</button>
  </form>
}
export function Settings({data,save}:Props){
  const d=data.desk
  return <form onSubmit={e=>{const {s,n}=fields(e);save('settings',{auto:s('auto')==='on',capital:n('capital'),
    risk:n('risk'),allocation:n('allocation')},'Settings saved')}}>
    <NumberBox name="capital" label="Starting trading capital (₹)" value={d.capital||undefined} optional max={1e11}/>
    <div className="pair"><NumberBox name="risk" label="Risk per trade (%)" value={d.risk} min={.01} max={100}/>
      <NumberBox name="allocation" label="Max per trade (%)" min={1} max={100} value={d.allocation}/></div>
    <p>Position size uses the lowest limit from available cash, allocation and planned stop risk. These are planning limits only. Gaps and costs can increase losses.</p>
    <label className="toggle"><input type="checkbox" name="auto" defaultChecked={d.auto}/>Automatic scans</label>
    <p>Regular NSE days, 09:15–15:30 IST: Nifty 500 hourly, watchlist and open positions every 15 minutes. Closing scan at 5 PM IST with catch-up after restart. Setups and alerts use completed sessions only. No live stop orders.</p>
    <div className="sources"><b>Data sources</b><p>Nifty 500 list saved 28 Dec 2026 · Yahoo Finance daily and intraday prices · NSE daily reports for missing REIT history · Screener.in ratios · Google News. Prices may be delayed or revised. Review corporate actions manually.</p>
    <p>Trade records are saved on the computer running Swingdesk. Opening a stock requests public company data. No broker access.</p></div>
    <button className="btn primary">Save settings</button>
  </form>
}

function Metrics({values}:{values:[string,string,number?][]}){
  return <div className="metrics">{values.map(([label,value,n])=><div className="card" key={label}><small>{label}</small>
    <strong className={n?tone(n):''}>{value}</strong></div>)}</div>
}
export function Book({data,open,paper,go,journal}:Props&{journal:boolean}){
  const fills=paper?data.simulated:data.recorded, lots=paper?data.paper:data.real
  const closed=fills.filter(f=>f.pnl!==null)
  const net=sum(closed,f=>f.pnl!)
  const invested=sum(lots,f=>f.remaining*(f.price+f.fees/f.qty))
  const price=(l:Fill)=>l.day>data.market.date?undefined:data.market.stocks.find(s=>s.symbol===l.symbol)?.price
  const unreal=lots.some(l=>!price(l))?undefined:sum(lots,f=>f.remaining*price(f)!)-invested
  const won=closed.filter(f=>f.pnl!>0)
  const loss=closed.filter(f=>f.pnl!<0)
  const gains=sum(won,f=>f.pnl!),losses=-sum(loss,f=>f.pnl!)
  let realized=0,peak=0,drawdown=0
  for(const f of closed.slice().reverse()){
    realized+=f.pnl!
    peak=Math.max(peak,realized)
    drawdown=Math.max(drawdown,peak-realized)
  }
  const capital=data.desk.capital
  return <>
    <Metrics values={journal?[
      ['Realized P&L',cash(net),net],['Win rate',closed.length?num(100*won.length/closed.length,1)+'%':'—'],
      ['Average win',won.length?cash(sum(won,f=>f.pnl!)/won.length):'—'],['Average loss',loss.length?cash(sum(loss,f=>f.pnl!)/loss.length):'—']
    ]:[
      ['Invested',cash(invested)],['Available cash',capital?cash(capital+net-invested):'—'],
      ['Open P&L',unreal===undefined?'—':cash(unreal),unreal],['Realized P&L',cash(net),net]
    ]}/>
    {!capital&&!journal&&<div className="banner">Enter starting capital for cash and position sizing.<button className="link" onClick={()=>open({kind:'Settings'})}>Set capital <ArrowRight size={15}/></button></div>}
    {journal&&!!closed.length&&<Metrics values={[
      ['Sales',String(closed.length)],['Profit factor',losses?num(gains/losses):'—'],
      ['Mean P&L per sale',cash(net/closed.length),net],['Max realized drawdown',cash(drawdown)]
    ]}/>}
    <div className="card table-card">
      <div className="section-head"><div className="flex"><h2>{journal?'Trade history':'Open positions'}</h2><span className="count">{journal?fills.length:lots.length}</span></div>
        <button className="link" onClick={()=>go(journal?'Portfolio':'Trade journal')}>{journal?'Portfolio':'Trade journal'} <ArrowRight size={15}/></button></div>
      {!(journal?fills:lots).length?<div className="empty"><ChartNoAxesCombined size={32}/><b>No {paper?'paper ':''}{journal?'trades':'open positions'} yet</b>
        {paper?'Log a simulated fill to practise.':'Log your broker fills manually to track results here.'}
        <button className="btn" onClick={()=>open({kind:'Log trade'})}><Plus size={16}/>Log trade</button></div>:
      <div className="scroll">{journal?<table><thead><tr>{['Date','Stock','Side','Shares','Price','Charges','Net P&L','Notes',''].map(h=><th key={h}>{h}</th>)}</tr></thead>
        <tbody>{fills.map(f=><tr key={f.id}><td>{date(f.day,true)}</td><td><b>{f.symbol}</b></td><td>{f.side}</td><td>{f.qty}</td>
          <td>{cash(f.price)}</td><td>{cash(f.fees)}</td><td className={tone(f.pnl||0)}>{f.pnl===null?'—':cash(f.pnl)}</td>
          <td className="wrap">{f.note||'—'}</td><td><button className="icon" title="Remove fill" onClick={()=>open({kind:'Remove fill',lot:f})}><Trash2 size={16}/></button></td></tr>)}</tbody></table>:
        <table><thead><tr>{['Stock','Bought','Shares','Entry','Close','Open P&L','Stop','Target',''].map(h=><th key={h}>{h}</th>)}</tr></thead>
          <tbody>{lots.map(l=>{
            const mark=price(l)
            const pnl=mark?(mark-l.price-l.fees/l.qty)*l.remaining:undefined
            return <tr key={l.id}><td><b>{l.symbol}</b></td><td>{date(l.day,true)}</td><td>{l.remaining}</td><td>{cash(l.price)}</td><td>{mark?cash(mark):'—'}</td>
              <td className={tone(pnl||0)}>{pnl===undefined?'—':cash(pnl)}</td><td>{l.stop?cash(l.stop):'—'}</td><td>{l.target?cash(l.target):'—'}</td>
              <td><div className="flex"><button className="icon" title="Adjust alerts" onClick={()=>open({kind:'Edit levels',lot:l})}><Pencil size={16}/></button>
                <button className="link" onClick={()=>open({kind:'Log trade',symbol:l.symbol,side:'Sell'})}>Log sale</button></div></td></tr>
          })}</tbody></table>}</div>}
      <div className="note">{journal?'Each sale counts as one result after recorded fees. Same-day fills are matched in the order entered. Drawdown measures the largest drop from a peak in cumulative realized P&L.':'Each buy is a separate lot. Sales reduce the earliest lots first. New fills are marked after the next close.'}</div>
    </div>
  </>
}

type Results={start:string;end:string;winRate:number;mean:number;factor:number|null;
  trades:{symbol:string;start:string;end:string;entry:number;exit:number;reason:string;net:number}[]}
export function Backtest({data}:{data:Data}){
  const [compare,choose]=useState(true)
  return <>
    <div className="mode backtest-mode">
      <button className={compare?'on':''} aria-pressed={compare} onClick={()=>choose(true)}>Compare portfolios</button>
      <button className={!compare?'on':''} aria-pressed={!compare} onClick={()=>choose(false)}>Original backtest</button>
    </div>
    {compare?<Comparison close={data.market.date}/>:<Original data={data}/>}
  </>
}

function Original({data}:{data:Data}){
  const [result,set]=useState<Results>()
  const [busy,running]=useState(false),[error,fail]=useState('')
  const [limit,more]=useState(30)
  return <>
    <form className="card test" onChange={()=>set(undefined)} onSubmit={async e=>{
      const {s,n}=fields(e)
      running(true);fail('');more(30)
      try{set(await api<Results>('backtest',{symbol:s('symbol'),days:n('days'),cost:n('cost'),threshold:n('threshold')}))}
      catch(e){fail((e as Error).message)}finally{running(false)}
    }}>
      <div className="flex"><FlaskConical size={19} className="purple"/><h2>Test the setup rules</h2></div>
      <fieldset disabled={busy}>
        <label>Universe<select name="symbol" defaultValue="Nifty 50">{universes.map(n=><option key={n}>Nifty {n}</option>)}{data.symbols.map(s=><option key={s}>{s}</option>)}</select></label>
        <NumberBox name="threshold" value={65} min={65} max={100} step={5} label="Minimum score"/>
        <NumberBox name="days" value={7} min={1} max={30} step={1} label="Max sessions"/>
        <NumberBox name="cost" value={.3} max={10} label="Round-trip cost (%)"/>
        <button className="btn primary"><Play size={16}/>{busy?'Testing…':'Run backtest'}</button>
      </fieldset>
      <p>Uses up to two years of daily bars and today’s constituent list, which can introduce survivorship bias. Next-day trigger only, filled at the higher of open or trigger. Skips openings at or above target. Gaps exit at open; ambiguous bars assume the stop first. Open trades at the end are excluded.</p>
      <p>One open trade per stock. Results are per trade with a flat percentage cost, without cash limits, dividends or tax adjustments. This is a historical simulation, not a portfolio return or forecast.</p>
      {error&&<p className="negative">{error}</p>}
    </form>
    {result&&<>
      <Metrics values={[['Completed trades',String(result.trades.length)],['Win rate',result.trades.length?num(result.winRate)+'%':'—'],
        ['Mean return per trade',result.trades.length?signed(result.mean):'—',result.mean],['Profit factor',result.factor===null?'—':num(result.factor)]]}/>
      <div className="card table-card"><div className="section-head"><h2>Simulated exits</h2><small>{date(result.start,true)} – {date(result.end,true)}</small></div>
        {!result.trades.length?<div className="empty">No completed trades matched.</div>:<div className="scroll"><table>
          <thead><tr>{['Stock','From','To','Entry','Exit','Reason','Net return'].map(h=><th key={h}>{h}</th>)}</tr></thead>
          <tbody>{result.trades.slice(0,limit).map((t,i)=><tr key={i}><td>{t.symbol}</td><td>{date(t.start,true)}</td><td>{date(t.end,true)}</td>
            <td>{cash(t.entry)}</td><td>{cash(t.exit)}</td><td>{t.reason}</td><td className={tone(t.net)}>{signed(t.net)}</td></tr>)}</tbody>
        </table></div>}
        {limit<result.trades.length&&<button className="link note" onClick={()=>more(limit+50)}>Show more</button>}
      </div>
    </>}
  </>
}
