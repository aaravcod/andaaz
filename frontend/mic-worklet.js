// Aggregate 20 ms of mono input at a time. Never route the microphone to speakers.
class MicFrames extends AudioWorkletProcessor {
  constructor(){
    super()
    this.size=Math.round(sampleRate*.02)
    this.frame=new Float32Array(this.size)
    this.index=0
  }
  process(inputs){
    const samples=inputs[0]?.[0]
    if(!samples)return true
    for(const value of samples){
      this.frame[this.index++]=value
      if(this.index===this.size){
        this.port.postMessage(this.frame,[this.frame.buffer])
        this.frame=new Float32Array(this.size)
        this.index=0
      }
    }
    return true
  }
}
registerProcessor('mic-frames',MicFrames)
