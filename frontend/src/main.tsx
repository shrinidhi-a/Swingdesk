import {useEffect,useRef,useState,type ReactNode} from 'react'
import {createRoot} from 'react-dom/client'
import {ArrowRight,Bell,BookOpen,BookOpenText,Bookmark,BriefcaseBusiness,CalendarDays,ChartNoAxesColumn,Check,ChevronRight,CircleAlert,FlaskConical,LayoutGrid,Menu,PanelLeft,Plus,Radar,RefreshCw,ScanLine,Search,Settings2,ShieldCheck,WifiOff,X} from 'lucide-react'
import '@fontsource-variable/inter'
import './style.css'
import {alerts,api,date,loadMarket,signed,tone,type Data,type Modal,type Save,type Status,type Personal} from './lib'
import {Breadth,PriceChart} from './charts'
import {MarketCondition} from './conditions'
import {Detail,PendingDetail,Scanner,StockSearch,type Props} from './research'
import {Briefing,NewsAlerts,NewsPage,NewsProvider} from './news'
import {Backtest,Book,Levels,Mode,Settings,TradeForm} from './trading'
import {Access,SignOut} from './session'
import {Automated} from './automated'
import {ListChecks,Newspaper} from 'lucide-react'
import {Shortlist} from './shortlist'
import {GuidePage} from './guide'
import {Admin} from './admin'

