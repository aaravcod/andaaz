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
