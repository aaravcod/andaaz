import React from 'react'
import phrases from './phrases.json'

export const locale=['hi','hinglish'].includes(localStorage.getItem('andaaza-language'))?localStorage.getItem('andaaza-language'):'en'
document.documentElement.lang={en:'en',hi:'hi',hinglish:'hi-Latn'}[locale]
export const languageHeaders={'X-Andaaza-Language':locale}
export const tr=(en,hi,hinglish)=>({en,hi,hinglish})[locale]
export const t=text=>phrases[text]?.[locale]??text
export const stepLabel=n=>tr('Step '+n+' of 3','चरण '+n+' / 3','Step '+n+' / 3')
export function Language(){
  return <select aria-label="Language / भाषा" className="language" value={locale}
    onChange={e=>{localStorage.setItem('andaaza-language',e.target.value);location.reload()}}>
    <option value="en">English</option><option value="hi">हिन्दी</option><option value="hinglish">Hinglish</option>
  </select>
}
