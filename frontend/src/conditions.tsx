import {Activity,ChevronDown} from 'lucide-react'
import {date,num,tone,type ConditionLabel,type Market} from './lib'

const guidance:Record<ConditionLabel,string>={
  Bullish:'Review new setups within your usual risk limits.',
  Sideways:'Be selective. Consider half your usual risk on new entries.',
  Bearish:'Consider pausing new entries. Review existing exit plans.',
  'Insufficient data':'Wait for a complete closing scan before using this signal.',
}
const styles:Record<ConditionLabel,string>={
  Bullish:'risk-low',Sideways:'risk-medium',Bearish:'risk-high','Insufficient data':'muted',
}
const value=(n:number|null,suffix='')=>n===null?'—':num(n,suffix?1:2)+suffix
const points=(n:number)=>n>0?'+'+n:String(n)

export function MarketCondition({market,offline}:{market:Market;offline:boolean}){
  const r=market.condition
  if(!r||offline)return <section className="card condition">
    <h2>Market condition · Insufficient data</h2>
    <p>{offline?'Reconnect to confirm the latest closing session.':'Check the optional backtest inputs and refresh.'}</p>
  </section>
  const {limits:l,votes:v}=r
  const trend=v.trend===undefined?'Unavailable':v.trend>0?'Uptrend':v.trend<0?'Downtrend':'Mixed'
  const factors=[
    ['Nifty 50',trend,v.trend,`Close ${value(r.close)} · SMA20 ${value(r.sma20)} · SMA50 ${value(r.sma50)}`,
      'Close above SMA20 above SMA50: +1. Reverse order: −1.'],
    ['India VIX',value(r.vix),v.vix,r.vixDate?`Last available: ${date(r.vixDate,true)}`:'No closing value',
      `At or below ${l.lowVix}: +1. At or above ${l.highVix}: −1.`],
    ['Advancing share',value(r.breadth,'%'),v.breadth,`${r.up} up · ${r.down} down · ${r.flat} flat`,
      `Unchanged count as half. ≥${l.strong}%: +1. ≤${l.weak}%: −1.`],
    ['Above SMA50',value(r.participation,'%'),v.participation,`${r.above} of ${r.count} above their 50-session average`,
      `≥${l.strong}%: +1. ≤${l.weak}%: −1.`],
  ] as const
  return <section className="card condition" aria-label="Market condition">
    <div className="condition-row">
      <div>
        <div className="flex"><Activity className="purple" size={18}/><h2>Market condition</h2>
          <span className={`condition-label ${styles[r.label]}`}>{r.label}</span>
        </div>
        <p>{guidance[r.label]}</p>
      </div>
      <div className="condition-inputs">{factors.map(([name,text,vote])=>
        <div key={name}><small>{name}</small><b>{text}</b>
          {vote!==undefined&&<span className={tone(vote)}>{points(vote)}</span>}</div>)}</div>
    </div>
    {r.problems.length>0&&<p className="amber" role="status">{r.problems.join(' ')}</p>}
    <details>
      <summary><ChevronDown size={15}/>How it’s calculated
        <small>{r.score!==null&&<>Score {points(r.score)} · </>}{r.count}/{r.total} stocks · {date(market.date,true)} close</small>
      </summary>
      <div className="condition-rules">{factors.map(([name,,vote,detail,rule])=>
        <div key={name}><b>{name}{vote!==undefined&&` (${points(vote)})`}</b><small>{detail}</small><small>{rule}</small></div>)}</div>
      <p>Each factor scores zero between thresholds. A total of +{l.votes} or more is bullish, −{l.votes} or less is bearish. Other totals are sideways.
        SMA means simple moving average. Breadth requires {l.window} consecutive valid closes for at least {l.coverage}% of Nifty 500 members.</p>
      <small>{r.version} · {r.membership?`Membership as of ${date(r.membership,true)}`:'Current member list'}
        {r.prior&&` · Changes since ${date(r.prior,true)}`} · Scanned {date(market.scanned.slice(0,10),true)} at {market.scanned.slice(11,16)} IST.
        {' '}Closing data only. Guidance does not change any position or order.</small>
    </details>
  </section>
}
