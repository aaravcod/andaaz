import React,{useState,useRef} from 'react'
import {api} from './api'
import {tr,t} from './language'

export default function Recovery({reset=false}){
  const dialog=useRef(),[opened,show]=useState(false)
  React.useEffect(()=>{if(opened)dialog.current.showModal()},[opened])
  const [error,report]=useState(''),[result,set]=useState(''),[busy,wait]=useState(false)
  const label=reset?tr('Forgot password?','पासवर्ड भूल गए?','Password bhool gaye?'):tr('Recovery key','रिकवरी कुंजी','Recovery key')
  async function submit(e){
    e.preventDefault()
    const form=e.currentTarget
    wait(true);report('')
    try{
      const data=Object.fromEntries(new FormData(form))
      const response=await api(reset?'/auth/reset':'/auth/recovery-key','POST',data)
      form.reset()
      if(dialog.current?.open)set(reset?'done':response.key)
    }catch(e){report(e.message)}
    finally{wait(false)}
  }
  return <>
    <button type="button" onClick={()=>show(true)}>{label}</button>
    {opened&&<dialog ref={dialog} className="recovery" onCancel={e=>{if(busy)e.preventDefault()}}
      onClose={()=>{show(false);report('');set('');dialog.current?.querySelector('form')?.reset()}}>
      <button className="close" type="button" disabled={busy} aria-label={t('Close')} onClick={()=>dialog.current.close()}>×</button>
      <h3>{label}</h3>
      {result?reset?<p role="status">{tr('Password changed. Log in again and create a new recovery key.','पासवर्ड बदल गया। फिर लॉग इन करके नई कुंजी बनाएँ।','Password badla. Login karke nayi key banaein.')}</p>:
        <><p>{tr('Save this key privately. It will only be shown once.','इसे सुरक्षित रखें। यह एक बार ही दिखेगी।','Key private rakhein. Sirf ek baar dikhegi.')}</p>
        <code>{result}</code></>:<form onSubmit={submit}>
        {reset?<><p>{tr('Use the one-time key you saved from your profile.','प्रोफ़ाइल से सहेजी कुंजी डालें।','Profile mein save ki hui key daalein.')}</p>
          <label>{t('Email')}<input required type="email" name="email" autoComplete="username"/></label>
          <label>{tr('Recovery key','रिकवरी कुंजी','Recovery key')}<input required type="password" name="key" autoComplete="off" maxLength={64}/></label></>:
          <p>{tr('Confirm your password to create a one-time recovery key. This replaces any earlier key.',
          'नई कुंजी के लिए अपना पासवर्ड डालें। पुरानी कुंजी काम नहीं करेगी।','Nayi key purani key ko replace karegi. Password daalein.')}</p>}
        <label>{reset?tr('New password','नया पासवर्ड','Naya password'):t('Password')}
          <input required type="password" name="password" autoComplete={reset?'new-password':'current-password'} minLength={12} maxLength={128}/></label>
        {error&&<p role="alert">{error}</p>}
        <button className="green" disabled={busy}>{reset?tr('Reset password','पासवर्ड बदलें','Password badlein'):tr('Create recovery key','कुंजी बनाएँ','Key banaein')}</button>
      </form>}
    </dialog>}
  </>
}
