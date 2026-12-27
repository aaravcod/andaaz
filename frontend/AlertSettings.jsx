import React,{useEffect,useState} from 'react'
import {Settings2} from 'lucide-react'
import {api} from './api'
import {tr,t} from './language'

const supported=window.isSecureContext&&'serviceWorker' in navigator&&'PushManager' in window&&'Notification' in window
async function subscription(){
  await navigator.serviceWorker.register('/alerts-sw.js')
  return (await navigator.serviceWorker.ready).pushManager
}

export default function AlertSettings(){
  const [state,set]=useState(null),[busy,wait]=useState(false),[error,report]=useState('')
  const [code,write]=useState('')
  async function load(){
    const config=await api('/alerts')
    if(config.push&&supported){
      const manager=await subscription()
      config.push=!!await manager.getSubscription()
    }
    set(config)
  }
  async function run(action){
    wait(true);report('')
    try{await action();await load()}
    catch(e){report(e.message)}
    finally{wait(false)}
  }
  useEffect(()=>{load().catch(e=>report(e.message))},[])
  async function push(){
    if(state.push){
      await api('/alerts/push','DELETE')
      const manager=await subscription()
      await (await manager.getSubscription())?.unsubscribe()
      return
    }
    if(await Notification.requestPermission()!=='granted')
      throw new Error(tr('Allow notifications in browser settings first.','ब्राउज़र सेटिंग में सूचनाएँ चालू करें।','Browser settings mein notifications allow karein.'))
    const manager=await subscription()
    const key=Uint8Array.from(atob(state.publicKey.replace(/-/g,'+').replace(/_/g,'/')),c=>c.charCodeAt(0))
    let sub=await manager.getSubscription()
    if(sub&&new Uint8Array(sub.options.applicationServerKey).toString()!==key.toString()){
      await sub.unsubscribe()
      sub=null
    }
    sub=sub||await manager.subscribe({userVisibleOnly:true,applicationServerKey:key})
    await api('/alerts/push','PUT',sub.toJSON())
  }
  return <details className="alertSettings">
    <summary><Settings2 size={17}/> {tr('Push and email alerts','पुश और ईमेल सूचनाएँ','Push aur email alerts')}</summary>
    {state&&<fieldset disabled={busy}>
      <strong>{tr('On this browser','इस ब्राउज़र में','Is browser par')}</strong>
      {supported||state.push?<button type="button" onClick={()=>run(push)}>
        {state.push?tr('Turn off push','पुश बंद करें','Push band karein'):tr('Enable push','पुश चालू करें','Push chalu karein')}
      </button>:<p>{tr('Use a supported browser on HTTPS or localhost.','HTTPS या लोकलहोस्ट पर समर्थित ब्राउज़र खोलें।','HTTPS ya localhost par supported browser kholein.')}</p>}
      <p>{tr('Get alerts even when the tab is closed. Signing out stops push on this browser.',
        'टैब बंद होने पर भी सूचनाएँ मिलेंगी। लॉग आउट करने पर ये बंद होंगी।','Tab band hone par bhi alerts milenge. Logout se push band ho jayega.')}</p>
      <strong>{tr('Account email','खाते का ईमेल','Account email')}</strong>
      {state.email?<button type="button" onClick={()=>run(()=>api('/alerts/email','DELETE'))}>{tr('Turn off email','ईमेल बंद करें','Email band karein')}</button>:
       !state.configured?<p>{tr('Email alerts need a mail server.','ईमेल के लिए मेल सर्वर चाहिए।','Email ke liye mail server chahiye.')}</p>:<>
        {state.pending&&<form onSubmit={e=>{e.preventDefault();run(()=>api('/alerts/email/verify','POST',{code}))}}>
          <label>{tr('Check your inbox for a 6-digit code.','ईमेल में 6 अंकों का कोड देखें।','Email ka 6 digit code daalein.')}
          <input required autoComplete="one-time-code" inputMode="numeric" pattern="[0-9]{6}" maxLength={6} value={code} onChange={e=>write(e.target.value)}/></label>
          <button>{tr('Verify and enable','सत्यापित करके चालू करें','Verify aur enable karein')}</button>
        </form>}
        <button type="button" onClick={()=>run(()=>api('/alerts/email','POST'))}>
          {state.pending?tr('Resend code','कोड फिर भेजें','Code dobara bhejein'):tr('Send verification code','सत्यापन कोड भेजें','Verification code bhejein')}
        </button>
       </>}
    </fieldset>}
    {busy&&<p role="status">{t('Please wait…')}</p>}
    {error&&<p role="alert">{t(error)}</p>}
  </details>
}
