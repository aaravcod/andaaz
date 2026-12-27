import {t,tr,locale,languageHeaders,stepLabel,Language} from './language'
import {HandsFree} from './HandsFree'
import {Evidence} from './Knowledge'
import React,{useState,useEffect,useRef} from 'react'
import {Volume2, Square, ArrowRight, MessageCircle} from 'lucide-react'
import {api} from './api'

let activeAudio
export function stopSpeech(){
  activeAudio?.pause()
  document.querySelectorAll('dialog audio[controls]').forEach(a=>a.pause())
  window.speechSynthesis?.cancel()
}

export function ReadAloud({text}){
  const ref=useRef(null),[busy,wait]=useState(false),[playing,play]=useState(false)
  const [error,report]=useState('')
  useEffect(()=>{
    const player=ref.current
    return ()=>{player.pause();if(player.src) URL.revokeObjectURL(player.src)}
  },[])
  async function speak(){
    const player=ref.current
    if(playing){player.pause();return}
    wait(true);report('')
    try{
      if(!player.src){
        const response=await fetch('/api/speech',{method:'POST',
          headers:{'Content-Type':'application/json',...languageHeaders,'X-Andaaza':'1'},body:JSON.stringify({text})})
        if(!response.ok)throw Error('Sarvam audio unavailable. Try again.')
        const blob=await response.blob()
        if(!player.isConnected)return
        player.src=URL.createObjectURL(blob)
      }
      stopSpeech()
      activeAudio=player
      player.currentTime=0
      await player.play()
    }catch{report('Sarvam audio unavailable. Try again.')}
    finally{wait(false)}
  }
  return <>
    <button type="button" className="read" onClick={speak} disabled={busy}>
      {playing?<Square/>:<Volume2/>}{playing?t("Stop audio"):busy?t("Preparing audio…"):t("Listen with Sarvam")}
    </button>
    <audio hidden style={{display:'none'}} ref={ref} onPlay={()=>play(true)} onPause={()=>play(false)}/>
    {error&&<p role="alert">{t(error)}</p>}
  </>
}

export function Interview({session,update,Dictate,onBusy}){
  const draft=session.draft, turns=draft.interview||[]
  const [reply,setReply]=useState(''),[busy,wait]=useState(false),[error,report]=useState('')
  const [listening,listen]=useState(false)
  useEffect(()=>{onBusy(listening||busy)},[listening,busy,onBusy])
  async function submit(finish){
    stopSpeech()
    wait(true);report('')
    try{
      const data=await api('/elder/sessions/'+session.id+'/interview','POST',{
        index:turns.length, answer:reply.trim(),finish
      })
      update(data)
      setReply('')
    }catch(e){report(e.message)}
    finally{wait(false)}
  }
  return <section className="conversation">
    <small>{t("Voice interview")} · {turns.length}/5</small>
    {turns.map((t,i)=><details key={i} className="turn">
      <summary>{t.question}</summary><p>{t.answer}</p>
    </details>)}
    {draft.follow_up?<div>
      <h3 aria-live="polite">{draft.follow_up}</h3>
      <ReadAloud key={draft.follow_up} text={draft.follow_up}/>
      <label>{t("Your interview answer")}<textarea value={reply} maxLength={1200}
        disabled={busy||listening} onChange={e=>setReply(e.target.value)} placeholder={t("Speak or type what you noticed…")}/></label>
      <fieldset disabled={busy}>
        <Dictate text={t("Record answer with Sarvam")} receive={setReply} onBusy={listen}/>
        <div className="actions">
          <button type="button" className="green" disabled={listening||!reply.trim()} onClick={()=>submit(false)}>
            {busy?t("Saving…"):turns.length===4?t("Save last answer"):t("Save and continue")}<ArrowRight/>
          </button>
          {turns.length<4&&<button type="button" disabled={listening||!reply.trim()} onClick={()=>submit(true)}>{t("Save and finish")}</button>}
        </div>
      </fieldset>
      <p className="note">{t("Continue sends the interview to Sarvam for the next question. Finish saves this answer without asking another.")}</p>
    </div>:<p role="status">{t("Interview complete. Review the lesson below.")}</p>}
    {error&&<p role="alert">{t(error)}</p>}
  </section>
}

