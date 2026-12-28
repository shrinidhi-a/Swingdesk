import {useEffect,useRef,useState,type ReactNode} from 'react'
import {createRoot} from 'react-dom/client'
import {ArrowRight,Bell,BookOpen,Bookmark,BriefcaseBusiness,CalendarDays,ChartNoAxesColumn,Check,ChevronRight,CircleAlert,FlaskConical,LayoutGrid,Menu,PanelLeft,Plus,Radar,RefreshCw,ScanLine,Search,Settings2,WifiOff,X} from 'lucide-react'
import '@fontsource-variable/inter'
import './style.css'
import {alerts,api,date,signed,tone,type Data,type Modal,type Save,type Status} from './lib'
import {Breadth,PriceChart} from './charts'
import {MarketCondition} from './conditions'
import {Detail,Intraday,PendingDetail,Research,Scanner,StockSearch,type Props} from './research'
import {Backtest,Book,Levels,Mode,Settings,TradeForm} from './trading'
import {Access,SignOut} from './session'

const sections=[
  [['Overview',LayoutGrid],['Screener',ScanLine],['Intraday',Radar],['Watchlist',Bookmark],['Portfolio',BriefcaseBusiness],['Trade journal',BookOpen]],
  [['Backtest',FlaskConical],['Alerts',Bell]]
] as const
const titles:Record<string,string>={
  Overview:'Market overview',Screener:'Stock screener',Intraday:'Intraday scanner',Watchlist:'Watchlist',Portfolio:'Portfolio',
  'Trade journal':'Trade journal',Backtest:'Backtest',Alerts:'Alerts'
}

