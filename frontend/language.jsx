import React from 'react'
import phrases from './phrases.json'

export const locale=['hi','hinglish','ta','bn'].includes(localStorage.getItem('andaaza-language'))?localStorage.getItem('andaaza-language'):'en'
document.documentElement.lang=locale==='hinglish'?'hi-Latn':locale
export const languageHeaders={'X-Andaaza-Language':locale}
export const t=text=>phrases[text]?.[locale]??text
export const tr=(en,hi,hinglish)=>({en,hi,hinglish})[locale]??t(en)
export const stepLabel=n=>locale==='ta'?`3 படிகளில் படி ${n}`:locale==='bn'?`৩টির মধ্যে ধাপ ${n}`:tr('Step '+n+' of 3','चरण '+n+' / 3','Step '+n+' / 3')
export function Language(){
  return <select aria-label={t("Language / भाषा")} className="language" value={locale}
    onChange={e=>{localStorage.setItem('andaaza-language',e.target.value);location.reload()}}>
    <option value="en">English</option><option value="hi">हिन्दी</option><option value="hinglish">Hinglish</option>
    <option value="ta">தமிழ்</option><option value="bn">বাংলা</option>
  </select>
}
