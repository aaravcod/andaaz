import {t,tr,locale,languageHeaders,stepLabel,Language} from './language'
import {HandsFree} from './HandsFree'
import {Companion,ReadAloud,stopSpeech} from './Conversation'
import React,{useEffect,useState,useRef} from 'react'
import {Eye,Ear,Hand,Wind,Mic,Square,Volume2,Star} from 'lucide-react'
import {api,audioPath} from './api'

const icons={smell:Wind,sight:Eye,touch:Hand,sound:Ear}
const senses=Object.keys(icons)
const fields={situation:t("What decision will the learner face?"),correct:t("Correct action"),alternative:t("Common mistake"),explanation:t("Why is that the right action?")}

export function Dictate({receive,text=t("Speak with Sarvam"),onBusy}){
  const rec=useRef(), [status,set]=useState(''),[error,report]=useState('')
  useEffect(()=>()=>{if(rec.current){
    rec.current.onstop=null
    rec.current.stream.getTracks().forEach(t=>t.stop())
  }},[])
  useEffect(()=>{onBusy?.(!!status)},[status,onBusy])
  async function start(e){
    stopSpeech()
    const el=e.currentTarget
    if(status==='live'){rec.current.stop();return}
    report('');set('waiting')
    let stream
    try{
      stream=await navigator.mediaDevices.getUserMedia({audio:true})
      if(!el.isConnected)return stream.getTracks().forEach(t=>t.stop())
      const r=rec.current=new MediaRecorder(stream), parts=[]
      r.ondataavailable=e=>parts.push(e.data)
      r.onstop=async()=>{
        stream.getTracks().forEach(t=>t.stop())
        set('working')
        try{
          const result=await api('/transcribe','POST',new Blob(parts,{type:r.mimeType}))
          if(el.isConnected)receive(result.text)
        }catch(e){report(e.message)}
        finally{set('')}
      }
      r.start();set('live')
      setTimeout(()=>{if(r.state==='recording')r.stop()},20000)
    }catch{
      stream?.getTracks().forEach(t=>t.stop());report(t("Check microphone access and try again."));set('')
    }
  }
  return <><button type="button" disabled={!!status&&status!=='live'} onClick={start}>
   {status==='live'?<><Square/>{t("Stop and transcribe")}</>:<><Mic/>{status?t("Please wait…"):text}</>}</button>
   {error&&<p role="alert">{t(error)}</p>}</>
}

function Signs({values={}}){
  const [chosen,pick]=useState(null)
  const active=values[chosen]?chosen:senses.find(k=>values[k])
  return <div className="signs">
    <small>{t("What to notice")}</small>
    <div>{senses.map(k=>{
      const Icon=icons[k]
      return <button key={k} type="button" aria-pressed={k===active} disabled={!values[k]} onClick={()=>pick(k)}><Icon/>{t(k)}</button>
    })}</div>
    <p aria-live="polite">{active?values[active]:t("Add a sign below to light up a sense.")}</p>
  </div>
}

export function Review({draft}){
  const [values,set]=useState(draft?.cues||{})
  const [question,ask]=useState(draft?.follow_up||t("How did you know it was ready?"))
  const [include,toggle]=useState(!!draft?.practice)
  const reply=useRef()
  const previous=useRef(draft?.cues)
  useEffect(()=>{
    if(previous.current===draft?.cues)return
    const old=previous.current||{}
    previous.current=draft?.cues
    set(values=>{
      const next={...values}
      for(const [k,v] of Object.entries(draft?.cues||{})){
        if(!values[k]||values[k]===old[k])next[k]=v
      }
      return next
    })
  },[draft])
  return <>
    <Signs values={values}/>
    {draft?.interview?.length>0&&<div>
      <h3>{t("Answers to publish")}</h3><p>{t("Tick the answers to include. Check the sensory cues separately.")}</p>
      {draft.interview.map((turn,i)=><label key={i} className="check">
        <input type="checkbox" name="approved" value={i}/> {turn.question} <br/>{turn.answer}
      </label>)}
    </div>}
    {!draft&&<><label>{t("Interview question")}<input name="follow_up" value={question} maxLength={1200} onChange={e=>ask(e.target.value)}/></label>
    <label>{t("Your answer")}<textarea ref={reply} name="answer" maxLength={1200}/></label>
    <Dictate receive={value=>reply.current.value=value}/></>}
    <details open={!!draft}><summary>{t("Review sensory cues")}</summary>
    {senses.map(k=><label key={k}>{locale==='en'?k[0].toUpperCase()+k.slice(1):t(k)}
      <input name={k} value={values[k]||''} maxLength={1200} onChange={e=>set({...values,[k]:e.target.value})}/>
    </label>)}</details>
    <label className="check"><input type="checkbox" name="include" checked={include} onChange={e=>toggle(e.target.checked)}/> {t("Include a practice decision")}</label>
    {include&&Object.entries(fields).map(([k,label])=><label key={k}>{label}
      <textarea name={k} required maxLength={1200} defaultValue={draft?.practice?.[k]}/></label>)}
  </>
}

