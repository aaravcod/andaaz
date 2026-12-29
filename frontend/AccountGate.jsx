import {stopSpeech} from './Narration'
import {t,tr,locale,languageHeaders,stepLabel,Language} from './language'
import React,{useEffect,useState} from 'react'
import {BookOpen,Mic,Flower,ArrowRight,Eye,EyeOff} from 'lucide-react'
import {api} from './api'
import Recovery from './Recovery'

export default function AccountGate({children}){
  const [user,setUser]=useState(null)
  const [checking,check]=useState(true)
  const [error,report]=useState('')
  const [busy,wait]=useState(false)
  const [signup,register]=useState(false)
  const [role,choose]=useState('learner')
  const [visible,reveal]=useState(false)
  useEffect(()=>{
    const expire=()=>{setUser(null);report(t("Session expired. Please log in again."))}
    const sync=e=>{if(e.key==='andaaza-account') location.reload()}
    window.addEventListener('sessionExpired',expire)
    window.addEventListener('storage',sync)
    api('/auth/me').then(setUser).catch(e=>{if(e.status!==401) report(e.message)}).finally(()=>check(false))
    return ()=>{window.removeEventListener('sessionExpired',expire);window.removeEventListener('storage',sync)}
  },[])
  async function submit(e){
    e.preventDefault()
    const data=Object.fromEntries(new FormData(e.currentTarget))
    if(signup) data.role=role
    wait(true);report('')
    try{
      setUser(await api(signup?'/auth/signup':'/auth/login','POST',data))
      localStorage.setItem('andaaza-account',Date.now())
      reveal(false)
    }catch(err){report(err.message)}
    finally{wait(false)}
  }
  async function logout(){
    try{
      await api('/auth/logout','POST')
      stopSpeech()
      setUser(null);register(false);report('')
      localStorage.setItem('andaaza-account',Date.now())
    }catch(e){alert(e.message)}
  }
  if(checking)return <main className="wrap"><h2>{t("Opening Andaaza…")}</h2></main>
  if(user)return children(user,logout)
  return <main className={signup?"entrance signup":"entrance"}>
    <div className="welcome">
      <div className="welcomeArt">
      <img key={signup?role:"learner"} src={!signup||role==='learner'?'/0.png':'/3.png'} alt=""/></div>
      <div className="welcomeCopy">
      <h1>{signup&&role==='elder'?tr('What would you like to teach?','आप क्या सिखाना चाहते हैं?','Aap kya sikhana chahte hain?'):t('How do you know')+' '+t('when it’s ready?')}</h1>
      <p>{t("Learn the little signs that years of practice teach us.")}</p></div>
    </div>
    <section>
      <div className="accountTitle"><strong><Flower size={36}/>Andaaza</strong><Language/></div>
      <h2>{signup?t("Create your account"):t("Welcome back")}</h2>
      <p>{signup?t("How would you like to use Andaaza?"):t("Log in to continue learning or teaching.")}</p>
      <form onSubmit={submit} key={String(signup)}>
        {signup&&<>
          <div className="roles">{['learner','elder'].map(r=><button type="button" key={r} aria-pressed={role===r} onClick={()=>choose(r)}>
            {r==='learner'?<BookOpen/>:<Mic/>}{r==='learner'?t("Learner"):t("Elder")}
          </button>)}</div>
          <p className="hint">{role==='learner'?t("Save lessons, practise and ask questions."):t("Record your skills and answer learners’ questions.")}</p>
          <label>{t("Display name")}<input name="name" required maxLength="80" autoComplete="name" placeholder={t("Your name")}/></label>
        </>}
        <label>{t("Email")}<input type="email" name="email" required autoComplete="email" placeholder="you@example.com"/></label>
        <label htmlFor="pass">{t("Password")}</label>
        <div className="pass"><input id="pass" type={visible?'text':'password'} name="password" required minLength="12" maxLength="128" autoComplete={signup?'new-password':'current-password'} placeholder={signup?t("At least 12 characters"):t("Your password")}/>
        <button type="button" aria-label={visible?t("Hide password"):t("Show password")} onClick={()=>reveal(!visible)}>{visible?<EyeOff/>:<Eye/>}</button></div>
        {error&&<p role="alert">{t(error)}</p>}
        <button disabled={busy} className="green">{busy?t("Please wait…"):signup?t("Create account"):t("Log in")}<ArrowRight/></button>
      </form>
      {!signup&&<Recovery reset/>}
      <div className="switch">{signup?t("Already have an account?"):t("New to Andaaza?")}
       <button disabled={busy} onClick={()=>{register(!signup);report('');reveal(false)}}>{signup?t("Log in"):t("Sign up")}</button>
      </div>
    </section>
  </main>
}
