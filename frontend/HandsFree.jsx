import {speechAudio,stopSpeech,openMicrophone} from './Narration'
import {t,tr,locale,languageHeaders,stepLabel,Language} from './language'
import micUrl from './mic-worklet.js?url'
import React,{useEffect,useRef,useState} from 'react'
import {AudioLines,Pause,Play,Square} from 'lucide-react'
import {api} from './api'

import {liveSocket,pcm,wav,maxFrames} from './voiceStream'
const stopTracks = stream => stream?.getTracks().forEach(t=>t.stop())

function exchange(stream,context,signal,status,meter,turn,mode,display,interview,lessonId){
  return new Promise((resolve,reject)=>{
    const input=context.createMediaStreamSource(stream)
    const mic=new AudioWorkletNode(context,'mic-frames',{numberOfOutputs:0})
    const playback=new AbortController()
    let detected=false, closed=false, waiting=false, hits=0,quiet=0,timer
    const frames=[]
    let channel
    function finish(error){
      if(closed)return
      closed=true
      clearTimeout(timer)
      playback.abort()
      input.disconnect()
      mic.port.close()
      stream.getTracks().forEach(t=>t.enabled=false)
      signal.removeEventListener('abort',abort)
      meter(0)
      if(error)reject(error)
      else resolve(detected?{frames,pending:channel.finish()}:null)
    }
    const abort=()=>finish(signal.reason)
    signal.addEventListener('abort',abort,{once:true})
    mic.onprocessorerror=()=>finish(Error('Microphone disconnected.'))
    mic.port.onmessage=({data})=>{
      if(closed)return
      const frame=pcm(data)
      frames.push(frame)
      if(!detected&&frames.length>21)frames.shift()
      let energy=0
      for(const x of data)energy+=x*x
      const rms=Math.sqrt(energy/data.length)
      const loud=rms>((detected||waiting) ? .016 : .032)
      meter(Math.min(1,rms*8))
      if(!detected){
        hits=loud?hits+1:Math.max(0,hits-2)
        if(hits>=(waiting?6:8)){
          detected=true
          display('')
          channel=liveSocket(mode,display,signal,interview)
          frames.forEach(channel.push)
          clearTimeout(timer)
          playback.abort()
          status('Hearing you')
        }
      }else{
        channel.push(frame)
        quiet=loud?0:quiet+1
        if(quiet>=68||frames.length>=(mode==="capture"?maxFrames:3000))finish()
      }
    }
    stream.getTracks().forEach(t=>t.enabled=true)
    input.connect(mic)
    async function read(){
      for(const line of turn.lines){
        playback.signal.throwIfAborted()
        await say(line,context,playback.signal,status,lessonId)
      }
      if(closed||detected)return
      if(turn.done){finish();return}
      waiting=true
      status('Listening')
      timer=setTimeout(()=>finish(Error(t("No speech detected. Resume when you’re ready."))),12000)
    }
    read().catch(error=>{if(!playback.signal.aborted)finish(error)})
  })
}

async function say(text,context,signal,status,lessonId){
  status('Preparing voice')
  const result=text.clip?await fetch(text.clip,{signal}):await speechAudio(text,lessonId,signal)
  if(text.clip&&!result.ok)throw Error('Original recording unavailable.')
  const buffer=await context.decodeAudioData(await result.arrayBuffer())
  signal.throwIfAborted()
  status('Speaking')
  await new Promise((resolve,reject)=>{
    const source=context.createBufferSource()
    source.buffer=buffer
    source.connect(context.destination)
    const abort=()=>{source.stop();reject(signal.reason)}
    source.onended=()=>{signal.removeEventListener('abort',abort);resolve()}
    signal.addEventListener('abort',abort,{once:true})
    source.start()
  })
}

