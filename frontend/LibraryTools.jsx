import React,{useState,useEffect} from 'react'
import {Bookmark,History} from 'lucide-react'
import {api,categories} from './api'
import {t,tr} from './language'
import {Review,reviewData} from './Teaching'
import {OriginalClip} from './VoiceClips'
import {ReadAloud,stopSpeech} from './Narration'

export function useLibrarySearch(q,items){
  const [hits,set]=useState([])
  useEffect(()=>{
    set([])
    if(!q.trim())return
    const signal=new AbortController()
    const timer=setTimeout(()=>api('/search?q='+encodeURIComponent(q.trim()),'GET',null,signal.signal)
      .then(result=>{if(!signal.signal.aborted)set(result)}).catch(()=>{}),180)
    return ()=>{clearTimeout(timer);signal.abort()}
  },[q,items])
  return new Map(hits.map(h=>[h.id,h]))
}

export function useTips(elder,onError){
  const [pins,set]=useState([])
  useEffect(()=>{
    if(!elder)api('/tips').then(set).catch(e=>onError(e.message))
  },[elder])
  function button(id,field){
    if(elder)return null
    const match=x=>x.id===id&&x.field===field
    const saved=pins.some(match)
    async function toggle(){
      try{
        await api('/lessons/'+id+'/tip','PUT',{field,saved:!saved})
        set(prev=>[...prev.filter(x=>!match(x)),...(saved?[]:[{id,field}])])
      }catch(e){onError(e.message)}
    }
    return <button className="saveTip" type="button" aria-pressed={saved} onClick={toggle}>
      <Bookmark size={17} fill={saved?'currentColor':'none'}/>{saved?tr('Remove tip','सुझाव हटाएँ','Tip hataein'):tr('Save tip','सुझाव सहेजें','Tip save karein')}
    </button>
  }
  return {pins,button}
}

export function SavedTips({items,tips,open,q,cat}){
  const rows=tips.pins.map(({id,field})=>{
    const item=items.find(x=>x.id===id)
    const text=field.split('.').reduce((obj,k)=>obj?.[k],item)
    if(!text||(cat!=='All'&&item.category!==cat)||!(item.title+' '+text).toLowerCase().includes(q.toLowerCase()))return null
    return <section key={id+field} className="savedTip">
      <button onClick={()=>open(item)}>{item.title} →</button>
      <p>{text}</p><OriginalClip item={item} field={field}/>
      <ReadAloud lessonId={id} text={text}/>{tips.button(id,field)}
    </section>
  }).filter(Boolean)
  return rows.length?<><h3>{tr('Saved tips','सहेजे हुए सुझाव','Saved tips')}</h3><div className="tipGrid">{rows}</div></>:null
}

export function EditLesson({lesson,update}){
  const [opened,show]=useState(false)
  const [history,set]=useState([]),[error,report]=useState(''),[busy,wait]=useState(false)
  const path='/elder/lessons/'+lesson.id, version=lesson.version||1
  async function apply(body,restore){
    if(!confirm(tr('Publish these changes to all learners?','सभी के लिए बदलाव प्रकाशित करें?','Sabke liye changes publish karein?')))return
    wait(true);report('');stopSpeech()
    try{
      await api(path+(restore?'/restore/'+restore:''),restore?'POST':'PATCH',{...body,version})
      update(await api('/lessons/'+lesson.id))
    }catch(e){report(e.message)}
    finally{wait(false)}
  }
  function submit(e){
    e.preventDefault()
    const data=new FormData(e.currentTarget)
    apply({title:data.get('title'),steps:data.getAll('steps'),category:data.get('category'),...reviewData(data)})
  }
  return <details className="editLesson" onToggle={e=>{
    if(e.target!==e.currentTarget)return
    if(e.currentTarget.open)show(true)
    if(e.currentTarget.open)api(path+'/history').then(r=>set(r.history)).catch(e=>report(e.message))
  }}>
    <summary><History size={18}/> {tr('Edit lesson and view history','पाठ और इतिहास','Edit lesson aur history')} · v{version}</summary>
    {opened&&<form onSubmit={submit}><fieldset disabled={busy}>
      <label>{t('Lesson title')}<input required maxLength={100} name="title" defaultValue={lesson.title}/></label>
      <label>{t('Category')}<select name="category" defaultValue={lesson.category}>
        {categories.map(c=><option key={c} value={c}>{t(c)}</option>)}</select></label>
      {lesson.steps.map((s,i)=><label key={i}>{t('Step')} {i+1}<textarea name="steps" required maxLength={1200} defaultValue={s}/></label>)}
      <Review draft={{cues:lesson.cues,practice:lesson.practice}}/>
      <p>{tr('Changed passages lose their original audio links. Earlier versions stay private.','बदले अंशों की ऑडियो कड़ी हटेगी। पुराने संस्करण निजी रहेंगे।','Badle parts ke audio links hatenge. Purani versions private rahengi.')}</p>
      <button className="green">{tr('Publish changes','बदलाव प्रकाशित करें','Changes publish karein')}</button>
    </fieldset></form>}
    {history.map(r=><details key={r.version}><summary>v{r.version} · {r.content.title} · {new Date(r.archived).toLocaleDateString()}</summary>
      <ol>{r.content.steps.map((s,i)=><li key={i}>{s}</li>)}</ol>
      {Object.values(r.content.cues||{}).map((s,i)=><p key={i}>{s}</p>)}
      {r.content.practice&&<p>{Object.values(r.content.practice).join(' · ')}</p>}
      <button disabled={busy} onClick={()=>apply({},r.version)}>{tr('Restore version','संस्करण वापस लाएँ','Version restore karein')}</button>
    </details>)}
    {error&&<p role="alert">{error}</p>}
  </details>
}
