import {useEffect,useState,type FormEvent,type ReactNode} from 'react'
import {ArrowRight,Eye,EyeOff,LockKeyhole,LogOut,UserRound,FlaskConical} from 'lucide-react'
import {api} from './lib'

type Session={mode:'hosted'|'local'; username?:string; demo?:boolean; admin?:boolean; demoAvailable?:boolean}
type Account={username?:string; signOut?:()=>void; demo?:boolean; admin?:boolean}

export function Access({children}:{children:(account:Account)=>ReactNode}){
  const [session,set]=useState<Session>()
  const [problem,warn]=useState('')
  const [busy,wait]=useState(false)
  const [starting,start]=useState(false)
  const [visible,reveal]=useState(false)
  async function connect(){
    warn('')
    try{set(await api<Session>('session'))}
    catch{warn('Cannot reach Swingdesk. Check your connection and the server.')}
  }
  useEffect(()=>{
    connect()
    const expired=()=>{
      set(old=>({mode:'hosted',demoAvailable:old?.demoAvailable}))
      reveal(false)
      warn('Your session ended. Sign in again to continue.')
    }
    const restored=(e:PageTransitionEvent)=>{if(e.persisted)location.reload()}
    window.addEventListener('swingdesk:expired',expired)
    window.addEventListener('pageshow',restored)
    return ()=>{
      window.removeEventListener('swingdesk:expired',expired)
      window.removeEventListener('pageshow',restored)
    }
  },[])
  async function tryDemo(){
    warn('');start(true)
    try{set(await api<Session>('demo',{}));reveal(false)}
    catch(e){warn((e as Error).message)}
    finally{start(false)}
  }
  async function signIn(event:FormEvent<HTMLFormElement>){
    event.preventDefault()
    const fields=new FormData(event.currentTarget)
    warn('');wait(true)
    try{
      const next=await api<Session>('login',{username:fields.get('username'),password:fields.get('password')})
      reveal(false)
      set(next)
    }catch(e){warn((e as Error).message)}
    finally{wait(false)}
  }
  async function signOut(){
    set(undefined);warn('')
    try{set(await api<Session>('logout',{}))}
    catch{warn('Sign-out could not be confirmed. Reconnect and try again, or clear cookies for this site.')}
  }
  if(!session)return <div className="loading"><img src="/mark.svg" width="42" alt=""/><h2>Swingdesk</h2>
    {problem&&<><p role="alert">{problem}</p><button className="btn" onClick={connect}>Retry</button></>}</div>
  if(session.mode==='local')return children({})
  if(session.username)return children({username:session.username,signOut,demo:session.demo,admin:session.admin})
  return <main className="login">
    <div className="brand"><img src="/mark.svg" width={35} alt=""/>Swingdesk</div>
    <form className="card" onSubmit={signIn}>
      <div><h1>Sign in</h1><p>Access your trading workspace.</p></div>
      {problem&&<div role="alert" className="banner caution">{problem}</div>}
      <label>Username<span className="login-field"><UserRound size={17}/>
        <input autoFocus required autoComplete="username" name="username" autoCapitalize="none" spellCheck={false} maxLength={64}/>
      </span></label>
      <label>Password<span className="login-field"><LockKeyhole size={17}/>
        <input required type={visible?'text':'password'} name="password" autoComplete="current-password" maxLength={256}/>
        <button className="icon" type="button" aria-label={visible?'Hide password':'Show password'} onClick={()=>reveal(!visible)}>
          {visible?<EyeOff size={18}/>:<Eye size={18}/>}
        </button>
      </span></label>
      <button className="btn primary" disabled={busy||starting}>{busy?'Signing in…':'Sign in'}<ArrowRight size={17}/></button>
      {session.demoAvailable&&<div className="try-demo">
        <button type="button" className="btn" disabled={busy||starting} onClick={tryDemo}><FlaskConical size={17}/>{starting?'Preparing demo…':'Try demo'}</button>
        <p>Explore every feature with sample trades. Changes disappear on sign-out or after one hour.</p>
      </div>}
    </form>
  </main>
}

export function SignOut({signOut}:Account){
  return signOut?<button className="icon" aria-label="Sign out" title="Sign out" onClick={signOut}><LogOut size={19}/></button>:null
}