export function HandsFree({label,prompt,respond,disabled,notice,initialClip,hidden,interview,lessonId}){
  const dialog=useRef(),run=useRef(),current=useRef(),level=useRef()
  const [phase,status]=useState(''),[message,display]=useState(''),[heard,show]=useState('')
  const [error,report]=useState('')
  const latest=useRef()
  latest.current={respond,initialClip,interview}
  function release(){
    const job=run.current
    run.current=null
    if(!job)return
    job.controller.abort()
    stopTracks(job.stream)
    job.context?.close().catch(()=>{})
  }
  function pause(){
    release()
    status('Paused')
  }
  function stop(){
    release()
    dialog.current?.close()
  }
  useEffect(()=>{
    const hide=()=>{if(document.hidden&&run.current)pause()}
    document.addEventListener('visibilitychange',hide)
    window.addEventListener('pagehide',hide)
    return ()=>{
      release()
      document.removeEventListener('visibilitychange',hide)
      window.removeEventListener('pagehide',hide)
    }
  },[])

  async function start(resume=false){
    if(run.current)return
    if(!resume){
      stopSpeech()
      current.current={lines:[prompt]}
      show('')
      dialog.current.showModal()
    }
    report('')
    const job={controller:new AbortController()}
    const {signal}=job.controller
    run.current=job
    try{
      status('Connecting')
      if(!navigator.mediaDevices?.getUserMedia||!window.AudioWorkletNode||!window.AudioContext)
        throw Error('Use Chrome or Edge on localhost or HTTPS for voice mode.')
      const context=job.context=new AudioContext()
      await context.resume()
      await context.audioWorklet.addModule(micUrl)
      signal.throwIfAborted()
      const stream=await openMicrophone({audio:{echoCancellation:true,noiseSuppression:true,autoGainControl:true}})
      if(signal.aborted){stopTracks(stream);return}
      job.stream=stream
      stream.getTracks().forEach(t=>t.enabled=false)
      for(;;){
        const turn=current.current
        display(turn.lines.map(line=>line.text||line).join(' '))
        const capture=latest.current.initialClip
        const clip=await exchange(stream,context,signal,status,value=>{
          if(level.current)level.current.value=value
        },turn,capture?"capture":"turn",show,latest.current.interview,lessonId)
        signal.throwIfAborted()
        if(!clip||turn.done){release();status('Finished');return}
        status('Transcribing')
        let result=await clip.pending
        signal.throwIfAborted()
        if(result.uncertain)throw Error(tr('Check private recordings before retrying.','पहले निजी रिकॉर्डिंग देखें।','Pehle private recordings dekhein.'))
        if(result.failed)result=await api(capture?'/elder/voice-start':'/transcribe','POST',wav(clip.frames),signal,latest.current.interview)
        signal.throwIfAborted()
        const text=result.text.trim()
        if(result.command==='stop'){stop();return}
        if(result.command==='pause'){pause();return}
        if(result.command==='repeat')continue
        show(text)
        status('Thinking')
        const next=await latest.current.respond(text,signal,result.session,result.take)
        signal.throwIfAborted()
        current.current=next
      }
    }catch(e){
      if(signal.aborted)return
      pause()
      report(e.name==='NotAllowedError'?t("Allow microphone access before resuming."):e.message)
    }
  }

  const paused=phase==='Paused',done=phase==='Finished'
  return <div className="hands">
    {!hidden&&<><button type="button" className="voiceStart" disabled={disabled} onClick={()=>start()}><AudioLines/>{label}</button>
    <p className="voiceNote">{notice} {tr('Speech streams to Sarvam as you talk. Speak to interrupt, then pause to finish.', 'बोलते समय आवाज़ सर्वम को जाती है। बीच में बोलें और जवाब पूरा करने के लिए रुकें।','Bolte waqt audio Sarvam ko jaata hai. Beech mein bolein, phir ruk jaayein.')}</p></>}
    <dialog className="liveVoice" ref={dialog} aria-label={label} onCancel={e=>{e.preventDefault();stop()}} onClose={e=>{e.stopPropagation();release()}}>
      <small><AudioLines/>{t("Hands-free")} · {t(phase)}</small>
      <progress ref={level} max="1" value="0" aria-label="Microphone level"/>
      <div className="voiceText" aria-live="polite">
        {heard&&<p ref={node=>{if(node&&phase==='Hearing you')node.parentElement.scrollTop=node.offsetHeight}}><strong>{t("You")}</strong> {heard}</p>}
        <p>{message}</p>
      </div>
      {error&&<p role="alert">{t(error)}</p>}
      {!done&&<p className="voiceNote">{tr('Say “repeat”, “pause” or “stop”.','“दोहराओ”, “रुको” या “बंद करो” कहें।','“Dobara bolo”, “ruko” ya “band karo” bolein.') + (initialClip?' · 5 min':' · 60 s')}</p>}
      <div className="actions">
        {!done&&(paused?<button type="button" className="green" onClick={()=>start(true)}><Play/>{t("Resume")}</button>:
          <button type="button" className="green" onClick={pause}><Pause/>{t("Pause")}</button>)}
        <button type="button" onClick={stop}><Square/>{done?t("Done"):t("Stop")}</button>
      </div>
    </dialog>
  </div>
}

