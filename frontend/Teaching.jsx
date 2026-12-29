import {t,tr,locale,languageHeaders,stepLabel,Language} from './language'
import {HandsFree} from './HandsFree'
import {Companion} from './Conversation'
import {ReadAloud,stopSpeech,openMicrophone,useSpotlight,signLines} from './Narration'
import React,{useEffect,useState,useRef} from 'react'
import {Eye,Ear,Hand,Wind,Mic,Square,Star,Volume2,Check,ArrowRight} from 'lucide-react'
import {api} from './api'
import {recordStudio} from './voiceStream'
import {useUpdates,useQuestionFocus,refreshUpdates,VoiceReply,ReadMarker} from './Notifications'
import {OriginalClip,clipPath} from './VoiceClips'

const icons={smell:Wind,sight:Eye,touch:Hand,sound:Ear}
const senses=Object.keys(icons)
const fields={situation:t("What decision will the learner face?"),correct:t("Correct action"),alternative:t("Common mistake"),explanation:t("Why is that the right action?")}

export function Dictate({receive,text=t("Speak with Sarvam"),onBusy,interview}){
  const rec=useRef(), [status,set]=useState(''),[error,report]=useState('')
  useEffect(()=>()=>{if(rec.current){
    rec.current.onstop=null
    rec.current.stream?.getTracks().forEach(t=>t.stop())
    rec.current.controller?.abort()
  }},[])
  useEffect(()=>{onBusy?.(!!status)},[status,onBusy])
  async function start(e){
    stopSpeech()
    const el=e.currentTarget
    if(status==='live'){rec.current.stop();return}
    report('');set('waiting')
    let stream
    try{
      if(interview){
        const controller=new AbortController()
        const active=rec.current={controller}
        const recording=await recordStudio(false,null,async blob=>{
          set('working')
          try{
            const result=await api('/transcribe','POST',blob,controller.signal,interview)
            if(el.isConnected)receive(result.text,result.take)
          }catch(e){if(!controller.signal.aborted)report(e.message)}
          finally{set('')}
        },controller.signal)
        active.stop=recording.stop
        set('live')
        setTimeout(recording.stop,20000)
        return
      }
      stream=await openMicrophone({audio:true})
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

const levels=[[26,12,30,14,24],[15,20,12,18,13],[6,9,6,8,6]]

function Signs({values={},lesson}){
  const guide=lesson?.stages
  const [n,go]=useState(0),[mark,glow]=useState(null),[heard,hear]=useState([]),[solo,play]=useState(null)
  const box=useRef(),last=useRef(null)
  const turn=stage=>{go(stage);hear([])}
  useSpotlight(next=>{
    if(next&&next.lesson!==lesson?.id)next=null
    const old=last.current
    if(old?.point===next?.point&&old?.stage===next?.stage)return
    last.current=next
    if(old)hear(list=>[...list,old.point])
    if(next?.stage!=null&&next.stage!==(old?old.stage:n))turn(next.stage)
    glow(next?.point||null)
  })
  useEffect(()=>{
    if(mark)box.current?.querySelector('.glowing')?.scrollIntoView({block:'nearest',
      behavior:matchMedia('(prefers-reduced-motion: reduce)').matches?'auto':'smooth'})
  },[mark,n])
  const step=guide?.steps[n]
  const signs=step?step.signs:values
  const shown=Object.keys(signs).filter(k=>icons[k]&&signs[k]) // Same order as the voice.
  const state=point=>mark===point?' glowing':heard.includes(point)?' heard':''
  function listen(point){
    if(mark===point)return stopSpeech()
    hear([])
    play({id:Date.now(),line:{text:signs[point],mark:{lesson:lesson.id,point,...(guide&&{stage:n})}}})
  }
  return <div className="signs" ref={box}>
    <small>{t("What to notice")}</small>
    {guide&&<><h3>{guide.question}</h3>
      <div className="stages" role="group" aria-label={guide.question}>{guide.steps.map((s,i)=>
        <button key={i} type="button" aria-pressed={i===n} onClick={()=>{stopSpeech();turn(i)}}>{s.label}</button>)}</div></>}
    {shown.map(k=>{
      const Icon=icons[k]
      const row=<><span className="tile" style={k==='sight'&&step?.color?{background:step.color,color:'#fff'}:undefined}>
          {k==='sound'&&step?<span className="bars" aria-hidden="true">{levels[n].map((h,i)=><i key={i} style={{height:h}}/>)}</span>:<Icon/>}</span>
        <span><small>{t(k)}</small>{signs[k]}</span></>
      return <React.Fragment key={k}>
        {lesson?<button type="button" className={'sign'+state(k)} onClick={()=>listen(k)}>{row}{heard.includes(k)&&mark!==k?<Check/>:<Volume2/>}</button>
          :<div className="sign">{row}</div>}
        {lesson&&<OriginalClip item={lesson} field={'cues.'+k}/>}
      </React.Fragment>
    })}
    {!shown.length&&<p>{t("Add a sign below to light up a sense.")}</p>}
    {step&&<div className={'meaning'+(n===guide.steps.length-1?' ready':'')} aria-live={mark?'off':'polite'}>
      <p className={state('means')}>{step.means}</p>
      <p className={'act'+state('act')}><ArrowRight/>{step.act}</p>
    </div>}
    {lesson&&<ReadAloud lessonId={lesson.id} text={signLines(lesson)} label={guide?tr('Hear the change','बदलाव सुनें','Badlaav sunein'):tr('Hear the signs','संकेत सुनें','Sanket sunein')}/>}
    {solo&&<div className="solo"><ReadAloud key={solo.id} auto lessonId={lesson.id} text={[solo.line]}/></div>}
  </div>
}

export function Review({draft,manual=!draft}){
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
    {manual&&<><label>{t("Interview question")}<input name="follow_up" value={question} maxLength={1200} onChange={e=>ask(e.target.value)}/></label>
    <label>{t("Your answer")}<textarea ref={reply} name="answer" maxLength={1200} defaultValue={draft?.answer}/></label>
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
    show({...result,text,manual:!signal,attemptId:Date.now()})
    write('')
    report('')
    const done=result.verdict==='correct'
    const lines=[result.feedback]
    const clip=clipPath(lesson,'practice.explanation')
    if(done||result.verdict==='incorrect')lines.push(clip?{clip,text:result.explanation}:result.explanation)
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
    <HandsFree lessonId={lesson.id} label={t("Hands-free practice")} disabled={busy||listening}
      prompt={previous?attempt.feedback:lesson.practice.situation}
      notice={t("Explain your decision in your own words.")} respond={evaluate}/>
    {attempt&&<div className="feedback" role="status">
      <b>{verdicts[attempt.verdict]}</b>
      <p>{t("You said")} “{attempt.text}”</p>
      <div className="ratings"><span>{t("Action")} · {ratings[attempt.action]}</span><span>{t("Reason")} · {ratings[attempt.reason]}</span></div>
      <p>{attempt.feedback}</p>
      <ReadAloud lessonId={lesson.id} text={[attempt.feedback,...(['correct','incorrect'].includes(attempt.verdict)&&!lesson.clips?.['practice.explanation']?[attempt.explanation]:[])]}
        label={tr('Hear feedback','सुझाव सुनें','Feedback sunein')}/>
      {['correct','incorrect'].includes(attempt.verdict)&&<><small>{t("Teacher’s explanation")}</small><p>{attempt.explanation}</p></>}
      {['correct','incorrect'].includes(attempt.verdict)&&<OriginalClip key={attempt.attemptId} item={lesson} field="practice.explanation" autoPlay={attempt.manual&&attempt.verdict==='incorrect'}/>}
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
  const [progressError,reportProgress]=useState('')
  const p=lesson.practice
  const [choices]=useState(()=>Math.random()<.5?[p.correct,p.alternative]:[p.alternative,p.correct])
  const [selected,choose]=useState(null),[heard,show]=useState('')
  const correct=selected===p.correct
  const clip=clipPath(lesson,'practice.explanation')
  const [attemptId,retry]=useState(0)
  function answer(value){
    stopSpeech()
    choose(value)
    retry(n=>n+1)
    if(!elder){
      reportProgress('')
      api('/lessons/'+lesson.id+'/practice-choice','POST',{correct:value===p.correct,version:lesson.version||1})
        .catch(e=>reportProgress(e.message))
    }
  }
  function recognise(text){
    const normalize=value=>value.normalize('NFC').toLowerCase().replace(/[.,!?।॥]/g,'').trim()
    const clean=normalize(text)
    const spoken=[
      ['one','1','option one','option 1','एक','१','ek','option ek','विकल्प एक','ஒன்று','ஒன்னு','முதல் விருப்பம்','௧','এক','১','প্রথম বিকল্প',
       'ఒకటి','౧','पहिला','એક','૧','ಒಂದು','೧','ഒന്ന്','൧','ਇੱਕ','ਇਕ','੧','ଏକ','୧'],
      ['two','2','option two','option 2','दो','२','do','option do','विकल्प दो','இரண்டு','ரெண்டு','இரண்டாவது விருப்பம்','௨','দুই','২','দ্বিতীয় বিকল্প',
       'రెండు','౨','दोन','दुसरा','બે','૨','ಎರಡು','೨','രണ്ട്','൨','ਦੋ','੨','ଦୁଇ','୨']
    ]
    const number=spoken.findIndex(words=>words.some(word=>normalize(word)===clean))
    const index=number>=0?number:choices.findIndex(c=>normalize(c)===clean)
    show(t('You said')+' “'+text+'”'+(index<0?tr('. Say one or two, or choose below.','। एक या दो कहें या नीचे चुनें।','. Ek ya do bolein ya neeche chunein.') : ''))
    if(index>=0)answer(choices[index])
  }
  return <div className="practice">
    <small>{t("Practise the decision")}</small><p>{p.situation}</p>
    <ReadAloud lessonId={lesson.id} text={p.situation} label={tr('Hear the scenario','स्थिति सुनें','Situation sunein')}/>
    {!elder&&<FreePractice lesson={lesson}/>}
    <ReadAloud lessonId={lesson.id} text={choices} label={tr('Hear both choices','दोनों विकल्प सुनें','Dono options sunein')}/>
    {choices.map((c,i)=><button className="choice" key={i} aria-pressed={selected===c} onClick={()=>{show('');answer(c)}}>{i+1}. {c}</button>)}
    <Dictate text={t("Say one or two with Sarvam")} receive={recognise}/>
    {heard&&<p>{heard}</p>}
    {progressError&&<p role="alert">{progressError}</p>}
    {selected&&<div className="feedback" role="status"><b>{correct?t("That’s right"):t("Try again")}</b>
      <p>{p.explanation}</p>
      {clip?<OriginalClip key={attemptId} item={lesson} field="practice.explanation" autoPlay={!correct}/>:
        <ReadAloud key={attemptId} lessonId={lesson.id} auto={!correct} text={p.explanation}
          label={tr('Hear explanation','कारण सुनें','Explanation sunein')}/>}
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

export function LessonTools({lesson,elder,target,notices}){
  const path='/lessons/'+lesson.id+'/questions'
  const {data:thread,error,reload}=useUpdates(path)
  useQuestionFocus(target,thread?.questions)
  return <>
    {Object.keys(lesson.cues||{}).length>0&&<Signs values={lesson.cues} lesson={lesson}/>}
    {lesson.answer&&<blockquote>{lesson.follow_up}<p>{lesson.answer}</p><ReadAloud lessonId={lesson.id} text={[lesson.follow_up,lesson.answer]} label={t('Listen')}/></blockquote>}
    {lesson.interview?.map((turn,i)=><details className="turn" key={i}><summary>{turn.question}</summary><p>{turn.answer}</p><ReadAloud lessonId={lesson.id} text={[turn.question,turn.answer]} label={t("Listen")}/><OriginalClip item={lesson} field={'interview.'+i}/></details>)}
    {!elder&&<Companion lesson={lesson} thread={thread} Dictate={Dictate}
      onSent={reload}/>}
    {lesson.practice&&<Practice lesson={lesson} elder={elder}/>}
    {!elder&&<LessonFeedback id={lesson.id}/>}
    {error&&<p role="alert">{t(error)}</p>}
    {thread?.available&&<div className="discussion"><small>{t("Ask")} {lesson.teacher}</small>
      {thread.questions.map(q=><div key={q.id} id={'question-'+q.id} tabIndex={-1}>
        <ReadMarker notices={notices} question={q.id}/>
        <h4>{q.question}</h4><ReadAloud lessonId={q.answer?lesson.id:undefined} text={[q.question,q.answer]} label={t('Listen')}/>
        <TranslateText text={q.question}/><p aria-live="polite">{q.answer||t("Waiting for the elder’s reply")}</p>
        {q.voice&&<VoiceReply id={q.id}/>}
        {q.answer&&<TranslateText text={q.answer}/>}</div>)}
    </div>}
  </>
}

function ReplyForm({q,notices}){
  const [note,saveNote]=useState(q.note)
  const [reply,write]=useState(q.note?.transcript||'')
  const [share,allow]=useState(false),[status,set]=useState(''),[error,report]=useState('')
  const [dictating,listen]=useState(false),[seconds,count]=useState(60)
  const capture=useRef()
  const path='/elder/questions/'+q.id
  const live=status==='recording'
  const busy=!!status||dictating
  useEffect(()=>()=>capture.current?.controller.abort(),[])
  useEffect(()=>{
    if(!live)return
    const tick=setInterval(()=>count(n=>Math.max(0,n-1)),1000)
    const timeout=setTimeout(()=>capture.current?.stop(),60000)
    return ()=>{clearInterval(tick);clearTimeout(timeout)}
  },[live])
  async function record(){
    stopSpeech()
    if(live){capture.current.stop();return}
    if(reply.trim()&&!confirm(tr('Replace this draft with a new voice note?','नए संदेश से मसौदा बदलें?','Naye voice note se draft badlein?')))return
    report('');set('connecting')
    const controller=new AbortController()
    const active=capture.current={controller}
    try{
      const recording=await recordStudio(false,null,async blob=>{
        set('working')
        try{
          const next=await api(path+'/voice','POST',blob,controller.signal)
          saveNote(next);write(next.transcript);allow(false)
        }catch(e){if(!controller.signal.aborted)report(e.message)}
        finally{set('')}
      },controller.signal,60*50)
      active.stop=recording.stop
      count(60);set('recording')
    }catch{
      controller.abort();set('');report(t('Check microphone access and try again.'))
    }
  }
  async function remove(){
    stopSpeech();set('working');report('')
    try{
      await api(path+'/voice/'+note.token,'DELETE')
      saveNote(null);allow(false)
    }catch(e){report(e.message)}
    finally{set('')}
  }
  async function submit(e){
    e.preventDefault()
    if(busy||!reply.trim()||reply.length>1200)return
    stopSpeech();report('');set('working')
    try{
      await api(path+'/answer','POST',{text:reply,voice_token:note?.token,publish_voice:share})
      refreshUpdates()
    }catch(e){report(e.message);set('')}
  }
  return <form id={'question-'+q.id} tabIndex={-1} onSubmit={submit}>
    <small>{q.priority&&tr('Priority · ','प्राथमिकता · ','Priority · ')}{q.title}</small>
    <h3>{q.question}</h3>
    <ReadMarker notices={notices} question={q.id}/>
    <fieldset disabled={busy}><ReadAloud text={q.question}/><TranslateText text={q.question}/></fieldset>
    <div className="replyRecorder">
      <button type="button" className="gold" disabled={busy&&!live} onClick={record}>
        {live?<><Square/>{t('Stop recording')} · {seconds}s</>:<><Mic/>{note?tr('Record again','फिर रिकॉर्ड करें','Phir record karein'):tr('Record voice note','आवाज़ में जवाब दें','Voice note record karein')}</>}
      </button>
      <p className="note" role="status">{status&&!live?t('Please wait…'):
        tr('Up to 60 seconds. Sarvam transcribes the note. It stays private until you share it.',
        '60 सेकंड तक। सर्वम आवाज़ को लिखेगा। साझा करने तक रिकॉर्डिंग निजी रहेगी।',
        '60 seconds tak. Sarvam note ko text mein badlega. Share karne tak recording private hai.')}</p>
      {note&&<>
        <audio controls preload="none" key={note.token} src={'/api/questions/'+q.id+'/voice'}/>
        <button type="button" disabled={busy} onClick={remove}>{tr('Remove audio and keep text','आवाज़ हटाएँ और शब्द रखें','Audio hata kar text rakhein')}</button>
      </>}
    </div>
    <textarea id={'reply-'+q.id} name="reply" required maxLength={1200} value={reply} disabled={busy}
      onChange={e=>write(e.target.value)} aria-label={t('Your answer')}/>
    {reply.length>1200&&<p role="alert">{tr('Shorten the transcript to 1200 characters.','जवाब 1200 अक्षरों तक रखें।','Jawaab 1200 characters tak rakhein.')}</p>}
    {!note&&<fieldset disabled={!!status}><Dictate receive={write} onBusy={listen}/></fieldset>}
    <fieldset disabled={busy}>
      <ReadAloud text={()=>reply} label={tr('Preview answer','जवाब सुनें','Jawaab sunein')}/>
      {note&&<label className="check"><input type="checkbox" checked={share} onChange={e=>allow(e.target.checked)}/>
        {tr('Share my full voice note with everyone who can open this lesson. Otherwise only the text is published and the audio is deleted.',
        'पाठ देखने वालों के साथ पूरी रिकॉर्डिंग साझा करें। अन्यथा केवल शब्द प्रकाशित होंगे और रिकॉर्डिंग हट जाएगी।',
        'Lesson dekhne walon se poora voice note share karein. Warna sirf text publish hoga aur audio delete ho jaayega.')}</label>}
      <button className="green" disabled={!reply.trim()||reply.length>1200}>{t('Add answer to lesson')}</button>
    </fieldset>
    {error&&<p role="alert">{t(error)}</p>}
  </form>
}

export function Inbox({target,notices}){
  const {data:rows,error,reload}=useUpdates('/elder/questions')
  useQuestionFocus(target,rows)
  return <section className="inbox"><h2>{t('Learner questions')}</h2><button onClick={reload}>{t('Refresh inbox')}</button>
    {error&&<p role="alert">{t(error)}</p>}
    {rows?.length===0&&<p>{t('No unanswered questions yet.')}</p>}
    {rows?.map(q=><ReplyForm key={q.id} q={q} notices={notices}/>)}
  </section>
}
