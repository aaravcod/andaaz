import {DraftNarration,stopSpeech} from './Narration'
import {t,tr,locale,languageHeaders,stepLabel,Language} from './language'
import {HandsFree} from './HandsFree'
import {Knowledge} from './Knowledge'
import {ClipReview} from './VoiceClips'
import React, {useEffect, useRef, useState} from 'react'
import {Interview} from './Conversation'
import {Review,reviewData,Dictate} from './Teaching'
import {Mic, Square} from 'lucide-react'
import {api, audioPath, categories} from './api'

import {recordStudio} from './voiceStream'

const base = '/elder/sessions'
export default function Studio({user,sarvam, onPublish}) {
  const recorder = useRef(null)
  const [mode, setMode] = useState('idle')
  const [sessions, setSessions] = useState([])
  const [session, setSession] = useState(null)
  const dirty=useRef(false)
  const [editing,setEditing]=useState(null)
  function update(saved){
    if(dirty.current && saved.draft.revision!==session?.draft?.revision){
      setEditing(session.draft)
    }else if(!dirty.current)setEditing(null)
    setSession(saved)
  }
  const [clip, setClip] = useState(null)
  const [error, setError] = useState('')
  const [interviewBusy,setInterviewBusy]=useState(false)
  const [busy, setBusy] = useState(false)
  const [seconds, setSeconds] = useState(300)
  const [caption,captionText]=useState('')
  const [skill,chooseSkill]=useState('')

  useEffect(() => {
    api(base).then(setSessions).catch(e => setError(e.message))
    return () => {
      recorder.current?.controller.abort()
      recorder.current = null
    }
  }, [])
  useEffect(() => () => { if (clip) URL.revokeObjectURL(clip.url) }, [clip])
  useEffect(() => {
    if (mode !== 'live') return
    const tick = setInterval(() => setSeconds(s => Math.max(0,s-1)), 1000)
    const stop = setTimeout(() => recorder.current?.stop(), 300000)
    return () => { clearTimeout(stop); clearInterval(tick) }
  }, [mode])

  async function record(live) {
    stopSpeech()
    setError('');captionText('')
    setMode('waiting')
    const controller=new AbortController()
    const active=recorder.current={controller}
    async function complete(blob,pending){
      setMode('saving')
      let result=await pending
      if(controller.signal.aborted)return
      if(result?.continued){
        try{
          result={session:await api(base,'POST',blob,controller.signal)}
        }catch{
          if(controller.signal.aborted)return
          // Keep the original in the browser so the elder can save it again.
        }
      }
      if(result?.session)setSession(result.session)
      else{
        setClip({blob,url:URL.createObjectURL(blob)})
        if(live)setError(tr('Live transcript unavailable. Check private recordings before saving this backup.',
          'लाइव प्रतिलेख उपलब्ध नहीं। बैकअप सहेजने से पहले निजी रिकॉर्डिंग देखें।',
          'Live transcript nahi mila. Backup save karne se pehle private recordings dekhein.'))
      }
      captionText('');setMode('idle')
    }
    try{
      const recording=await recordStudio(live,captionText,complete,controller.signal)
      if(controller.signal.aborted)return
      active.stop=recording.stop
      setSeconds(300)
      setMode('live')
    }catch{
      controller.abort()
      setMode('idle')
      setError(t("Microphone unavailable. Check browser permissions and try again."))
    }
  }

  async function run(task) {
    setError('')
    setBusy(true)
    try { await task() }
    catch(e) { setError(e.message) }
    finally { setBusy(false) }
  }

  function publish(e) {
    e.preventDefault()
    const data = new FormData(e.currentTarget)
    if(document.querySelector('#studio .conversation textarea')?.value.trim() &&
       !confirm(t("This interview answer is unsaved. Publish without it?")))return
    run(async () => {
      const lesson = await api(base+'/'+session.id+'/publish', 'POST', {
        title:data.get('title'), ...reviewData(data),
        selected:data.getAll('selected'),allow_excerpts:data.has('excerpts'),
        voice_clips:data.getAll('voice_clip'),
        revision:draft?.revision||0,difficulty:data.get('difficulty'),
        interview:data.getAll('approved').map(i=>draft.interview[Number(i)]),
        category:data.get('category'), steps:data.getAll('steps')
      })
      onPublish(lesson)
    })
  }

  const draft = session?.draft
  const saved=session?.edits
  const edits=saved?.revision===(draft?.revision||0)?saved:null
  const formDraft=editing?{...editing,interview:draft?.interview}:edits?{...draft,...edits}:draft
  function saveWork(e){
    const data=new FormData(e.currentTarget.form)
    run(async()=>{
      const fields={title:data.get('title'),category:data.get('category'),steps:data.getAll('steps'),
        revision:draft?.revision||0,difficulty:data.get('difficulty'),...reviewData(data)}
      await api(base+'/'+session.id+'/edits','PUT',fields)
      dirty.current=false
      const next=await api(base)
      setSessions(next);setSession(null);setEditing(null)
    })
  }
  async function voiceTurn(text,signal,first,take){
    let saved
    if(first){
      setSession(first)
      saved=await api(base+'/'+first.id+'/process','POST',undefined,signal)
    }else{
      saved=await api(base+'/'+session.id+'/interview','POST',{
        answer:text,index:draft.interview?.length||0,take
      },signal)
    }
    update(saved)
    const next=saved.draft.follow_up
    return {lines:[next||t("Your interview is complete. Review the lesson and choose what to publish.")],done:!next}
  }
  return <section id="studio">
    <small className="studioLabel"><Mic/>{session ? t("Review your lesson") : t("Voice studio")}</small>
    <h2>{session ? t("Teach it in three steps") : t("Share a skill")}</h2>
    {error && <p role="alert">{t(error)}</p>}
    {busy && <p role="status">{t("Working…")}</p>}
    {!session&&!clip&&mode==='idle'&&<label>{tr('What would you like to teach?','आप क्या सिखाना चाहते हैं?','Aap kya sikhana chahte hain?')}
      <select value={skill} onChange={e=>chooseSkill(e.target.value)}>
        <option value="">{tr('Choose a skill or start speaking','कौशल चुनें या बोलना शुरू करें','Skill chunein ya bolna shuru karein')}</option>
        {categories.map(c=><option key={c} value={c}>{t(c)}</option>)}
      </select></label>}
    <HandsFree label={t("Hands-free interview")} initialClip={!session}
      interview={session?{id:session.id,index:draft?.interview?.length||0,handsFree:true}:null}
      prompt={draft?.follow_up||((skill?t(skill)+'. ':'')+t("Tell me about a skill. What do you do, and how do you know when it is right?"))}
      notice={t("Your first recording and subsequent answers are saved privately. Review before publishing.")}
      disabled={busy||interviewBusy}
      hidden={!sarvam||!!clip||mode!=='idle'||!!(session&&!draft?.follow_up)}
      respond={voiceTurn}/>
    <fieldset disabled={busy}>
    {session ? <>
      <audio controls src={audioPath(session.id)}/>
      {!draft&&session.transcript&&<p>{session.transcript}</p>}
      {draft&&<label className="check">
        <input type="checkbox" checked={!!draft.shared} disabled={interviewBusy}
          onChange={()=>run(async()=>{
            setSession(await api(base+'/'+session.id+'/review','PATCH',{shared:!draft.shared}))
          })}/>
        {tr('Let admins review this recording, transcript, draft and interview answers until I uncheck this or publish.',
          'जब तक मैं यह विकल्प हटाऊँ या प्रकाशित करूँ, व्यवस्थापक यह रिकॉर्डिंग, प्रतिलेख, मसौदा और इंटरव्यू के जवाब देख सकते हैं।',
          'Jab tak main ise uncheck ya publish karoon, admins ye recording, transcript, draft aur interview ke jawaab dekh sakte hain.')}
      </label>}
      {draft ? <details><summary>{t("Read transcript")}</summary><p>{session.transcript}</p></details> :
        sarvam ? <><button className="gold" onClick={()=>run(async()=>{
          setSession(await api(base+'/'+session.id+'/process','POST'))
        })}>{t("Send to Sarvam for a draft")}</button>
        <p>{t("This sends your voice to Sarvam and replaces the draft fields below.")}</p></> :
        <p>{t("Write the steps below. AI drafting is disabled until a Sarvam key is configured.")}</p>}
      {draft&&(draft.follow_up||draft.interview?.length>0)&&
        <Interview onBusy={setInterviewBusy} session={session} update={update} Dictate={Dictate}/>}
      {draft&&sarvam&&<>
        {draft.needs_retry&&<p role="alert">{tr('Answer saved. Retry extraction to update the lesson.','जवाब सहेजा गया। फिर कोशिश करें।','Jawaab saved. Extraction phir karein.')}</p>}
        {editing&&<p role="status">{tr('A new draft is ready. Review it before publishing. Copy any edits first.','नया मसौदा तैयार है। अपने बदलाव पहले कॉपी करें।','Naya draft ready hai. Edits pehle copy karein.')}</p>}
        <button disabled={interviewBusy} onClick={()=>run(async()=>{
          if(dirty.current&&!confirm(tr('Replace unsaved edits with the latest extraction?','बदलाव हटाकर नया मसौदा देखें?','Edits hata kar naya draft dekhein?')))return
          const next=editing?session:await api(base+'/'+session.id+'/extract','POST')
          dirty.current=false;setEditing(null);setSession(next)
        })}>{editing?tr('Use updated draft','नया मसौदा खोलें','Naya draft kholein'):tr('Rebuild from interview','बातचीत से फिर बनाएँ','Interview se dobara banayein')}</button>
      </>}
      <form onSubmit={publish} onChange={()=>{dirty.current=true}}>
        <p>{t("Teaching as")} {user.name}</p>
        <div key={formDraft ? 'generated'+(formDraft.revision||0):'manual'}>
          <label>{t("Lesson title")}<input required name="title" defaultValue={formDraft?.title} maxLength="100" pattern=".*\S.*"/></label>
          <label>{t("Category")}<select name="category" defaultValue={edits?.category||skill||formDraft?.category||'Other'}>
            {categories.map(x=><option key={x} value={x}>{t(x)}</option>)}
          </select></label>
          {[0,1,2].map(i=><label key={i}>{t("Step")} {i+1}
            <textarea required name="steps" maxLength="1200" defaultValue={formDraft?.steps[i]}/>
          </label>)}
          {draft&&<Knowledge item={formDraft} review id={session.id}/>}
          <Review draft={formDraft} manual={!draft}/>
          {formDraft&&!editing&&<ClipReview session={session}/>}
        </div>
        <DraftNarration draft={formDraft}/>
        <button type="button" disabled={interviewBusy||!!editing} onClick={saveWork}>{tr('Save edits and finish for now','बदलाव सहेजकर बाद में जारी रखें','Edits save karke baad mein karein')}</button>
        <p>{tr('Saved text stays private. Select answers and audio again before publishing. Publishing shares your name, recording and lesson with the library.',
        'सहेजे बदलाव निजी हैं। प्रकाशित करने से पहले जवाब और ऑडियो फिर चुनें। प्रकाशन पर नाम, रिकॉर्डिंग और पाठ साझा होंगे।',
        'Saved edits private hain. Publish se pehle answers aur audio phir chunein. Publish karne par naam, recording aur lesson share honge.')}</p>
        <button disabled={interviewBusy||!!editing} className="green">{t("Approve and publish")}</button>
      </form>
      <button disabled={interviewBusy} onClick={()=>run(async()=>{
        if (!confirm(t("Delete this private recording and its draft?"))) return
        await api(base+'/'+session.id,'DELETE')
        setSessions(sessions.filter(s=>s.id!==session.id))
        setSession(null)
        setEditing(null);dirty.current=false
      })}>{t("Delete private recording")}</button>
    </> : clip ? <>
      <audio controls src={clip.url}/>
      <a download={'andaaza.'+clip.blob.type.split(';')[0].split('/')[1]} href={clip.url}>{t("Download recording")}</a>
      <p>{tr("Save privately to write a lesson. You can share a generated draft for admin review.",
        "पाठ लिखने के लिए निजी रूप से सहेजें। आप तैयार मसौदे को समीक्षा के लिए साझा कर सकते हैं।",
        "Lesson likhne ke liye privately save karein. Draft ko admin review ke liye share kar sakte hain.")}</p>
      <div className="actions"><button className="green" onClick={()=>run(async()=>{
        const saved = await api(base,'POST',clip.blob)
        setSession(saved)
        setClip(null)
      })}>{t("Save privately")}</button><button onClick={()=>setClip(null)}>{t("Discard")}</button></div>
    </> : <>
      {caption&&<p className="liveCaption" ref={node=>{if(node)node.scrollTop=node.scrollHeight}}>{caption}</p>}
      <div className="recordMode">
        {mode==='saving'?<p role="status">{tr('Finishing transcript and saving…','प्रतिलेख सहेजा जा रहा है…','Transcript save ho raha hai…')}</p>:
        mode==='live' ? <button className="green" onClick={()=>recorder.current.stop()}><Square/> {t("Stop recording")} · {Math.floor(seconds/60)}:{String(seconds%60).padStart(2,'0')}</button> :
        <button className="green" disabled={mode==='waiting'} onClick={()=>record(false)}><Mic/>{mode==='waiting'?t("Waiting for microphone…"):t("Start recording")}</button>}
        {mode==='idle'&&<p>{tr('Record up to five minutes. Start recording keeps audio on this device until you save.', 'पाँच मिनट तक रिकॉर्ड करें। सहेजने तक सामान्य रिकॉर्डिंग डिवाइस पर रहती है।','5 minute tak record karein. Normal recording save karne tak device par rahegi.')}</p>}
      </div>
      {sarvam&&mode==='idle'&&<div className="recordMode">
        <button type="button" className="gold" onClick={()=>record(true)}><Mic/>{tr('Live recording','लाइव रिकॉर्डिंग','Live recording')}</button>
        <p>{tr('Streams to Sarvam and saves privately when you stop.','आवाज़ सर्वम को जाती है और रुकने पर निजी रूप से सहेजी जाती है।','Audio Sarvam ko jaata hai aur stop par privately save hota hai.')}</p>
      </div>}
      {mode==='idle' && sessions.length>0 && <><h3>{t("Private recordings")}</h3>
        {sessions.map(s=><button key={s.id} onClick={()=>setSession(s)}>{s.edits?.title||s.draft?.title || 'Recording #'+s.id} →</button>)}</>}
    </>}
    </fieldset>
  </section>
}