const sections=[
  [['Overview',LayoutGrid],['Shortlist',ListChecks],['Screener',ScanLine],['Watchlist',Bookmark],['Portfolio',BriefcaseBusiness],['Trade journal',BookOpen]],
  [['News',Newspaper],['Auto paper',Radar],['Backtest',FlaskConical],['Alerts',Bell]]
] as const
const titles:Record<string,string>={
  Overview:'Market overview',Shortlist:'Daily shortlist',Screener:'Stock screener',Watchlist:'Watchlist',Portfolio:'Portfolio',
  News:'News','Trade journal':'Trade journal',Backtest:'Backtest',Alerts:'Alerts','Auto paper':'Automated paper portfolios',
  Admin:'Administration'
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
    <Briefing go={go}/>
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
function App({username,signOut,demo,admin}:{username?:string;signOut?:()=>void;demo?:boolean;admin?:boolean}){
  const [data,setData]=useState<Data>()
  const [page,setPage]=useState('Overview')
  const [modal,show]=useState<Modal>()
  const [paper,setPaper]=useState(false)
  const [busy,running]=useState(false),[offline,disconnect]=useState(false)
  const [pop,setPop]=useState(''),[error,setError]=useState('')
  const [collapsed,collapse]=useState(false),[mobile,menu]=useState(false)
  const current=useRef<Data|undefined>(undefined),saving=useRef(false)
  const [visitedTest,visitTest]=useState(false)
  const check=useRef(()=>{})
  const notify=(text:string)=>setPop(text)
  function accept(d:Data){
    current.current=d
    setData(d)
    running(d.status.running)
    disconnect(false)
  }
  function open(m?:Modal){setError('');show(m);menu(false)}
  function go(p:string){open();if(p==='Backtest')visitTest(true);setPage(p);window.scrollTo(0,0)}
  async function scan(){
    running(true)
    try{await api('scan',{});check.current()}
    catch(e){running(false);notify((e as Error).message)}
  }
  useEffect(()=>{
    let timer=0,active=true,loading=false,again=false
    async function refresh(){
      window.clearTimeout(timer)
      if(!active||document.hidden)return
      if(loading){again=true;return}
      loading=true
      let delay=3000
      try{
        const s=await api<Status>('status')
        const old=current.current
        const [market,personal]=await Promise.all([
          s.marketRev!==old?.status.marketRev?loadMarket():undefined,
          s.deskRev!==old?.desk.rev?api<Personal>('portfolio'):undefined
        ])
        if(!active)return
        if(market&&market.marketRev!==s.marketRev){again=true;return}
        // A save may have returned while the market was loading.
        if(current.current!==old){again=true;return}
        if(market||personal||JSON.stringify(old?.status)!==JSON.stringify(s)){
          accept({...old!,...market,...personal,status:s,today:s.today,expected:s.expected})
          if(old?.status.running&&!s.running)notify(s.error?'Scan finished · check data warnings':'Closing check complete')
        }
        running(s.running)
        disconnect(false)
        if(!s.running&&!s.researching)delay=60000
      }catch{disconnect(true);delay=10000}
      finally{
        loading=false
        if(active&&!document.hidden)timer=window.setTimeout(refresh,again?0:delay)
        again=false
      }
    }
    check.current=refresh
    refresh()
    document.addEventListener('visibilitychange',refresh)
    window.addEventListener('online',refresh)
    window.addEventListener('swingdesk:refresh',refresh)
    function keys(e:KeyboardEvent){
      if((e.metaKey||e.ctrlKey)&&e.key.toLowerCase()==='k' && current.current?.market){e.preventDefault();open({kind:'Search stocks'})}
      if(e.key==='Escape')menu(false)
    }
    window.addEventListener('keydown',keys)
    return ()=>{
      active=false;clearTimeout(timer)
      window.removeEventListener('keydown',keys)
      document.removeEventListener('visibilitychange',refresh)
      window.removeEventListener('online',refresh)
      window.removeEventListener('swingdesk:refresh',refresh)
    }
  },[])
  useEffect(()=>{const t=setTimeout(()=>setPop(''),3500);return()=>clearTimeout(t)},[pop])
  useEffect(()=>{if(demo)api('visit',{page}).catch(()=>{})},[demo,page])
  const save:Save=async (action,fields,message)=>{
    if(saving.current)return false
    saving.current=true
    try{
      const updated=await api<Partial<Personal>&Pick<Personal,'desk'>>(action,{rev:data!.desk.rev,...fields,partial:true})
      if(current.current&&current.current.desk.rev<updated.desk.rev)accept({...current.current,...updated})
      if(!['watch','read'].includes(action))open()
      if(message)notify(message)
      return true
    }catch(e){check.current();const msg=(e as Error).message;modal?setError(msg):notify(msg);return false}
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
  const props={data,open,save,paper,go}
  const warning=offline?'Connection lost. Displaying cached data.':[
    data.status.error,
    market.date<data.expected&&`Last available close: ${date(market.date,true)}. A newer session may be missing.`,
    (market.stocks.length!==data.symbols.length || market.failed.length>0)&&
      `Close: ${market.stocks.length}/${data.symbols.length} stocks scored. ${market.failed.length} feed requests failed. Scores need 51 sessions.`
  ].filter(Boolean).join(' ')
  return <NewsProvider data={data}><div className={'app '+(collapsed?'collapsed ':'')+(mobile?'mobile':'')}>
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
      {admin&&<nav>
        <div className="nav-heading">Administration</div>
        <button title="Admin" className={'nav-item '+(page==='Admin'?'active':'')} onClick={()=>go('Admin')}>
          <ShieldCheck size={19}/><span>Admin</span></button>
      </nav>}
      <div className="aside-foot">
        <button className="auto" onClick={()=>open({kind:'Settings'})}>
          <div><Radar size={18}/><b>Auto-scan</b><i className={desk.auto&&!offline?'green':''}/></div>
          <small>{busy?'Scanning…':!desk.auto?'Paused':offline?'Disconnected':'From 3:45 PM IST'}</small>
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
        <div className="header-right"><span className="status"><i className={offline?'':'green'}/>NSE · End of day</span>
          <span className="divider"/>
          <a className="icon guide-button" href="/guide" target="_blank" rel="noopener" title="User guide (opens in a new tab)"
            aria-label="Open user guide in a new tab"><BookOpenText size={20}/></a>
          <button className="icon bell" aria-label="Show alerts" onClick={()=>go('Alerts')}><Bell size={20}/>{!!unread&&<i/>}</button>
          <button className="avatar" title={username} aria-label="Account settings" onClick={()=>open({kind:'Settings'})}>{username?.[0].toUpperCase()||'S'}</button>
          <SignOut signOut={signOut}/>
        </div>
      </header>
      <main>
        {demo&&<div className="banner demo-notice"><strong>Demo</strong> Sample trades only. Changes disappear on sign-out or after one hour.</div>}
        <div className="page-head">
          <div><h1>{titles[page]}</h1>
            {page==='Admin'?<div className="subtitle"><ShieldCheck size={14}/> Sign-in history and demo usage · Administrator only</div>
              :<div className="subtitle"><CalendarDays size={14}/> {date(market.date,true)} <span>·</span> NSE close</div>}</div>
          {page!=='Admin'&&<div className="actions">
            {book?<Mode paper={paper} setPaper={setPaper}/>:<button className="btn" disabled={busy||offline} onClick={scan}><RefreshCw className={busy?'spin':''} size={16}/>{busy?'Scanning…':'Run scan'}</button>}
            {page==='Shortlist'?<button className="btn primary" onClick={()=>open({kind:'Settings'})}><Settings2 size={16}/>Sizing settings</button>
              :page!=='Auto paper'&&<button className="btn primary" onClick={()=>open({kind:'Log trade'})}><Plus size={18}/>Log {paper?'paper ':''}trade</button>}
          </div>}
        </div>
        {warning&&<div className="banner caution">{offline?<WifiOff size={17}/>:<CircleAlert size={17}/>}{warning}</div>}
        {data.status.backupError&&<div className="banner caution" role="alert"><CircleAlert size={17}/>Automatic backup failed. Check server logs and available storage.</div>}
        {page==='Overview'&&<>
          <MarketCondition market={market} offline={offline}/>
          <div className="charts"><PriceChart series={market.indices}/><Breadth market={market}/></div>
        </>}
        {['Overview','Screener','Watchlist'].includes(page)&&<Scanner {...props} key={page} mode={page}/>}
        {page==='Overview'&&<Sectors {...props}/>}
        {page==='News'&&<NewsPage {...props}/>}
        {book&&<Book {...props} journal={page==='Trade journal'}/>}
        {page==='Auto paper'&&<Automated data={data}/>}
        {page==='Shortlist'&&<Shortlist {...props}/>}
        {visitedTest&&<div className="test-pages" hidden={page!=='Backtest'}><Backtest key={data.status.marketRev} data={data}/></div>}
        {page==='Alerts'&&<><NewsAlerts data={data}/><Feed {...props}/></>}
        {page==='Admin'&&admin&&<Admin/>}
        <footer>NSE · Yahoo Finance · Closing scan {date(market.scanned.slice(0,10),true)} at {market.scanned.slice(11,16)} IST · Research only</footer>
      </main>
    </div>
    {modal&&<Dialog key={modal.kind} title={modal.kind==='detail'?'Stock details':modal.kind} close={()=>open()}>
      {error&&<div className="banner caution" role="alert">{error}</div>}
      {modal.kind==='detail'&&modal.symbol&&(stock?<Detail key={stock.symbol+data.status.marketRev} {...props} s={stock} shortlist={page==='Shortlist'}/>:<PendingDetail {...props} s={data.companies[modal.symbol]}/>)}
      {modal.kind==='Search stocks'&&<StockSearch {...props}/>}
      {modal.kind==='Log trade'&&<TradeForm {...props} modal={modal} setPaper={setPaper}/>}
      {modal.kind==='Settings'&&<Settings {...props}/>}
      {modal.kind==='Edit levels'&&<Levels {...props} lot={modal.lot!}/>}
      {modal.kind==='Remove fill'&&<><p>Remove the {modal.lot!.side.toLowerCase()} of {modal.lot!.qty} {modal.lot!.symbol} shares? This recalculates your journal and cannot be undone.</p>
        <button className="btn danger" onClick={()=>save('remove',{id:modal.lot!.id},'Fill removed')}>Remove fill</button></>}
      {pop&&<div className="toast" role="status">{pop}</div>}
    </Dialog>}
    {pop&&!modal&&<div className="toast" role="status">{pop}</div>}
  </div></NewsProvider>
}
const root=createRoot(document.getElementById('root')!)
if(location.pathname==='/guide'||location.pathname==='/guide/'){
  document.title='Swingdesk · User guide'
  root.render(<GuidePage/>)
}else{
  root.render(<Access>{account=><App {...account}/>}</Access>)
}