function Dialog({close,title,children}:{close:()=>void;title:string;children:ReactNode}){
  const ref=useRef<HTMLDialogElement>(null)
  useEffect(()=>{
    const dlg=ref.current!
    dlg.showModal()
    return ()=>dlg.close()
  },[])
  return <dialog ref={ref} className={title==='Stock details'?'wide':''} onCancel={close}
    onClick={e=>{if(e.target===ref.current)close()}} aria-label={title}>
    <div><div className="dialog-head"><h2>{title}</h2><button className="icon" onClick={close} aria-label="Close"><X size={19}/></button></div>
      <div className="dialog-body">{children}</div>
    </div>
  </dialog>
}
function Sectors({data,go}:Props){
  const groups=new Map<string,number[]>()
  for(const s of data.market.stocks)groups.set(s.sector,[...groups.get(s.sector)||[],s.change])
  const sectors=Array.from(groups,([name,values])=>({name,change:values.reduce((a,b)=>a+b)/values.length}))
    .sort((a,b)=>b.change-a.change)
  return <div className="lower">
    <section className="card"><div className="section-head"><h2>Sector performance</h2><ChartNoAxesColumn className="muted" size={18}/></div>
      <small>Daily average within the scanned Nifty 500</small>
      {sectors.map(s=><div className="sector" key={s.name}><span>{s.name}</span>
        <b className={tone(s.change)}>{signed(s.change)}</b></div>)}
      <button className="link" onClick={()=>go('Screener')}>Explore sectors <ArrowRight size={15}/></button>
    </section>
    <section className="card"><Research/></section>
  </div>
}
function Feed({data,save,open}:Props){
  const list=alerts(data)
  return <section className="card table-card"><div className="section-head"><h2>Latest close</h2>
    <button className="link" disabled={list.every(a=>data.desk.read.includes(a.id))}
      onClick={()=>save('read',{keys:list.map(a=>a.id)},'Alerts marked as read')}><Check size={16}/> Mark all read</button></div>
    {list.map(a=><button key={a.id} className={'alert-row '+(data.desk.read.includes(a.id)?'read':'')} onClick={()=>{
      open({kind:'detail',symbol:a.symbol})
      if(!data.desk.read.includes(a.id))save('read',{keys:[a.id]})
    }}><Bell size={18} className={a.type}/><div><b>{a.title}</b><small>{a.text}</small></div><ChevronRight size={18}/></button>)}
    {!list.length&&<div className="empty">No setup or position alerts at this close.</div>}
    <div className="note">Levels are checked against the latest session’s range after the close, excluding the purchase day. Each new scan date replaces this list. No orders are placed.</div>
  </section>
}
function App({username,signOut}:{username?:string;signOut?:()=>void}){
  const [data,setData]=useState<Data>()
  const [page,setPage]=useState('Overview')
  const [modal,show]=useState<Modal>()
  const [paper,setPaper]=useState(false)
  const [busy,running]=useState(false),[offline,disconnect]=useState(false)
  const [marketOpen,setMarketOpen]=useState(false)
  const [pop,setPop]=useState(''),[error,setError]=useState('')
  const [collapsed,collapse]=useState(false),[mobile,menu]=useState(false)
  const version=useRef(-1), today=useRef(''), expected=useRef(''), wasRunning=useRef(false),saving=useRef(false)
  const notify=(text:string)=>setPop(text)
  function accept(d:Data){
    version.current=d.status.rev
    today.current=d.today
    expected.current=d.expected
    setData(d)
    running(d.status.running)
    disconnect(false)
  }
  function open(m?:Modal){setError('');show(m);menu(false)}
  function go(p:string){open();setPage(p);window.scrollTo(0,0)}
  async function scan(){
    running(true)
    try{await api('scan',{job:page==='Intraday'?'full':'close'});wasRunning.current=true}
    catch(e){running(false);notify((e as Error).message)}
  }
  useEffect(()=>{
    async function refresh(){
      try{
        const s=await api<Status>('status')
        setMarketOpen(!!s.marketOpen)
        setData(d=>d&&d.status.backupError!==s.backupError?{...d,status:{...d.status,backupError:s.backupError}}:d)
        if(version.current!==s.rev || today.current!==s.today || (s.expected&&expected.current!==s.expected) || wasRunning.current&&!s.running){
          accept(await api<Data>('desk'))
          if(wasRunning.current&&!s.running)notify(s.error||s.intradayError?'Scan finished · check data warnings':'Scan complete')
        }
        wasRunning.current=s.running
        running(s.running)
        disconnect(false)
      }catch{disconnect(true)}
    }
    refresh()
    const timer=setInterval(refresh,3000)
    function keys(e:KeyboardEvent){
      if((e.metaKey||e.ctrlKey)&&e.key.toLowerCase()==='k' && version.current>=0){e.preventDefault();open({kind:'Search stocks'})}
      if(e.key==='Escape')menu(false)
    }
    window.addEventListener('keydown',keys)
    return ()=>{clearInterval(timer);window.removeEventListener('keydown',keys)}
  },[])
  useEffect(()=>{const t=setTimeout(()=>setPop(''),3500);return()=>clearTimeout(t)},[pop])
  const save:Save=async (action,fields,message)=>{
    if(saving.current)return false
    saving.current=true
    try{
      accept(await api<Data>(action,{rev:data!.desk.rev,...fields}))
      if(!['watch','read'].includes(action))open()
      if(message)notify(message)
      return true
    }catch(e){const msg=(e as Error).message;modal?setError(msg):notify(msg);return false}
    finally{saving.current=false}
  }
  if(!data?.market)return <div className="loading"><img src="/mark.svg" width={42}/><h2>Swingdesk</h2>
    {offline?'Server unavailable. Trying to reconnect…':busy?'Fetching Nifty 500 closing prices…':data?.status.error||'Loading market data…'}
    {data&&!busy&&<button className="btn" onClick={scan}>Run scan</button>}
    <SignOut signOut={signOut}/></div>
  const {desk,market}=data
  const stock=market.stocks.find(s=>s.symbol===modal?.symbol)
  const unread=alerts(data).filter(a=>!desk.read.includes(a.id)).length
  const book=['Trade journal','Portfolio'].includes(page)
  const intraday=page==='Intraday'
  const props={data,open,save,paper,go}
  const warning=offline?'Connection lost. Displaying cached data.':[
    data.status.error, intraday&&data.status.intradayError,
    market.date<data.expected&&`Last available close: ${date(market.date,true)}. A newer session may be missing.`,
    (market.stocks.length!==data.symbols.length || market.failed.length>0)&&
      `Close: ${market.stocks.length}/${data.symbols.length} stocks scored. ${market.failed.length} feed requests failed. Scores need 51 sessions.`
  ].filter(Boolean).join(' ')
  return <div className={'app '+(collapsed?'collapsed ':'')+(mobile?'mobile':'')}>
    {mobile&&<div className="shade" onClick={()=>menu(false)}/>}
    <aside>
      <button className="brand" onClick={()=>go('Overview')}><img src="/mark.svg" width="35" height="35"/><span>Swingdesk</span></button>
      {sections.map((section,i)=><nav key={i}>
        <div className="nav-heading">{i?'Tools':'Workspace'}</div>
        {section.map(([name,Icon])=>{
          const badge=name==='Alerts'?unread:name==='Watchlist'?desk.watch.length:0
          return <button key={name} title={name} className={'nav-item '+(name===page?'active':'')} onClick={()=>go(name)}>
            <Icon size={19}/><span>{name}</span>{badge>0&&<em>{badge}</em>}</button>
        })}
      </nav>)}
      <div className="aside-foot">
        <button className="auto" onClick={()=>open({kind:'Settings'})}>
          <div><Radar size={18}/><b>Auto-scan</b><i className={desk.auto&&!offline?'green':''}/></div>
          <small>{busy?'Scanning…':!desk.auto?'Paused':offline?'Disconnected':'15 min · Hourly · 5 PM IST'}</small>
        </button>
        <button className="nav-item" title="Settings" onClick={()=>open({kind:'Settings'})}><Settings2 size={19}/><span>Settings</span></button>
      </div>
    </aside>
    <div className="workspace">
      <header>
        <button className="icon panel" aria-label="Toggle sidebar" onClick={()=>collapse(!collapsed)}><PanelLeft size={19}/></button>
        <button className="icon mobile-menu" aria-label="Open menu" onClick={()=>menu(true)}><Menu size={21}/></button>
        <button className="compact-brand" onClick={()=>go('Overview')}><img src="/mark.svg" width="29" height="29" alt=""/><span>Swingdesk</span></button>
        <span className="divider"/>
        <button className="search" onClick={()=>open({kind:'Search stocks'})}><Search size={17}/><span>Search stocks...</span><kbd>⌘ K</kbd></button>
        <div className="header-right"><span className="status"><i className={offline?'':'green'}/>NSE · {intraday?'Delayed quotes':'End of day'}</span>
          <span className="divider"/>
          <button className="icon bell" aria-label="Show alerts" onClick={()=>go('Alerts')}><Bell size={20}/>{!!unread&&<i/>}</button>
          <button className="avatar" title={username} aria-label="Account settings" onClick={()=>open({kind:'Settings'})}>{username?.[0].toUpperCase()||'S'}</button>
          <SignOut signOut={signOut}/>
        </div>
      </header>
      <main>
        <div className="page-head">
          <div><h1>{titles[page]}</h1><div className="subtitle"><CalendarDays size={14}/> {date(intraday?data.today:market.date,true)} <span>·</span> {intraday?(marketOpen?'NSE session · Delayed':'Outside regular hours'):'NSE close'}</div></div>
          <div className="actions">
            {book?<Mode paper={paper} setPaper={setPaper}/>:<button className="btn" disabled={busy||offline||(intraday&&!marketOpen)} onClick={scan}><RefreshCw className={busy?'spin':''} size={16}/>{busy?'Scanning…':intraday?'Refresh quotes':'Run scan'}</button>}
            <button className="btn primary" onClick={()=>open({kind:'Log trade'})}><Plus size={18}/>Log {paper?'paper ':''}trade</button>
          </div>
        </div>
        {warning&&<div className="banner caution">{offline?<WifiOff size={17}/>:<CircleAlert size={17}/>}{warning}</div>}
        {data.status.backupError&&<div className="banner caution" role="alert"><CircleAlert size={17}/>Automatic backup failed. Check server logs and available storage.</div>}
        {page==='Overview'&&<>
          <MarketCondition market={market} offline={offline}/>
          <div className="charts"><PriceChart series={market.indices}/><Breadth market={market}/></div>
        </>}
        {intraday&&<Intraday {...props}/>}
        {['Overview','Screener','Watchlist'].includes(page)&&<Scanner {...props} key={page} mode={page}/>}
        {page==='Overview'&&<Sectors {...props}/>}
        {book&&<Book {...props} journal={page==='Trade journal'}/>}
        {page==='Backtest'&&<Backtest data={data}/>}
        {page==='Alerts'&&<Feed {...props}/>}
        <footer>Yahoo Finance · Closing scan {date(market.scanned.slice(0,10),true)} at {market.scanned.slice(11,16)} IST · Research only</footer>
      </main>
    </div>
    {modal&&<Dialog key={modal.kind} title={modal.kind==='detail'?'Stock details':modal.kind} close={()=>open()}>
      {error&&<div className="banner caution" role="alert">{error}</div>}
      {modal.kind==='detail'&&modal.symbol&&(stock?<Detail key={stock.symbol+market.scanned} {...props} s={stock}/>:<PendingDetail {...props} s={data.companies[modal.symbol]}/>)}
      {modal.kind==='Search stocks'&&<StockSearch {...props}/>}
      {modal.kind==='Log trade'&&<TradeForm {...props} modal={modal} setPaper={setPaper}/>}
      {modal.kind==='Settings'&&<Settings {...props}/>}
      {modal.kind==='Edit levels'&&<Levels {...props} lot={modal.lot!}/>}
      {modal.kind==='Remove fill'&&<><p>Remove the {modal.lot!.side.toLowerCase()} of {modal.lot!.qty} {modal.lot!.symbol} shares? This recalculates your journal and cannot be undone.</p>
        <button className="btn danger" onClick={()=>save('remove',{id:modal.lot!.id},'Fill removed')}>Remove fill</button></>}
      {pop&&<div className="toast" role="status">{pop}</div>}
    </Dialog>}
    {pop&&!modal&&<div className="toast" role="status">{pop}</div>}
  </div>
}
createRoot(document.getElementById('root')!).render(<Access>{account=><App {...account}/>}</Access>)
