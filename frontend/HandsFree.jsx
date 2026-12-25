import {t,tr,locale,languageHeaders,stepLabel,Language} from './language'
import micUrl from './mic-worklet.js?url'
import React,{useEffect,useRef,useState} from 'react'
import {AudioLines,Pause,Play,Square} from 'lucide-react'
import {api} from './api'

const maxTurn = 25000
const stopTracks = stream => stream?.getTracks().forEach(t=>t.stop())

// Speech detection runs alongside playback. Only the detected turn plus a short
// lead-in leaves the browser. Downsample to 16 kHz for a bounded mono WAV.
function wav(frames,rate){
  const samples=frames.length*frames[0].length
  const ratio=rate/16000
  const count=Math.floor(samples/ratio)
  const buffer=new ArrayBuffer(44+2*count), data=new DataView(buffer)
  function label(at,s){for(let i=0;i<s.length;i++)data.setUint8(at+i,s.charCodeAt(i))}
  label(0,'RIFF');data.setUint32(4,buffer.byteLength-8,true);label(8,'WAVEfmt ')
  data.setUint32(16,16,true);data.setUint16(20,1,true);data.setUint16(22,1,true)
  data.setUint32(24,16000,true);data.setUint32(28,32000,true)
  data.setUint16(32,2,true);data.setUint16(34,16,true)
  label(36,'data');data.setUint32(40,2*count,true)
  let cursor=0
  for(let i=0;i<count;i++){
    const end=Math.floor((i+1)*ratio), start=cursor
    let sum=0
    while(cursor<end){
      sum+=frames[Math.floor(cursor/frames[0].length)][cursor%frames[0].length]
      cursor++
    }
    data.setInt16(44+i*2,32767*Math.min(1,Math.max(-1,sum/(end-start))),true)
  }
  return new Blob([buffer],{type:'audio/wav'})
}

function exchange(stream,context,signal,status,meter,turn){
  return new Promise((resolve,reject)=>{
    const input=context.createMediaStreamSource(stream)
    const mic=new AudioWorkletNode(context,'mic-frames',{numberOfOutputs:0})
    const playback=new AbortController()
    let detected=false, closed=false, waiting=false, hits=0,quiet=0,timer
    const frames=[]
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
      else resolve(detected?wav(frames,context.sampleRate):null)
    }
    const abort=()=>finish(signal.reason)
    signal.addEventListener('abort',abort,{once:true})
    mic.onprocessorerror=()=>finish(Error('Microphone disconnected.'))
    mic.port.onmessage=({data})=>{
      if(closed)return
      frames.push(data)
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
          clearTimeout(timer)
          playback.abort()
          status('Hearing you')
        }
      }else{
        quiet=loud?0:quiet+1
        if(quiet>=68||frames.length*20>=maxTurn)finish()
      }
    }
    stream.getTracks().forEach(t=>t.enabled=true)
    input.connect(mic)
    async function read(){
      for(const line of turn.lines){
        playback.signal.throwIfAborted()
        await say(line,context,playback.signal,status)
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

async function say(text,context,signal,status){
  status('Preparing voice')
  const result=await fetch('/api/speech',{method:'POST',signal,
    headers:{'Content-Type':'application/json',...languageHeaders,'X-Andaaza':'1'},body:JSON.stringify({text})})
  if(!result.ok)throw Error('Sarvam audio is unavailable. You can continue by text.')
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

export function HandsFree({label,prompt,respond,disabled,notice,initialClip,hidden}){
  const dialog=useRef(),run=useRef(),current=useRef(),level=useRef()
  const [phase,status]=useState(''),[message,display]=useState(''),[heard,show]=useState('')
  const [error,report]=useState('')
  const latest=useRef()
  latest.current={respond,initialClip}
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
      document.querySelectorAll('audio').forEach(a=>a.pause())
      window.speechSynthesis?.cancel()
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
      const stream=await navigator.mediaDevices.getUserMedia({audio:{echoCancellation:true,noiseSuppression:true,autoGainControl:true}})
      if(signal.aborted){stopTracks(stream);return}
      job.stream=stream
      stream.getTracks().forEach(t=>t.enabled=false)
      for(;;){
        const turn=current.current
        display(turn.lines.join(' '))
        const clip=await exchange(stream,context,signal,status,value=>{
          if(level.current)level.current.value=value
        },turn)
        signal.throwIfAborted()
        if(!clip||turn.done){release();status('Finished');return}
        status('Transcribing')
        const capture=latest.current.initialClip
        const result=await api(capture?'/elder/voice-start':'/transcribe','POST',clip,signal)
        signal.throwIfAborted()
        const text=result.text.trim()
        if(result.command==='stop'){stop();return}
        if(result.command==='pause'){pause();return}
        if(result.command==='repeat')continue
        show(text)
        status('Thinking')
        const next=await latest.current.respond(text,signal,result.session)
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
    <p className="voiceNote">{notice} {t("The mic stays on while the AI speaks. Speak to interrupt, then pause to send your turn to Sarvam.")}</p></>}
    <dialog className="liveVoice" ref={dialog} aria-label={label} onCancel={e=>{e.preventDefault();stop()}} onClose={e=>{e.stopPropagation();release()}}>
      <small><AudioLines/>{t("Hands-free")} · {t(phase)}</small>
      <progress ref={level} max="1" value="0" aria-label="Microphone level"/>
      <div className="voiceText" aria-live="polite">
        {heard&&<p><strong>{t("You")}</strong> {heard}</p>}
        <p>{message}</p>
      </div>
      {error&&<p role="alert">{t(error)}</p>}
      {!done&&<p className="voiceNote">{t("Speak anytime to interrupt. Say “repeat”, “pause” or “stop”. Up to 25 seconds per turn.")}</p>}
      <div className="actions">
        {!done&&(paused?<button type="button" className="green" onClick={()=>start(true)}><Play/>{t("Resume")}</button>:
          <button type="button" className="green" onClick={pause}><Pause/>{t("Pause")}</button>)}
        <button type="button" onClick={stop}><Square/>{done?t("Done"):t("Stop")}</button>
      </div>
    </dialog>
  </div>
}

