import React,{useEffect,useState} from 'react'
import {ArrowRight} from 'lucide-react'
import {api} from './api'
import {tr,t} from './language'

const stages={
  start:tr('Start the lesson','पाठ शुरू करें','Lesson shuru karein'),
  continue:tr('Continue the lesson','पाठ जारी रखें','Lesson jaari rakhein'),
  signs:tr('Review the signs and try again','संकेत देखकर फिर कोशिश करें','Signs dekhkar phir try karein'),
  decide:tr('Practise the decision','निर्णय का अभ्यास करें','Decision practice karein'),
  explain:tr('Explain why in your own words','कारण अपने शब्दों में बताएँ','Apne words mein reason bataein'),
  review:tr('Weekly review','साप्ताहिक अभ्यास','Weekly practice'),
  mastered:tr('Completed','पूरा हुआ','Poora hua')
}
export default function LearningPath({items,category,open}){
  const [rows,set]=useState([]),[error,report]=useState('')
  useEffect(()=>{
    const job=new AbortController()
    api('/learning-path','GET',null,job.signal).then(set).catch(e=>{if(!job.signal.aborted)report(e.message)})
    return ()=>job.abort()
  },[])
  const lessons=rows.map(r=>({...r,item:items.find(x=>x.id===r.id)}))
    .filter(r=>r.item&&(category==='All'||category===r.item.category))
  if(error)return <p role="alert">{error}</p>
  if(!lessons.length)return null
  const next=lessons.find(r=>r.stage!=='mastered')
  return <section className="pathway">
    <small>{tr('Your learning path','सीखने की राह','Aapka learning path')}</small>
    {next?<button onClick={()=>open(next.item,next.stage)}>{stages[next.stage]} · {next.item.title} <ArrowRight/></button>:
      <p>{tr('All caught up','सभी पाठ पूरे हुए','Sab lessons complete')}</p>}
    <details><summary>{tr('See all stages','सभी चरण देखें','Sab stages dekhein')} · {lessons.filter(r=>r.stage==='mastered').length}/{lessons.length}</summary>
      {lessons.map(r=><button key={r.id} onClick={()=>open(r.item,r.stage)}>
        <span>{r.item.title}<br/><small>{t(r.item.category)} · {stages[r.stage]}</small></span>
        <span>{r.attempts} {tr('attempts','प्रयास','attempts')}</span>
      </button>)}
    </details>
  </section>
}
