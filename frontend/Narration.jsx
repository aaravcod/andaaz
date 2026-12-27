import React,{useEffect,useRef,useState} from 'react'
import {Volume2,Pause,Play,Square} from 'lucide-react'
import {languageHeaders,tr,t} from './language'

let active
let requesting=0
const microphones=new Set()
export async function openMicrophone(options){
  stopSpeech()
  requesting++
  try{
    const stream=await navigator.mediaDevices.getUserMedia(options)
    stream.getTracks().forEach(track=>microphones.add(track))
    return stream
  }finally{requesting--}
}

export function audioBusy(){
  microphones.forEach(track=>{if(track.readyState==='ended')microphones.delete(track)})
  return !!(active||requesting||microphones.size||[...document.querySelectorAll('audio')].some(el=>!el.paused))
}

export async function playAnnouncement(blob,controller){
  if(audioBusy()||document.hidden||controller.signal.aborted)return false
  active=controller
  const url=URL.createObjectURL(blob)
  try{
    await play(new Audio(),url,controller.signal,1)
    return true
  }finally{
    URL.revokeObjectURL(url)
    if(active===controller)active=null
  }
}
export function stopSpeech(except){
  active?.abort()
  document.querySelectorAll('audio[controls]').forEach(el=>{if(el!==except)el.pause()})
}

// Original recordings always take priority over a pending synthetic voice.
document.addEventListener('play',e=>{
  if(e.target.matches?.('audio[controls]'))stopSpeech(e.target)
},true)
window.addEventListener('pagehide',()=>stopSpeech())

export async function speechAudio(text,lessonId,signal){
  const response=await fetch('/api/speech',{method:'POST',signal,
    headers:{'Content-Type':'application/json',...languageHeaders,'X-Andaaza':'1'},
    body:JSON.stringify({text,lesson_id:lessonId})})
  if(response.status===401)window.dispatchEvent(new Event('sessionExpired'))
  if(!response.ok)throw Error('Speech unavailable')
  return response.blob()
}

function play(player,url,signal,speed){
  return new Promise((resolve,reject)=>{
    const abort=()=>{player.pause();reject(signal.reason)}
    const clear=()=>{
      signal.removeEventListener('abort',abort)
      player.onended=null
      player.onerror=null
    }
    player.onended=()=>{clear();resolve()}
    player.onerror=()=>{clear();reject(Error('Playback failed'))}
    signal.addEventListener('abort',abort,{once:true})
    player.src=url
    player.playbackRate=speed
    player.play().catch(e=>{clear();reject(e)})
  })
}

export function ReadAloud({text,lessonId,label=t('Listen with Sarvam'),auto=false,full=false}){
  const job=useRef(),player=useRef(),speed=useRef(1)
  const [phase,status]=useState(''),[error,report]=useState(''),[position,show]=useState('')
  const stop=()=>job.current?.abort()
  const identity=typeof text==='function'?null:JSON.stringify(text)
  useEffect(()=>{
    if(auto)start()
    return stop
  },[identity,lessonId,auto])

  async function start(){
    stopSpeech()
    const controller=job.current=active=new AbortController()
    const {signal}=controller
    const audio=player.current=new Audio()
    controller.signal.addEventListener('abort',()=>{audio.pause();status('')},{once:true})
    report('')
    try{
      const raw=typeof text==='function'?text():text
      const lines=[raw].flat().map(line=>line?.trim()).filter(Boolean)
      if(!lines.length){report(tr('Add text first.','पहले कुछ लिखें।','Pehle kuch likhein.'));return}
      for(const [index,line] of lines.entries()){
        status('loading')
        show(lines.length>1?(index+1)+' / '+lines.length+' · '+line:'')
        const blob=await speechAudio(line,lessonId,signal)
        signal.throwIfAborted()
        const url=URL.createObjectURL(blob)
        try{
          status('playing')
          await play(audio,url,signal,speed.current)
          signal.throwIfAborted()
        }finally{URL.revokeObjectURL(url)}
      }
    }catch(e){
      if(!signal.aborted)report(e.name==='NotAllowedError'?tr('Tap to play.','सुनने के लिए दबाएँ।','Sunne ke liye tap karein.'):
        tr('Sarvam audio unavailable. Try again.','सर्वम की आवाज़ उपलब्ध नहीं है। फिर कोशिश करें।','Sarvam audio nahi mila. Phir try karein.'))
    }finally{
      if(active===controller)active=null
      if(job.current===controller){job.current=null;status('')}
    }
  }
  async function toggle(){
    if(phase==='playing'){player.current.pause();status('paused')}
    else if(phase==='paused'){
      const current=job.current
      try{await player.current.play();if(current===job.current)status('playing')}
      catch{if(current===job.current)stop()}
    }else start()
  }
  const paused=phase==='paused',playing=phase==='playing'
  return <div className={'narrate'+(full?' narrationPlayer':'')}>
    {full&&<small>{tr('AI narration','एआई वाचन','AI narration')} · Bulbul</small>}
    <div className="narrateActions">
      <button type="button" className="read" onClick={toggle} disabled={phase==='loading'}>
        {playing?<Pause/>:paused?<Play/>:<Volume2/>}
        {playing?t('Pause'):paused?t('Resume'):phase==='loading'?t('Preparing audio…'):label}
      </button>
      {phase&&<button type="button" onClick={stop}><Square/>{t('Stop audio')}</button>}
      {full&&<select aria-label={tr('Narration speed','वाचन की गति','Narration speed')} defaultValue="1" onChange={e=>{
        speed.current=Number(e.target.value)
        if(player.current)player.current.playbackRate=speed.current
      }}>{[0.75,1,1.25,1.5].map(x=><option key={x} value={x}>{x}×</option>)}</select>}
    </div>
    {phase&&position&&<p aria-live="polite">{position}</p>}
    {error&&<p role="alert">{error}</p>}
  </div>
}

export function LessonNarration({item}){
  const lines=[item.title,item.description,...item.steps,...Object.values(item.cues||{}),
    ...Object.values(item.knowledge||{}).flat(),item.follow_up,item.answer,
    ...(item.interview||[]).flatMap(turn=>[turn.question,turn.answer])]
  return <ReadAloud full lessonId={item.id} text={[...new Set(lines.filter(Boolean))]}
    label={tr('Listen to lesson','पूरा पाठ सुनें','Poora lesson sunein')}/>
}

export function DraftNarration({draft}){
  function readForm(){
    const values=new FormData(document.querySelector('#studio form'))
    const notes=values.getAll('selected').map(field=>{
      const [key,i]=field.split('.')
      return draft?.knowledge?.[key]?.[i]
    })
    const interviews=values.getAll('approved').flatMap(i=>{
      const turn=draft?.interview?.[i]
      return [turn?.question,turn?.answer]
    })
    return [values.get('title'),...values.getAll('steps'),
      ...['smell','sight','sound','touch','follow_up','answer'].map(k=>values.get(k)),
      ...notes,...interviews,...['situation','correct','explanation'].map(k=>values.get(k))]
  }
  return <>
    <ReadAloud full text={readForm} label={tr('Listen to draft','मसौदा सुनें','Draft sunein')}/>
    <p className="note">{tr('Preview sends the current draft to Sarvam for narration.','सुनने के लिए मौजूदा मसौदा सर्वम को भेजा जाएगा।','Preview ke liye draft Sarvam ko bheja jaayega.')}</p>
  </>
}
