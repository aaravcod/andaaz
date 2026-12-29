import {languageHeaders,detectSpeech} from './language'
export async function api(path, method = 'GET', data, signal, interview) {
  const headers = {...languageHeaders,'X-Andaaza': '1'}
  if(detectSpeech())headers['X-Andaaza-Detect-Speech']='1'
  if(interview){
    headers['X-Interview-Session']=interview.id
    headers['X-Interview-Index']=interview.index
    if(interview.handsFree)headers['X-Hands-Free']='1'
  }
  let body = data
  // Keep each WAV request below Vercel Hobby's 4.5 MB request limit.
  const partSize=3500000
  if(data instanceof Blob && data.size>partSize && ['/elder/sessions','/elder/voice-start'].includes(path)){
    const token=crypto.randomUUID()
    let offset=0
    while(data.size-offset>partSize){
      const part=data.slice(offset,offset+partSize,'audio/wav')
      await api('/elder/uploads/'+token+'/'+offset,'PUT',part,signal)
      offset+=partSize
    }
    headers['X-Upload-Token']=token
    headers['X-Upload-Size']=String(data.size)
    body=data.slice(offset,data.size,'audio/wav')
  }
  if (data && !(data instanceof Blob)) {
    headers['Content-Type'] = 'application/json'
    body = JSON.stringify(data)
  }
  const res = await fetch('/api' + path, {method, body, headers, signal})
  if (res.status === 204) return
  const result = await res.json().catch(() => null)
  if (!res.ok || !result) {
    if(res.status===401 && !path.startsWith('/auth/')) window.dispatchEvent(new Event('sessionExpired'))
    const error = Error(typeof result?.detail === 'string' ? result.detail :
      'Could not complete the request. Check the Python server and try again.')
    error.status=res.status
    throw error
  }
  return result
}

export const audioPath = id => '/api/elder/sessions/' + id + '/audio'
export const categories = ['Cooking','Pottery','Gardening','Embroidery','Other']

export const library = () => api('/lessons')
