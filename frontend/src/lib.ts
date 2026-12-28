export type Bar = [string, number, number, number, number, number]
export type Company = {symbol:string; name:string; sector:string; size:number}
export type Stock = Company & {
  broad?:{total:number;coverage:number}|null
  price:number; change:number; score:number; riskScore:number|null; atrPct:number;
  setup:'Breakout'|'Pullback'|'Near breakout'|'Momentum'|'Weak trend'; eligible:boolean; relative:number;
  entry:number; stop:number; target:number
}
export type Summary = Stock & {trend:number[];high:number;low:number}
export type Complete = Stock & {
  broad?:{total:number;coverage:number;missing:string[];points:Record<string,number>;evidence:Record<string,string>}|null
  sma20:number; sma50:number; vol:number; rsi:number; checks:[string,number,boolean][]
}
export type ConditionLabel='Bullish'|'Sideways'|'Bearish'|'Insufficient data'
export type Reading={
  date:string;prior:string|null;label:ConditionLabel;score:number|null;problems:string[]
  votes:Partial<Record<'trend'|'vix'|'breadth'|'participation',number>>
  vixDate:string|null;membership:string|null;close:number|null;sma20:number|null;sma50:number|null;vix:number|null
  up:number;down:number;flat:number;above:number;count:number;total:number;breadth:number|null;participation:number|null
}
export type Condition=Reading & {version:string;expected:string;limits:{
  weak:number;strong:number;lowVix:number;highVix:number;votes:number;coverage:number;window:number
}}
export type Market = {date:string; scanned:string; failed:string[]; indices:Record<string,Bar[]>; stocks:Summary[];condition:Condition|null
  ranking:{version:string;weights:Record<string,number>;error?:string}}
export type Fill = {
  id:string; symbol:string; paper:boolean; day:string; qty:number; remaining:number;
  price:number; fees:number; side:string; stop:number; target:number; note:string; pnl:number|null
}
export type Desk = {
  rev:number; capital:number; risk:number; allocation:number; auto:boolean; read:string[]; watch:string[]
}
export type Status = {running:boolean; rev:number; error:string; today:string; backupError?:boolean; expected:string;
  marketRev:string;deskRev:number;researchRev:number;researching:boolean;afterOpen:boolean;backupAt?:string}
export type Data = {desk:Desk; market:Market; today:string; expected:string; symbols:string[];
  companies:Record<string,Company>;
  real:Fill[]; paper:Fill[]; recorded:Fill[]; simulated:Fill[]; status:Status}
export type Modal = {kind:string; symbol?:string; side?:string; lot?:Fill}
export type Personal = Pick<Data,'desk'|'real'|'paper'|'recorded'|'simulated'>
export type Save = (action:string, fields:object, message?:string)=>Promise<boolean>
export type Alert = {id:string; title:string; text:string; symbol:string; type:string}

export const num = (v:number, places=2) => v.toLocaleString('en-IN',{minimumFractionDigits:places,maximumFractionDigits:places})
export const cash = (v:number, places=2) => `${v<0?'−':''}₹${num(Math.abs(v),places)}`
export const signed = (v:number) => `${v>0?'+':''}${num(v)}%`
export const tone = (v:number) => v>0?'positive':v<0?'negative':'muted'
export const date = (d:string, long=false) => new Date(d+'T12:00:00').toLocaleDateString('en-GB',
  {day:'numeric',month:'short',year:long?'numeric':undefined})
export const match = (r:Company,text:string)=>(r.symbol+' '+r.name).toLowerCase().includes(text.trim().toLowerCase())
export const universes = [500,200,100,50]
export const sum = <T,>(rows:T[],value:(r:T)=>number) => rows.reduce((n,r)=>n+value(r),0)