export function Companion({lesson,thread,onSent,Dictate}){
  const [question,write]=useState(''),[chat,setChat]=useState([])
  const [error,report]=useState(''),[busy,wait]=useState(false),[listening,listen]=useState(false)
  const [sent,mark]=useState([])
  const last=useRef(null)
  useEffect(()=>{if(chat.length)last.current?.scrollIntoView({block:'nearest'})},[chat])
  async function answer(text,signal){
    const result=await api('/lessons/'+lesson.id+'/companion','POST',{
      text,history:chat.slice(-3).map(entry=>entry.question)
    },signal)
    setChat(prev=>[...prev,{question:text,...result}])
    return {lines:result.supported?result.sources.map(s=>s.translation||s.text):
      [t("I could not find an answer in this lesson. You can ask another question.")]}
  }
  async function ask(e){
    e.preventDefault()
    const text=question.trim()
    if(!text)return
    stopSpeech();report('');wait(true)
    try{
      await answer(text)
      write('')
    }catch(e){report(e.message)}
    finally{wait(false)}
  }
  async function send(text){
    report('');wait(true)
    try{
      const result=await api('/lessons/'+lesson.id+'/questions','POST',{text})
      onSent(result)
      mark([...sent,text])
      if(question.trim()===text)write('')
    }catch(e){report(e.message)}
    finally{wait(false)}
  }
  function forward(text){
    if(sent.includes(text)||thread?.questions.some(q=>q.question===text&&!q.answer))return <p>{t("Sent to")} {lesson.teacher}</p>
    return <button type="button" disabled={busy||listening||!text} onClick={()=>send(text)}>{t("Send to")} {lesson.teacher}<ArrowRight/></button>
  }
  return <section className="conversation">
    <small><MessageCircle/>{t("Lesson companion")}</small>
    <p className="note">{t("Ask Sarvam to find the teacher’s words in this lesson. Questions stay out of the inbox until you send them to the teacher.")}</p>
    <HandsFree label={t("Hands-free conversation")} disabled={busy||listening}
      prompt={locale==='ta'?`${lesson.title} பற்றி என்ன தெரிந்துகொள்ள விரும்புகிறீர்கள்?`:locale==='bn'?`${lesson.title} সম্পর্কে কী জানতে চান?`:tr('What would you like to know about '+lesson.title+'?',lesson.title+' के बारे में क्या जानना चाहते हैं?',lesson.title+' ke baare mein kya jaanna chahte hain?')}
      notice={t("Ask follow-up questions out loud.")} respond={answer}/>
    <div aria-live="polite">{chat.map((entry,i)=><div className="turn" key={i} ref={last}>
      <h4>{entry.question}</h4>
      {entry.supported?entry.sources.map(source=><div key={source.id} className="source">
        <small>{sourceLabel(source.label)}</small>
        {source.context&&<div>{source.context}</div>}
        <p>{source.translation||source.text}</p>
        <Evidence source={source.source}/>
        {source.translation&&<details><summary>{t('Original')}</summary>{source.text}</details>}
        <ReadAloud text={source.translation||source.text}/>
      </div>):<>
        <p>{t("I couldn’t find an answer in this lesson.")}</p>
        {thread?.available?forward(entry.question):<p>{t("This example has no teacher inbox.")}</p>}
      </>}
    </div>)}</div>
    <form onSubmit={ask}>
      <textarea aria-label="Question" value={question} onChange={e=>write(e.target.value)}
        disabled={busy||listening} maxLength={1200} placeholder={t("What would you like to know?")}/>
      <fieldset disabled={busy}>
        <Dictate receive={write} onBusy={listen} text={t("Record question with Sarvam")}/>
        <div className="actions">
          <button className="green" disabled={listening||!question.trim()}>{busy?t("Working…"):t("Ask companion")}</button>
          {thread?.available&&forward(question.trim())}
        </div>
      </fieldset>
      {thread?.available&&<p className="note">{t("Answered teacher questions appear on the lesson without your name.")}</p>}
      {error&&<p role="alert">{t(error)}</p>}
    </form>
  </section>
}


function sourceLabel(label){
  const number=label.split(' ').at(-1)
  if(label.startsWith('Step '))return t('Step')+' '+number
  if(label.startsWith('Interview '))return t('Voice interview')+' '+number
  if(label.endsWith(' cue')&&locale!=='en')return t(label.split(' ')[0].toLowerCase())
  if(label.startsWith('Teacher reply'))return tr('Teacher reply','शिक्षक का जवाब','Teacher ka jawab')+' '+number
  if(label==='Practice feedback')return tr(label,'अभ्यास पर सुझाव','Practice feedback')
  if(label==='Teacher note')return tr(label,'शिक्षक का संदेश','Teacher ka note')
  return label
}
