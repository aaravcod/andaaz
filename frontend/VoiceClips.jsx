import React from 'react'
import {tr,t} from './language'
import {spotlight} from './Narration'

export const clipPath=(item,field)=>item?.clips?.[field]?'/api/lessons/'+item.id+'/clips/'+field:null

function time(frame){
  const seconds=frame/16000
  return Math.floor(seconds/60)+':'+(seconds%60).toFixed(2).padStart(5,'0')
}

const quiet=()=>spotlight(null)

// The whole recording. A sign glows while the elder is speaking its approved words.
export function OriginalRecording({item,src}){
  const follow=e=>{
    const frame=e.target.currentTime*16000
    const spoken=!e.target.paused&&Object.entries(item.clips||{}).find(([field,clip])=>
      field.startsWith('cues.')&&!clip.turn&&clip.start<=frame&&frame<clip.end)
    spotlight(spoken?{lesson:item.id,point:spoken[0].slice(5)}:null)
  }
  return <audio controls src={src} onTimeUpdate={follow} onPause={quiet} onEnded={quiet}/>
}

function Clip({clip,src,autoPlay=false,mark}){
  const glow=mark&&{onTimeUpdate:e=>{if(!e.target.paused)spotlight(mark)},onPause:quiet,onEnded:quiet}
  return <section className="originalClip">
    <small>{clip.turn?tr('Answer','जवाब','Jawaab')+' '+clip.turn:t('Original voice')} · {time(clip.start)} – {time(clip.end)}</small>
    <audio controls preload="none" src={src} autoPlay={autoPlay} {...glow}/>
  </section>
}

export function OriginalClip({item,field,autoPlay}){
  const src=clipPath(item,field)
  return src?<Clip key={src} src={src} clip={item.clips[field]} autoPlay={autoPlay}
    mark={field.startsWith('cues.')?{lesson:item.id,point:field.slice(5)}:undefined}/>:null
}

function label(field){
  const [group,key]=field.split('.')
  if(group==='steps')return t('Step')+' '+(+key+1)
  if(group==='practice')return key==='correct'?t('Correct action'):tr('Practice feedback','अभ्यास का सुझाव','Practice feedback')
  if(group==='interview')return t('Voice interview')+' '+(+key+1)
  return t(key)
}

export function ClipReview({session}){
  const entries=Object.entries(session.previews||{})
  if(!entries.length)return null
  return <details className="clipReview">
    <summary>{tr('Review voice clips','आवाज़ के अंश जाँचें','Voice clips check karein')} ({entries.length})</summary>
    <p>{tr('Listen before sharing. Select a clip and its matching text to publish both. Changing the words removes the match. The full opening recording is shared on publication.',
      'साझा करने से पहले सुनें। क्लिप और उसके शब्द दोनों चुनें। शब्द बदलने पर मिलान हट जाता है। प्रकाशन पर पहली रिकॉर्डिंग पूरी साझा होगी।',
      'Share karne se pehle sunein. Clip aur uska text dono chunein. Words badalne par match hatega. Pehli recording poori share hogi.')}</p>
    {entries.map(([key,clip])=><section key={key+clip.start+clip.end}>
      <label className="check"><input type="checkbox" name="voice_clip" value={key}/>{label(key)}</label>
      <p>“{clip.quote}”</p>
      <Clip clip={clip} src={'/api/elder/sessions/'+session.id+'/preview/'+key}/>
    </section>)}
  </details>
}
