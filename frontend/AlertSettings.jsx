import React,{useEffect,useState} from 'react'
import {Settings2} from 'lucide-react'
import {api} from './api'
import {tr,t} from './language'

const supported=window.isSecureContext&&'serviceWorker' in navigator&&'PushManager' in window&&'Notification' in window
function current(sub,key){
  if(!sub?.options.applicationServerKey)return false
  const bytes=new Uint8Array(sub.options.applicationServerKey)
  return btoa(String.fromCharCode(...bytes)).replaceAll('+','-').replaceAll('/','_').replace(/=+$/,'')===key
}
async function subscription(){
  await navigator.serviceWorker.register('/alerts-sw.js')
  return (await navigator.serviceWorker.ready).pushManager
}

export default function AlertSettings(){
  const [state,set]=useState(null),[busy,wait]=useState(false),[error,report]=useState('')
  async function load(){
    const config=await api('/alerts')
    if(config.push&&supported){
      const manager=await subscription()
      const sub=await manager.getSubscription()
      if(Notification.permission!=='granted'||!current(sub,config.publicKey)){
        await api('/alerts/push','DELETE')
        config.push=false
      }
    }
    set(config)
  }
  async function run(action){
    wait(true);report('')
    try{await action();await load()}
    catch(e){report(e.name==='AbortError'||e.name==='NotAllowedError'
      ?t('Check your browser notification settings and try again.'):e.message)}
    finally{wait(false)}
  }
  useEffect(()=>{load().catch(e=>report(e.message))},[])
  async function push(){
    if(state.push){
      await api('/alerts/push','DELETE')
      set({...state,push:false})
      if(supported){
        const manager=await subscription()
        await (await manager.getSubscription())?.unsubscribe()
      }
      return
    }
    if(await Notification.requestPermission()!=='granted')
      throw new Error(tr('Allow notifications in browser settings first.','ब्राउज़र सेटिंग में सूचनाएँ चालू करें।','Browser settings mein notifications allow karein.'))
    const manager=await subscription()
    const key=Uint8Array.from(atob(state.publicKey.replace(/-/g,'+').replace(/_/g,'/')),c=>c.charCodeAt(0))
    let sub=await manager.getSubscription()
    if(sub&&!current(sub,state.publicKey)){
      await sub.unsubscribe()
      sub=null
    }
    sub=sub||await manager.subscribe({userVisibleOnly:true,applicationServerKey:key})
    await api('/alerts/push','PUT',sub.toJSON())
  }
  return <details className="alertSettings">
    <summary><Settings2 size={17}/> {t('Background notifications')}</summary>
    {state&&<fieldset disabled={busy}>
      <strong>{tr('On this browser','इस ब्राउज़र में','Is browser par')}</strong>
      {supported||state.push?<button type="button" onClick={()=>run(push)}>
        {state.push?tr('Turn off push','पुश बंद करें','Push band karein'):tr('Enable push','पुश चालू करें','Push chalu karein')}
      </button>:<p>{tr('Use a supported browser on HTTPS or localhost.','HTTPS या लोकलहोस्ट पर समर्थित ब्राउज़र खोलें।','HTTPS ya localhost par supported browser kholein.')}</p>}
      <p>{tr('Get alerts even when the tab is closed. Signing out stops push on this browser.',
        'टैब बंद होने पर भी सूचनाएँ मिलेंगी। लॉग आउट करने पर ये बंद होंगी।','Tab band hone par bhi alerts milenge. Logout se push band ho jayega.')}</p>
    </fieldset>}
    {busy&&<p role="status">{t('Please wait…')}</p>}
    {error&&<p role="alert">{t(error)}</p>}
  </details>
}
