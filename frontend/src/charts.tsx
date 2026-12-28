import {useEffect,useId,useRef,useState} from 'react'
import {ArrowDownRight,ArrowUpRight,ChartCandlestick,ChartLine,ChevronDown,Info,Minus,MoveUpRight,MoveDownRight} from 'lucide-react'
import {type Bar,type Market,date,num,signed,tone} from './lib'

const periods:Record<string,number> = {'1W':5,'1M':21,'3M':63,'6M':126,'1Y':252}

function Line({rows,candles}:{rows:Bar[];candles:boolean}){
  const wrap=useRef<HTMLDivElement>(null)
  const [width,setWidth]=useState(600)
  const [hover,setHover]=useState<number>()
  const id=useId()
  useEffect(()=>{
    const obs=new ResizeObserver(([e])=>setWidth(e.contentRect.width))
    obs.observe(wrap.current!)
    return ()=>obs.disconnect()
  },[])
  const values=rows.map(b=>b[4])
  const min=Math.min(...rows.map(b=>candles?b[3]:b[4])),max=Math.max(...rows.map(b=>candles?b[2]:b[4]))
  const tick=(max-min)/4||1
  const unit=Math.pow(10,Math.floor(Math.log10(tick)))/2
  const step=Math.ceil(tick/unit)*unit
  const bottom=Math.floor(min/unit)*unit
  const top=Math.max(bottom+step*4, max)
  const left=max>=1000?60:45,right=Math.max(left+1,width-12)
  const candleWidth=Math.max(1,Math.min(14,(right-left)/rows.length*.66))
  const x=(i:number)=>left+(right-left)*i/(values.length-1)
  const y=(v:number)=>10+168*(top-v)/(top-bottom)
  const points=values.map((v,i)=>`${x(i)},${y(v)}`).join(' ')
  const labels=Math.min(width<430?4:6,rows.length)
  const point=hover!=null?rows[hover]:null
  const last=y(values.at(-1)!)
  return <div className="plot" ref={wrap} onPointerLeave={()=>setHover(undefined)}
    onPointerMove={e=>setHover(Math.min(rows.length-1,Math.max(0,Math.round(
      (e.clientX-e.currentTarget.getBoundingClientRect().left-left)/(right-left)*(rows.length-1)))) )}>
    <svg width="100%" height="100%" viewBox={`0 0 ${width} 213`} preserveAspectRatio="none" role="img" aria-label={`Closing prices from ${rows[0][0]} to ${rows.at(-1)![0]}`}>
      <defs><linearGradient id={id} x1="0" x2="0" y1="0" y2="1">
        <stop stopColor="#8262ff" stopOpacity=".29"/><stop offset="1" stopColor="#a28bff" stopOpacity=".015"/>
      </linearGradient></defs>
      {[0,1,2,3,4].map(i=>{
        const v=bottom+i*(top-bottom)/4
        return <g key={i}>
          <line x1={left} x2={right} y1={y(v)} y2={y(v)} stroke="#e8e9f0" strokeDasharray="4 4"/>
          <text x="0" y={y(v)+4}>{num(v,v>=100?0:2)}</text>
        </g>
      })}
      {Array.from({length:labels},(_,n)=>{
        const i=Math.round(n*(rows.length-1)/(labels-1))
        return <text key={i} x={x(i)} y="207" textAnchor={n===0?'start':n===labels-1?'end':'middle'}>{date(rows[i][0])}</text>
      })}
      {candles?rows.map(([day,o,h,l,c],i)=><g key={day} className={tone(c-o)}>
        <line x1={x(i)} x2={x(i)} y1={y(h)} y2={y(l)} stroke="currentColor"/>
        <rect x={x(i)-candleWidth/2} y={Math.min(y(c),y(o))} width={candleWidth}
          height={Math.max(1,Math.abs(y(c)-y(o)))} fill="currentColor"/>
      </g>):<><polygon points={`${left},181 ${points} ${right},181`} fill={`url(#${id})`}/>
      <polyline points={points} fill="none" stroke="#6949ef" strokeWidth="2.65" strokeLinejoin="round" strokeLinecap="round"/>
      <circle cx={right} cy={last} r="8" fill="#7047fa" opacity=".15"/>
      <circle cx={right} cy={last} r="4.6" fill="#6949ef" stroke="white" strokeWidth="1.8"/></>}
      {point&&<g><line x1={x(hover!)} x2={x(hover!)} y1={0} y2={181} stroke="#928fa3" strokeDasharray="4 3"/>
        <circle cx={x(hover!)} cy={y(point[4])} r={5} fill="#6949ef" stroke="white" strokeWidth="2"/></g>}
    </svg>
    {point&&<div className="tooltip" style={{left:Math.min(width-145,Math.max(0,x(hover!)-68))}}>
      {date(point[0],true)}<b>Close {num(point[4])}</b>
      <div>O {num(point[1])}</div><div>H {num(point[2])}</div><div>L {num(point[3])}</div>
    </div>}
  </div>
}