export function reviewData(data){
  const values=keys=>Object.fromEntries(keys.map(k=>[k,data.get(k)?.trim()]).filter(([,v])=>v))
  return {cues:values(senses),...values(['follow_up','answer']),
          practice:data.get('include')?values(Object.keys(fields)):null}
}

const verdicts={correct:t("That’s right"),partial:t("Almost there"),incorrect:t("Try again"),unclear:t("Tell me more")}
const ratings={matches:t("Matches"),missing:t("Missing"),conflicts:t("Conflicts"),unsupported:t("Unverified")}

function FreePractice({lesson}){
  const [draft,write]=useState(''),[attempt,show]=useState(null)
  const [busy,wait]=useState(false),[listening,listen]=useState(false),[error,report]=useState('')
  const previous=attempt?.verdict==='partial'?attempt.text:null
  async function evaluate(text,signal){
    const result=await api('/lessons/'+lesson.id+'/practice','POST',{text,previous},signal)
    result.feedback=t(result.feedback)
    result.explanation=lesson.practice.explanation
    show({...result,text})
    write('')
    report('')
    const done=result.verdict==='correct'
    const lines=[result.feedback]
    if(done||result.verdict==='incorrect')lines.push(result.explanation)
    if(result.verdict==='incorrect')lines.push(t("Try again. What would you do and why?"))
    return {lines,done}
  }
  async function submit(e){
    e.preventDefault();stopSpeech();wait(true);report('')
    try{await evaluate(draft.trim())}
    catch(e){report(e.message)}
    finally{wait(false)}
  }
  return <div className="freePractice">
    <HandsFree label={t("Hands-free practice")} disabled={busy||listening}
      prompt={previous?attempt.feedback:lesson.practice.situation}
      notice={t("Explain your decision in your own words.")} respond={evaluate}/>
    {attempt&&<div className="feedback" role="status">
      <b>{verdicts[attempt.verdict]}</b>
      <p>{t("You said")} “{attempt.text}”</p>
      <div className="ratings"><span>{t("Action")} · {ratings[attempt.action]}</span><span>{t("Reason")} · {ratings[attempt.reason]}</span></div>
      <p>{attempt.feedback}</p>
      {['correct','incorrect'].includes(attempt.verdict)&&<><small>{t("Teacher’s explanation")}</small><p>{attempt.explanation}</p></>}
      <button type="button" onClick={()=>show(null)}>{t("Start over")}</button>
    </div>}
    <form onSubmit={submit}>
      <textarea aria-label={t("Your practice answer")} maxLength={1200} value={draft} disabled={busy||listening}
        onChange={e=>write(e.target.value)} placeholder={previous?t("Add the missing detail…"):t("What would you do and why?")}/>
      <fieldset disabled={busy}><div className="actions">
        <Dictate receive={write} onBusy={listen} text={t("Dictate answer")}/>
        <button className="green" disabled={listening||!draft.trim()}>{busy?t("Checking…"):t("Check my answer")}</button>
      </div></fieldset>
      {error&&<p role="alert">{t(error)}</p>}
    </form>
    <small>{t("Or choose an action")}</small>
  </div>
}

