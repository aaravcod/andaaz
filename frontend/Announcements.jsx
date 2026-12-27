import React,{useEffect,useRef,useState} from 'react'
import {createPortal} from 'react-dom'
import {Volume2,Square} from 'lucide-react'
import {api} from './api'
import {tr,languageHeaders} from './language'
import {audioBusy,playAnnouncement} from './Narration'

const path='/announcements'

export function Announcements({feed,settings}){
  const enabled=!!feed.data?.announcements
  const pending=!!feed.data?.pending_voice
  const [saving,save]=useState(false),[error,report]=useState('')
  const [phase,set]=useState(''),[retry,again]=useState(0)
  const current=useRef()
  const [host,mount]=useState(null)
  useEffect(()=>{
    if(!phase)return
    const find=()=>mount(document.querySelector('dialog[open]')||document.body)
    find()
    const observer=new MutationObserver(find)
    observer.observe(document.body,{subtree:true,childList:true,attributes:true,attributeFilter:['open']})
    return ()=>observer.disconnect()
  },[phase])
  useEffect(()=>{
    set('')
    if(!enabled||!pending)return
    let disposed=false,running=false,paused=false
    async function check(){
      if(disposed||running||paused||document.hidden||audioBusy())return
      running=true
      const controller=new AbortController()
      current.current=controller
      const {signal}=controller
      let claim,played=false
      try{
        claim=await api(path+'/claim','POST')
        if(!claim||signal.aborted)return
        const result=await fetch('/api'+path+'/audio/'+claim.kind,{
          method:'POST',headers:{...languageHeaders,'X-Andaaza':'1'},signal})
        if(!result.ok)throw Error('Audio unavailable')
        const blob=await result.blob()
        if(signal.aborted||document.hidden||audioBusy())return
        set('playing')
        played=await playAnnouncement(blob,controller)
      }catch(e){
        if(!signal.aborted){
          paused=true
          set(e.name==='NotAllowedError'?'blocked':'failed')
        }
      }finally{
        if(!disposed&&!paused)set('')
        if(claim){
          try{
            await api(path+'/finish','POST',{token:claim.token,played:played||signal.reason==='skip'})
            if(!disposed)feed.reload()
          }catch{
            if(!disposed){paused=true;set('failed')}
          }
        }
        if(current.current===controller)current.current=null
        running=false
      }
    }
    function visibility(){
      if(document.hidden)current.current?.abort()
      else check()
    }
    check()
    const timer=setInterval(check,2500)
    document.addEventListener('visibilitychange',visibility)
    return ()=>{
      disposed=true
      clearInterval(timer)
      document.removeEventListener('visibilitychange',visibility)
      current.current?.abort()
    }
  },[enabled,pending,retry,feed.reload])

  async function toggle(){
    save(true);report('')
    if(enabled)current.current?.abort()
    try{
      await api(path,'PUT',{enabled:!enabled})
      await feed.reload()
    }catch(e){report(e.message)}
    finally{save(false)}
  }
  return <>
    {settings&&createPortal(<div className="announcementSettings">
      <label><input type="checkbox" checked={enabled} disabled={saving||!feed.data} onChange={toggle}/>
        {tr('Voice announcements','आवाज़ में सूचनाएँ','Voice announcements')}</label>
      <p>{tr('Hear a short Sarvam alert for new questions or replies while Andaaza is open.',
        'अंदाज़ा खुला हो तो नए सवाल या जवाब की छोटी सूचना सुनें।',
        'Andaaza khula ho toh naye sawaal ya reply ka chhota alert sunein.')}</p>
      {error&&<p role="alert">{error}</p>}
    </div>,settings)}
    {phase&&host&&createPortal(<div className="voiceBanner" role="status">
      {phase==='playing'?<button type="button" onClick={()=>current.current?.abort('skip')}>
        <Square size={16}/>{tr('Stop announcement','सूचना रोकें','Announcement rokein')}</button>:
        <button type="button" onClick={()=>again(n=>n+1)}><Volume2 size={18}/>
          {phase==='blocked'?tr('Play announcement','सूचना सुनें','Announcement sunein'):
            tr('Retry voice alert','सूचना फिर सुनें','Voice alert retry karein')}</button>}
    </div>,host)}
  </>
}
