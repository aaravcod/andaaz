import {locale,detectSpeech} from './language'
import {openMicrophone} from './Narration'
import micUrl from './mic-worklet.js?url'

export const maxFrames=15000 // five minutes of 20 ms frames

// The worklet produces one frame at the browser's native sample rate.
export function pcm(frame){
  const output=new Int16Array(320)
  let cursor=0
  for(let i=0;i<320;i++){
    const end=Math.floor((i+1)*frame.length/320),start=cursor
    let sum=0
    while(cursor<end)sum+=frame[cursor++]
    output[i]=32767*Math.min(1,Math.max(-1,sum/Math.max(1,end-start)))
  }
  return output
}

export function wav(frames){
  const buffer=new ArrayBuffer(44),data=new DataView(buffer)
  const size=frames.length*640
  function label(at,s){for(let i=0;i<s.length;i++)data.setUint8(at+i,s.charCodeAt(i))}
  label(0,'RIFF');data.setUint32(4,size+36,true);label(8,'WAVEfmt ')
  data.setUint32(16,16,true);data.setUint16(20,1,true);data.setUint16(22,1,true)
  data.setUint32(24,16000,true);data.setUint32(28,32000,true)
  data.setUint16(32,2,true);data.setUint16(34,16,true)
  label(36,'data');data.setUint32(40,size,true)
  return new Blob([buffer,...frames],{type:'audio/wav'})
}

export function liveSocket(mode,display,signal,interview){
  // Stop before a five-minute function can time out. Only the final HTTPS
  // upload saves the complete recording after switching caption streams.
  if(import.meta.env.VITE_VERCEL_HOSTED==='1' && mode!=='turn'){
    let last='',continued=false
    let channel=socketFor(mode,value=>{last=value;display(value)},signal,interview)
    const until=performance.now()+240000
    return {
      push(frame){
        if(!continued && performance.now()>=until){
          continued=true
          channel.cancel()
          channel=socketFor('turn',text=>display((last+' '+text).trim()),signal)
        }
        channel.push(frame)
      },
      async finish(){
        if(!continued)return channel.finish()
        channel.cancel()
        return {failed:true,continued:true}
      }
    }
  }
  return socketFor(mode,display,signal,interview)
}

function socketFor(mode,display,signal,interview){
  const url=new URL('/api/voice/'+mode,location.href)
  url.protocol=location.protocol==='https:'?'wss:':'ws:'
  url.searchParams.set('locale',locale)
  if(detectSpeech())url.searchParams.set('detect','1')
  if(interview){
    url.searchParams.set('recording',interview.id)
    url.searchParams.set('index',interview.index)
  }
  const socket=new WebSocket(url)
  const queued=[],parts=[]
  let ended=false,closed=false,timeout,resolve,sent=false
  const result=new Promise(ok=>resolve=ok)
  function close(value){
    if(closed)return
    closed=true
    clearTimeout(timeout)
    signal.removeEventListener('abort',abort)
    socket.close()
    resolve(value)
  }
  const abort=()=>close(null)
  signal.addEventListener('abort',abort,{once:true})
  function flush(){
    if(closed||socket.readyState!==1)return
    if(socket.bufferedAmount>1024*1024){abort();return}
    while(queued.length>=5||(ended&&queued.length)){
      const packet=new Int16Array(Math.min(5,queued.length)*320)
      queued.splice(0,5).forEach((data,i)=>packet.set(data,i*320))
      socket.send(packet)
    }
    if(ended){socket.send('end');sent=true}
  }
  socket.onopen=flush
  socket.onerror=socket.onclose=abort
  socket.onmessage=e=>{
    if(closed)return
    const value=JSON.parse(e.data)
    if(value.type==='done')close(value)
    else if(value.type==='error')abort()
    else{
      if(value.type==='segment')parts.push(value.text)
      display([...parts,value.type==='partial'?value.text:''].join(' ').trim())
    }
  }
  timeout=setTimeout(abort,15000)
  socket.addEventListener('open',()=>{if(!ended)clearTimeout(timeout)})
  return {
    cancel:abort,
    push(frame){if(!closed&&!ended){queued.push(frame);flush()}},
    async finish(){
      ended=true
      if(!closed){clearTimeout(timeout);timeout=setTimeout(abort,30000);flush()}
      const value=await result
      // Avoid retrying a capture whose save acknowledgement may have been lost.
      return value||{failed:true,uncertain:sent&&mode!=='turn'}
    }
  }
}

export async function recordStudio(live,display,complete,signal,frameLimit=maxFrames){
  const context=new AudioContext()
  const frames=[]
  let stream,mic,channel,stopped=false
  function release(){
    mic?.port.close()
    stream?.getTracks().forEach(t=>t.stop())
    if(context.state!=='closed')context.close().catch(()=>{})
  }
  signal.addEventListener('abort',release,{once:true})
  async function stop(){
    if(stopped||signal.aborted)return
    stopped=true
    release()
    const blob=wav(frames)
    const pending=channel?.finish()
    complete(blob,pending)
  }
  try{
    await context.resume()
    await context.audioWorklet.addModule(micUrl)
    signal.throwIfAborted()
    stream=await openMicrophone({audio:{echoCancellation:true,noiseSuppression:true}})
    signal.throwIfAborted()
    mic=new AudioWorkletNode(context,'mic-frames',{numberOfOutputs:0})
    if(live)channel=liveSocket('record',display,signal)
    mic.port.onmessage=({data})=>{
      if(stopped||signal.aborted)return
      const frame=pcm(data)
      frames.push(frame)
      channel?.push(frame)
      if(frames.length>=frameLimit)stop()
    }
    mic.onprocessorerror=stop
    stream.getAudioTracks()[0].onended=stop
    context.createMediaStreamSource(stream).connect(mic)
    return {stop}
  }catch(error){release();throw error}
}