function Practice({lesson,elder}){
  const p=lesson.practice
  const [choices]=useState(()=>Math.random()<.5?[p.correct,p.alternative]:[p.alternative,p.correct])
  const [selected,choose]=useState(null),[heard,show]=useState('')
  const correct=selected===p.correct
  function play(){
    if(!window.speechSynthesis)return
    speechSynthesis.cancel()
    const voice=new SpeechSynthesisUtterance(p.explanation)
    voice.lang=locale!=='en'||/[\u0900-\u097f]/.test(p.explanation)?'hi-IN':'en-IN'
    voice.rate=.87
    speechSynthesis.speak(voice)
  }
  function answer(value){
    choose(value)
    if(value!==p.correct)play()
    else window.speechSynthesis?.cancel()
  }
  function recognise(text){
    const clean=text.toLowerCase().replace(/[.,!?।]/g,'').trim()
    const index=['one','1','option one','option 1','एक','१','ek','option ek','विकल्प एक','ஒன்று','ஒன்னு','முதல் விருப்பம்','௧','এক','১','প্রথম বিকল্প'].includes(clean)?0:
      ['two','2','option two','option 2','दो','२','do','option do','विकल्प दो','இரண்டு','ரெண்டு','இரண்டாவது விருப்பம்','௨','দুই','২','দ্বিতীয় বিকল্প'].includes(clean)?1:
      choices.findIndex(c=>c.toLowerCase().replace(/[.,!?।]/g,'').trim()===clean)
    show(t('You said')+' “'+text+'”'+(index<0?tr('. Say one or two, or choose below.','। एक या दो कहें या नीचे चुनें।','. Ek ya do bolein ya neeche chunein.') : ''))
    if(index>=0)answer(choices[index])
  }
  return <div className="practice">
    <small>{t("Practise the decision")}</small><p>{p.situation}</p>
    {!elder&&<FreePractice lesson={lesson}/>}
    {choices.map((c,i)=><button className="choice" key={i} aria-pressed={selected===c} onClick={()=>{show('');answer(c)}}>{i+1}. {c}</button>)}
    <Dictate text={t("Say one or two with Sarvam")} receive={recognise}/>
    {heard&&<p>{heard}</p>}
    {selected&&<div className="feedback" role="status"><b>{correct?t("That’s right"):t("Try again")}</b>
      <p>{p.explanation}</p>
      {window.speechSynthesis&&<button onClick={play}><Volume2/>{t("Replay simulated voice")}</button>}
      {lesson.recording_id&&<><p>{t("Original lesson recording")}</p><audio controls src={audioPath(lesson.recording_id)}/></>}
    </div>}
  </div>
}

function TranslateText({text}){
  const [translation,set]=useState(''),[busy,wait]=useState(false),[error,report]=useState('')
  async function translate(){
    wait(true);report('')
    try{set((await api('/translate','POST',{text})).text)}
    catch(e){report(e.message)}
    finally{wait(false)}
  }
  return translation?<div className="source">
    <small>{t('Translated by Sarvam')}</small><p>{translation}</p><ReadAloud text={translation}/>
  </div>:<>
    <button type="button" className="translateText" disabled={busy} onClick={translate}>
      {busy?t('Translating…'):tr('Translate with Sarvam','सर्वम से अनुवाद करें','Sarvam se translate karein')}
    </button>
    {error&&<p role="alert">{t(error)}</p>}
  </>
}

