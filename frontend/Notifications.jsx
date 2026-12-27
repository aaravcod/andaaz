import React,{useCallback,useEffect,useRef,useState} from 'react'
import {Bell,CheckCheck,MessageCircle,Mic,X} from 'lucide-react'
import {api} from './api'
import {tr,t} from './language'
import AlertSettings from './AlertSettings'
import {Announcements} from './Announcements'

export function refreshUpdates(){
  window.dispatchEvent(new Event('andaaza-updates'))
}

// Keep one request per feed in flight. Drop stale responses after a write.
export function useUpdates(path){
  const [data,set]=useState(null),[error,report]=useState('')
  const current=useRef()
  const reload=useCallback(()=>current.current?.(),[])
  useEffect(()=>{
    let pending
    async function read(){
      pending?.abort()
      const job=pending=new AbortController()
      try{
        const next=await api(path,'GET',undefined,job.signal)
        if(!job.signal.aborted){
          set(prev=>JSON.stringify(prev)===JSON.stringify(next)?prev:next)
          report('')
        }
      }catch(e){if(!job.signal.aborted)report(e.message)}
      finally{if(pending===job)pending=null}
    }
    const poll=()=>{if(!document.hidden&&!pending)read()}
    current.current=read
    read()
    const timer=setInterval(poll,4000)
    document.addEventListener('visibilitychange',poll)
    window.addEventListener('focus',poll)
    window.addEventListener('andaaza-updates',read)
    return ()=>{
      pending?.abort()
      clearInterval(timer)
      document.removeEventListener('visibilitychange',poll)
      window.removeEventListener('focus',poll)
      window.removeEventListener('andaaza-updates',read)
      current.current=null
    }
  },[path])
  return {data,error,reload}
}

export function useQuestionFocus(target,rows){
  useEffect(()=>{
    if(!target||!rows?.some(q=>q.id===target.id))return
    const el=document.getElementById('question-'+target.id)
    el?.focus({preventScroll:true})
    el?.scrollIntoView({block:'center'})
  },[target,!!rows?.some(q=>q.id===target?.id)])
}

export function Notifications({feed,open}){
  const dialog=useRef()
  const [visible,toggle]=useState(false)
  const [settings,setSettings]=useState(null)
  useEffect(()=>{
    function show(event){
      if(event.data==='andaaza-open-alerts'||location.hash==='#notifications'){
        if(location.hash==='#notifications')history.replaceState(null,'',location.pathname+location.search)
        refreshUpdates()
        toggle(true)
      }
    }
    show({})
    navigator.serviceWorker?.addEventListener('message',show)
    window.addEventListener('hashchange',show)
    return ()=>{
      navigator.serviceWorker?.removeEventListener('message',show)
      window.removeEventListener('hashchange',show)
    }
  },[])
  useEffect(()=>{if(visible)dialog.current.showModal()},[visible])
  const [error,report]=useState(''),[busy,wait]=useState(false)
  const list=feed.data?.items||[],count=feed.data?.unread||0
  const label=tr('Notifications','सूचनाएँ','Notifications')
  async function read(item){
    wait(true);report('')
    try{
      if(!item)await api('/notifications/read-all','POST',{through:Math.max(...list.map(n=>n.id))})
      else if(!item.seen)await api('/notifications/'+item.id+'/read','POST')
      refreshUpdates()
      if(item&&dialog.current?.open){dialog.current.close();open(item)}
    }catch(e){report(e.message)}
    finally{wait(false)}
  }
  return <>
    <Announcements feed={feed} settings={settings}/>
    <button type="button" className="bell" aria-label={label} aria-haspopup="dialog"
      onClick={()=>{feed.reload();toggle(true)}}>
      <Bell/>{count>0&&<span aria-live="polite">{count>99?'99+':count}</span>}
    </button>
    {visible&&<dialog className="noticeList" aria-label={label} ref={dialog} onClose={()=>toggle(false)}>
      <button type="button" className="close" aria-label={t('Close')} onClick={()=>dialog.current.close()}><X/></button>
      <small>{tr('Inbox','इनबॉक्स','Inbox')}</small>
      <h2>{label}</h2>
      <div ref={setSettings}/>
      <AlertSettings/>
      <div className="actions">
        <span>{count} {tr('unread','अपठित','unread')}</span>
        {!!count&&<button disabled={busy} onClick={()=>read()}><CheckCheck/>{tr('Mark all as read','सभी को पढ़ा हुआ मानें','Sab read karein')}</button>}
      </div>
      {(feed.error||error)&&<p role="alert">{t(error||feed.error)}</p>}
      {feed.data&&!list.length&&<p>{tr('No notifications yet.','अभी कोई सूचना नहीं है।','Abhi koi notification nahi hai.')}</p>}
      {list.map(n=><button key={n.id} disabled={busy} className={'noticeItem'+(n.seen?'':' unread')} onClick={()=>read(n)}>
        {n.voice?<Mic/>:<MessageCircle/>}
        <span><small>{n.priority?tr('Priority','प्राथमिकता','Priority'):n.kind==='question'?
          (n.answered?tr('Answered','उत्तर दिया','Answered'):tr('Learner question','विद्यार्थी का सवाल','Learner ka sawaal')):
          n.voice?tr('Voice reply','आवाज़ में जवाब','Voice reply'):tr('Teacher reply','शिक्षक का जवाब','Teacher ka jawaab')}</small>
        <b>{n.title}</b><span>{n.question}</span>
        <time dateTime={n.created}>{new Date(n.created).toLocaleString()}</time></span>
      </button>)}
    </dialog>}
  </>
}

export function ReadMarker({notices,question}){
  const [error,report]=useState(''),[busy,wait]=useState(false)
  const notice=notices?.find(n=>!n.seen&&n.question_id===question)
  if(!notice)return null
  async function mark(){
    wait(true);report('')
    try{
      await api('/notifications/'+notice.id+'/read','POST')
      refreshUpdates()
    }catch(e){report(e.message)}
    finally{wait(false)}
  }
  return <><button type="button" disabled={busy} onClick={mark}>
    <CheckCheck/>{tr('New · Mark as read','नया · पढ़ा हुआ मानें','Naya · Read mark karein')}
  </button>{error&&<p role="alert">{t(error)}</p>}</>
}

export function VoiceReply({id}){
  return <section className="originalClip">
    <small><Mic size={14}/>{tr('Original voice reply','शिक्षक की आवाज़','Teacher ki awaaz')}</small>
    <audio preload="none" controls src={'/api/questions/'+id+'/voice'}/>
  </section>
}
