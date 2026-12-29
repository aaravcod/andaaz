import React from 'react'
import phrases from './phrases.json'

export const languages = {
  en:'English', hi:'हिन्दी', hinglish:'Hinglish', ta:'தமிழ்', bn:'বাংলা',
  te:'తెలుగు', mr:'मराठी', gu:'ગુજરાતી', kn:'ಕನ್ನಡ', ml:'മലയാളം',
  pa:'ਪੰਜਾਬੀ', or:'ଓଡ଼ିଆ', as:'অসমীয়া'
}
const saved = localStorage.getItem('andaaza-language')
export const locale = Object.hasOwn(languages, saved) ? saved : 'en'
document.documentElement.lang = locale==='hinglish' ? 'hi-Latn' : locale
export const languageHeaders = {'X-Andaaza-Language':locale}
export const t = text => phrases[text]?.[locale] ?? text
export const tr = (en,hi,hinglish) => ({en,hi,hinglish})[locale] ?? t(en)
export const stepLabel = n => t('Step {n} of 3').replace('{n}',n)
export const detectSpeech = () => localStorage.getItem('andaaza-detect-speech')==='1'

export function SpeechPreference(){
  if(locale==='en')return null // English already defaults to automatic transcription.
  return <label className="detectSpeech">
    <input type="checkbox" defaultChecked={detectSpeech()}
      onChange={e=>localStorage.setItem('andaaza-detect-speech',e.target.checked?'1':'0')}/>
    {t('Detect spoken language automatically')}
  </label>
}

export function Language(){
  return <select aria-label={t('Language / भाषा')} className="language" value={locale}
    onChange={e=>{localStorage.setItem('andaaza-language',e.target.value);location.reload()}}>
    {Object.entries(languages).map(([code,name])=>
      <option key={code} value={code} lang={code==='hinglish'?'hi-Latn':code}>{name}</option>)}
  </select>
}