function LessonFeedback({id}){
  const path='/lessons/'+id+'/feedback'
  const [data,set]=useState(null),[error,report]=useState(''),[busy,wait]=useState(false),[sent,confirm]=useState(false)
  useEffect(()=>{api(path).then(set).catch(e=>report(e.message))},[path])
  function change(values){set({...data,...values});confirm(false)}
  async function submit(e){
    e.preventDefault();wait(true);report('')
    try{set(await api(path,'POST',data));confirm(true)}
    catch(e){report(e.message)}
    finally{wait(false)}
  }
  return <details className="lessonRating">
    <summary>{tr('Rate this lesson','पाठ को रेटिंग दें','Lesson ko rate karein')}</summary>
    <p>{tr('Admins can read your feedback without your account details. You can update it anytime.',
      'व्यवस्थापक आपकी राय बिना खाते के विवरण के देख सकते हैं। आप इसे कभी भी बदल सकते हैं।',
      'Admins aapka feedback bina account details ke padh sakte hain. Aap ise kabhi bhi badal sakte hain.')}</p>
    {data&&<form onSubmit={submit}><fieldset disabled={busy}>
      <div className="actions">{[1,2,3,4,5].map(r=><button key={r} type="button"
        aria-label={r+tr(' out of 5',' / 5',' out of 5')} aria-pressed={r===data.rating} onClick={()=>change({rating:r})}>
        <Star fill={data.rating>=r?'#ffcd75':'none'}/></button>)}</div>
      <label>{tr('Comment or correction (optional)','सुझाव या सुधार (वैकल्पिक)','Comment ya correction (optional)')}
        <textarea maxLength={1000} value={data.comment||''} onChange={e=>change({comment:e.target.value})}/></label>
      <button className="green" disabled={!data.rating||sent}>{tr('Save feedback','राय सहेजें','Feedback save karein')}</button>
      {sent&&<p role="status">{tr('Feedback saved','राय सहेजी गई','Feedback save ho gaya')}</p>}
    </fieldset></form>}
    {error&&<p role="alert">{t(error)}</p>}
  </details>
}

export function LessonTools({lesson,elder}){
  const [thread,set]=useState(null),[error,report]=useState('')
  const path='/lessons/'+lesson.id+'/questions'
  useEffect(()=>{api(path).then(set).catch(e=>report(e.message))},[path])
  return <>
    {Object.keys(lesson.cues||{}).length>0&&<Signs values={lesson.cues}/>}
    {lesson.answer&&<blockquote>{lesson.follow_up}<p>{lesson.answer}</p></blockquote>}
    {lesson.interview?.map((turn,i)=><details className="turn" key={i}><summary>{turn.question}</summary><p>{turn.answer}</p></details>)}
    {!elder&&<Companion lesson={lesson} thread={thread} Dictate={Dictate}
      onSent={result=>set(prev=>({...prev,questions:[...prev.questions,result]}))}/>}
    {lesson.practice&&<Practice lesson={lesson} elder={elder}/>}
    {!elder&&<LessonFeedback id={lesson.id}/>}
    {error&&<p role="alert">{t(error)}</p>}
    {thread?.available&&<div className="discussion"><small>{t("Ask")} {lesson.teacher}</small>
      {thread.questions.map((q,i)=><div key={i}><h4>{q.question}</h4><TranslateText text={q.question}/><p>{q.answer||t("Waiting for the elder’s reply")}</p>{q.answer&&<TranslateText text={q.answer}/>}</div>)}
    </div>}
  </>
}

export function Inbox(){
  const [rows,set]=useState(null),[error,report]=useState('')
  const load=()=>api('/elder/questions').then(set).catch(e=>report(e.message))
  useEffect(()=>{load()},[])
  async function answer(e,id){
    e.preventDefault()
    try{
      await api('/elder/questions/'+id+'/answer','POST',{text:e.currentTarget.elements.reply.value})
      set(prev=>prev.filter(q=>q.id!==id))
    }catch(e){report(e.message)}
  }
  return <section className="inbox"><h2>{t("Learner questions")}</h2><button onClick={load}>{t("Refresh inbox")}</button>
    {error&&<p role="alert">{t(error)}</p>}
    {rows?.length===0&&<p>{t("No unanswered questions yet.")}</p>}
    {rows?.map(q=><form key={q.id} onSubmit={e=>answer(e,q.id)}>
      <small>{q.priority&&tr('Priority · ','प्राथमिकता · ','Priority · ')}{q.title}</small><h3>{q.question}</h3><TranslateText text={q.question}/>
      <textarea id={"reply-"+q.id} name="reply" required maxLength={1200} aria-label={t("Your answer")}/>
      <Dictate receive={text=>document.getElementById('reply-'+q.id).value=text}/>
      <button className="green">{t("Add answer to lesson")}</button>
    </form>)}
  </section>
}