export function PriceChart({series,stock}:{series:Record<string,Bar[]>;stock?:boolean}){
  const [symbol,setSymbol]=useState(Object.keys(series)[0])
  const [period,setPeriod]=useState('3M')
  const [candles,display]=useState(false)
  const key=series[symbol]?symbol:Object.keys(series)[0]
  const bars=series[key].slice(-periods[period])
  const last=bars.at(-1)![4]
  const change=last-bars[0][4]
  const Up=change>=0?ArrowUpRight:ArrowDownRight
  return <section className={'card chart '+(stock?'stock-chart':'')}>
    <div className="chart-row">
      {stock?<div className="ranges">
        <button aria-label="Line chart" className={candles?'':'active'} onClick={()=>display(false)}><ChartLine size={16}/></button>
        <button aria-label="Candlesticks" className={candles?'active':''} onClick={()=>display(true)}><ChartCandlestick size={16}/></button>
      </div>:<label className="index-select">{key}<ChevronDown size={16}/>
        <select aria-label="Market index" value={key} onChange={e=>setSymbol(e.target.value)}>
          {Object.keys(series).map(k=><option key={k}>{k}</option>)}
        </select></label>}
      <div className="ranges">{Object.keys(periods).map(p=>
        <button key={p} className={period===p?'active':''} onClick={()=>setPeriod(p)}>{p}</button>)}</div>
    </div>
    <div className="quote"><strong>{stock?'₹':''}{num(last)}</strong>
      <span className={tone(change)}><Up size={17} strokeWidth={2.25}/>{num(Math.abs(change))} ({signed(change/bars[0][4]*100)})</span>
    </div>
    <Line rows={bars} candles={candles}/>
  </section>
}

export function Breadth({market}:{market:Market}){
  const stocks=market.stocks
  const up=stocks.filter(s=>s.change>0).length,down=stocks.filter(s=>s.change<0).length
  const flat=stocks.length-up-down
  const fraction=stocks.length?(up+.5*flat)/stocks.length:0
  const colors=['#f06472','#ff9b65','#f6c154','#7dcba7','#17b583']
  const color=colors[Math.min(4,Math.floor(fraction*5))]
  return <section className="card breadth">
    <div className="flex"><h2>Market breadth</h2>
      <span className="info" tabIndex={0}><Info size={16}/><span>Share of scored Nifty 500 stocks that rose at the latest close, counting unchanged stocks as half. The market condition uses only consecutive, valid histories.</span></span>
    </div>
    <div className="meter">
      <svg viewBox="0 0 248 130" aria-label={`${num(fraction*100,0)}% advancing breadth`}>
        {colors.map((c,i)=><path key={c} d="M 13 122 A 111 111 0 0 1 235 122" pathLength="100" fill="none" stroke={c} strokeWidth={18}
          strokeDasharray="19.2 100" strokeDashoffset={-20*i-.4}/>)}
        <g transform={`rotate(${180*fraction} 124 122)`}>
          <circle cx={13} cy={122} r={11} fill="white" className="marker"/><circle cx={13} cy={122} r={7} fill={color}/>
        </g>
      </svg>
      <div className="mood"><strong style={{color}}>{stocks.length?`${num(fraction*100,1)}%`:'—'}</strong><small>NIFTY 500</small></div>
    </div>
    <div className="counts">
      {[[up,'Advances',MoveUpRight,'positive'],[flat,'Unchanged',Minus,'muted'],[down,'Declines',MoveDownRight,'negative']].map(([count,label,Icon,cls]:any)=>
        <div key={label}><b className={cls}><Icon size={16}/>{count}</b><span>{label}</span></div>)}
    </div>
  </section>
}

export function Spark({rows}:{rows:Bar[]}){
  const vals=rows.slice(-20).map(r=>r[4])
  const min=Math.min(...vals), max=Math.max(...vals)
  const points=vals.map((v,i)=>`${i*4.4},${26-23*(v-min)/(max-min||1)}`).join(' ')
  const id=useId()
  return <svg width="88" height="31" viewBox="0 0 88 31" className={tone(vals.at(-1)!-vals[0])}>
    <defs><linearGradient id={id} x1="0" x2="0" y1="0" y2="1"><stop stopColor="currentColor" stopOpacity=".16"/><stop offset="1" stopColor="currentColor" stopOpacity="0"/></linearGradient></defs>
    <polygon points={`0,31 ${points} 83.6,31`} fill={`url(#${id})`}/>
    <polyline points={points} stroke="currentColor" strokeWidth="1.7" strokeLinejoin="round" fill="none"/>
  </svg>
}