let binding=''
export async function api<T>(path:string, payload?:object):Promise<T>{
  const sent=binding
  const headers=new Headers()
  if(sent)headers.set('X-Swingdesk-Session',sent)
  if(payload)headers.set('Content-Type','application/json')
  const response=await fetch('/api/'+path,{headers,method:payload?'POST':'GET',body:JSON.stringify(payload)})
  if(response.status===401&&path!=='login'&&sent===binding){
    binding=''
    window.dispatchEvent(new Event('swingdesk:expired'))
  }
  if(!response.headers.get('content-type')?.includes('application/json'))throw Error('Unable to reach Swingdesk.')
  const body=await response.json()
  if(!response.ok)throw Error(body.error)
  if(['session','login','demo','logout'].includes(path))binding=body.binding||''
  return body
}

export async function loadMarket(){
  const [overview,list]=await Promise.all([
    api<{marketRev:string;market:Omit<Market,'stocks'>}>('market'),
    api<{marketRev:string;stocks:Summary[];pending:Company[]}>('stocks')
  ])
  if(overview.marketRev!==list.marketRev)throw Error('Market updated during load. Retrying…')
  const companies=Object.fromEntries([...list.stocks,...list.pending].map(s=>[s.symbol,s]))
  return {marketRev:list.marketRev,companies,symbols:Object.keys(companies).sort(),
    market:overview.market&&{...overview.market,stocks:list.stocks}}
}

export async function replay<T>(kind:string,params:object,update:(progress:string)=>void):Promise<T>{
  type Job={ticket:string;label:string;progress:number;result?:T;error?:string;cached?:boolean}
  let job=await api<Job>(kind,{...params,background:true})
  while(!job.result){
    if(job.error)throw Error(job.error)
    update(`${job.label} · ${job.progress}% · You can leave this page.`)
    await new Promise(resolve=>setTimeout(resolve,1200))
    if(document.hidden)await new Promise<void>(resolve=>{
      function resume(){
        if(!document.hidden){document.removeEventListener('visibilitychange',resume);resolve()}
      }
      document.addEventListener('visibilitychange',resume)
    })
    job=await api<Job>('run?symbol='+job.ticket)
  }
  update(job.cached?'Reused a completed run with identical data and settings.':'')
  return job.result
}

export function alerts(data:Data):Alert[]{
  const {desk,market:{stocks,date}}=data
  const list:Alert[]=[]
  for(const lot of [...data.real,...data.paper]){
    const s=stocks.find(s=>s.symbol===lot.symbol)
    if(!s || lot.day>=date)continue
    const stop=lot.stop>0 && s.low<=lot.stop
    const target=lot.target>0 && s.high>=lot.target
    if(stop || target)list.push({
      id:`${date}-${lot.id}-${stop}-${target}`, symbol:s.symbol,type:stop?'negative':'positive',
      title:`${s.symbol} · ${stop && target?'Both levels':stop?'Stop':'Target'} touched${lot.paper?' (paper)':''}`,
      text:`Range: ${cash(s.low)} – ${cash(s.high)}. Check your broker for actual fills.`})
  }
  for(const s of stocks.filter(s=>s.eligible)){
    const watched=desk.watch.includes(s.symbol)
    list.push({id:`${date}-${s.symbol}`,symbol:s.symbol,type:'purple',
      title:`${s.symbol} · ${s.setup}${watched?' · Watchlist':''}`,
      text:`Score ${s.score}/100 · Next-session trigger ${cash(s.entry)}. Review risk before acting.`})
  }
  return list
}

export function sizing(data:Data,s:Stock,paper:boolean){
  const {capital,allocation,risk}=data.desk
  const used=sum(paper?data.paper:data.real,f=>f.remaining*(f.price+f.fees/f.qty))
  const cashLeft=capital-used+sum(paper?data.simulated:data.recorded,f=>f.pnl??0)
  return Math.max(0,Math.floor(Math.min(
    capital*risk/100/(s.entry-s.stop), capital*allocation/100/s.entry, cashLeft/s.entry
  )))
}
