import {ReadAloud,LessonNarration,stopSpeech} from './Narration'
import {t,tr,locale,languageHeaders,stepLabel,Language,SpeechPreference} from './language'
import React,{useState,useRef,useEffect} from 'react'
import {createRoot} from 'react-dom/client'
import {Bookmark,Compass,BookOpen,Mic,Search,Play,Flower,Clock,X,ArrowRight,Leaf,Spool,CookingPot,Amphora,LayoutGrid} from 'lucide-react'
import '@fontsource/dm-sans/latin-500.css'
import '@fontsource/dm-sans/latin-700.css'
import '@fontsource/fraunces/latin-600.css'
import './style.css'
import {api, audioPath, categories, library} from './api'
import Studio from './Studio'
import {Knowledge,Evidence} from './Knowledge'
import {OriginalClip,OriginalRecording} from './VoiceClips'

import AccountGate from './AccountGate'
import Admin from './Admin'
import {LessonTools,Inbox} from './Teaching'
import {Notifications,useUpdates} from './Notifications'
import {useTips,useLibrarySearch,SavedTips,EditLesson} from './LibraryTools'
import Recovery from './Recovery'
import LearningPath from './LearningPath'

function App({user,logout}){
 const elder=user.role==='elder'
 const feed=useUpdates('/notifications')
 const [target,focusQuestion]=useState(null)
 const tabs=elder?['Explore','Questions']:['Explore','My learning','Saved']
 const [page,go]=useState('Explore'),[cat,filter]=useState('All'),[q,search]=useState(''),[show,toggle]=useState(false)
 const [items,setItems]=useState(null),[sarvam,setSarvam]=useState(false)
 const [translation,translate]=useState(null),[loading,load]=useState(false)
 const [preview,setPreview]=useState(0)
 const [id,select]=useState(null), dialog=useRef()
 const [error,setError]=useState(''),[busy,setBusy]=useState(false)
 const tips=useTips(elder,setError)
 const hits=useLibrarySearch(q,items)
 useEffect(()=>{
   library().then(result=>{
     setItems(result.lessons)
     setSarvam(result.sarvam)
   }).catch(e=>setError(e.message))
 },[])
 if(!items) return <main className="wrap"><h2>Andaaza</h2>
   {error ? <><p role="alert">{t(error)}</p><button className="green" onClick={()=>location.reload()}>{t("Retry")}</button></> : <p>{t("Loading lessons…")}</p>}
 </main>

 const featured=items[0]
 const home=page==='Explore'&&cat==='All'&&!q
 const cards=[...items.slice(4).reverse(),...items.slice(1,4),featured].filter(item=>
   (page==='Explore'||(page==='Saved'?item.saved:item.step!=null)) &&
   (cat==='All'||item.category===cat) &&
   (hits.has(item.id)||[item.category,t(item.category),item.title,item.teacher,...item.steps].join(' ').toLowerCase().includes(q.toLowerCase())))
 if(q)cards.sort((a,b)=>(hits.get(b.id)?.rank||0)-(hits.get(a.id)?.rank||0))
 async function change(item,patch){
   setBusy(true)
   setError('')
   try{
     const updated=await api('/lessons/'+item.id+'/learning','PATCH',patch)
     setItems(prev=>prev.map(x=>x.id===item.id?updated:x))
   }catch(e){setError(e.message)}
   finally{setBusy(false)}
 }
 function open(item,question=null){
   focusQuestion(question)
   stopSpeech();translate(null);setPreview(0);select(item?.id ?? -1)
   dialog.current.showModal()
   if(!elder && item && item.step==null) change(item,{step:0})
 }
 function mark(item){
   if(elder)return null
   return <button className="mark" aria-label={tr('Save ','सहेजें ','Save karein ')+item.title} disabled={busy} aria-pressed={item.saved}
     onClick={()=>change(item,{saved:!item.saved})}><Bookmark fill={item.saved?'currentColor':'none'}/></button>
 }
 function reset(name){
   stopSpeech()
   focusQuestion(null)
   go(name);filter('All');search('');toggle(false)
 }
 const original=items.find(item=>item.id===id),l=translation?.id===id?translation:original,n=elder?preview:original?.step||0
 const alert=error && <p role="alert">{t(error)}</p>
 return <>
 <header><div className="wrap bar"><strong><Flower size={36}/>Andaaza</strong>
 <nav>{tabs.map((name,i)=>{
   const Icon=[Compass,BookOpen,Bookmark][i]
   return <button key={name} className={page===name?'active':''} onClick={()=>reset(name)}><Icon/>{t(name)}</button>
 })}</nav><Language/>
 <Notifications feed={feed} open={notification=>{
   const question={id:notification.question_id}
   if(elder&&!notification.answered){
     reset('Questions')
     focusQuestion(question)
   }else{
     const lesson=items.find(x=>x.id===notification.lesson_id)
     if(lesson)open(lesson,question)
   }
 }}/>
 <button aria-label={t("Search lessons")} onClick={()=>{if(page==='Questions')go('Explore');toggle(!show);search('')}}>{show?<X/>:<Search/>}</button>
  {elder&&<button className="green" onClick={()=>open()}><Mic/>{t("Share a skill")}</button>}
 <details className="profile"><summary>{user.name.slice(0,1).toUpperCase()}<span>{elder?t("Elder"):t("Learner")}</span></summary>
 <section><b>{user.name}</b><p>{user.email}</p><SpeechPreference/><Recovery/><button onClick={logout}>{t("Log out")}</button></section></details></div></header>
 <main className="wrap">
 {alert}
 {locale==='as'&&<p className="note" role="note">লিখিত পাঠ আৰু প্ৰশ্ন অসমীয়াত। স্বয়ংক্ৰিয় কণ্ঠপাঠ ইংৰাজীত শুনিব। মূল ৰেকৰ্ডিং সলনি নহয়।</p>}
 {page==='Questions'?<Inbox target={target} notices={feed.data?.items}/>:<>
 {show&&<input autoFocus maxLength={160} placeholder={t("Search skills or teachers")} value={q} onChange={e=>search(e.target.value)}/>}
 {home&&<div className="hero"><img className="cover" alt="" src={'/'+Math.max(0,categories.indexOf(featured.category)%4)+'.png'}/><div className="intro">
   <small>{t("Featured lesson")}</small>
   <h1>{featured.title}</h1><p>{featured.description}</p>
   <div className="by">{t("With")} {featured.teacher} <span>·</span> <Clock/> {t("3 min")}</div>
   <ReadAloud lessonId={featured.id} text={[featured.title,featured.description]} label={tr('Listen to introduction','परिचय सुनें','Introduction sunein')}/>
   <div className="actions"><button className="gold" disabled={busy} onClick={()=>open(featured)}>
   <Play fill="currentColor"/>{featured.step==null?t("Start lesson"):featured.step===3?t("Review lesson"):t("Continue lesson")}</button>{mark(featured)}</div>
 </div></div>}
 <div className="shelf"><h2>{page==='Explore'?t("Explore lessons"):t(page)}</h2>
 <div className="chips">{['All',...categories].map((x,i)=>{
   if(x==='Other'&&!items.some(t=>t.category===x))return null
   const Icon=[LayoutGrid,CookingPot,Amphora,Leaf,Spool,Flower][i]
   return <button key={x} aria-pressed={cat===x} className={cat===x?'green':''} onClick={()=>filter(x)}><Icon/>{t(x)}</button>
 })}</div></div>
 {page==='My learning'&&!q&&id===null&&<LearningPath items={items} category={cat} open={(item,stage)=>{
   open(item)
   const target={signs:'.signs',decide:'.practice',explain:'.freePractice',review:'.practice'}[stage]
   if(target)requestAnimationFrame(()=>(dialog.current.querySelector(target)||dialog.current.querySelector('.practice'))?.scrollIntoView({block:'center'}))
 }}/>}
 {page==='Saved'&&<SavedTips items={items} tips={tips} open={open} q={q} cat={cat}/>}
 <div className="grid">{cards.map(item=><article key={item.id}>
   <button className="card" disabled={busy} onClick={()=>open(item)}>
     <img src={'/'+(categories.indexOf(item.category)%4)+'.png'} alt=""/>
     <span className="time">{item.recording_id?<><Mic/>{t("Original voice")}</>:<><Clock/>{t("3 min")}</>}</span>
     <small>{t(item.category)}</small><b>{item.title}</b>{t("With")} {item.teacher}
     {item.step!=null&&<em>{item.step===3?t("Completed"):stepLabel(item.step+1)}</em>}
   </button>{mark(item)}
   {hits.get(item.id)?.excerpt&&<div className="searchExcerpt"><p>{hits.get(item.id).excerpt}</p>
     <OriginalClip item={item} field={hits.get(item.id).field}/></div>}
 </article>)}</div>
 {!cards.length&&!(page==='Saved'&&tips.pins.length>0&&!q&&cat==='All')&&<p>{q||cat!=='All'?t("No matches. Try another category or search."):page==='Saved'?t("Bookmark a lesson to find it here."):t("Start a lesson to track your progress here.")}</p>}
 </>}
 </main>
 <dialog ref={dialog} onClose={e=>{if(e.target===dialog.current){stopSpeech();select(null)}}}>
   <button aria-label={t("Close")} className="close" onClick={()=>dialog.current.close()}><X/></button>
   {id===-1?<Studio user={user} sarvam={sarvam} onPublish={lesson=>{
     setItems(prev=>[...prev,{...lesson,editable:true}])
     reset('Explore')
     dialog.current.close()
     window.scrollTo(0,0)
   }}/> : l&&<section>
     {alert}
 {locale==='as'&&<p className="note" role="note">লিখিত পাঠ আৰু প্ৰশ্ন অসমীয়াত। স্বয়ংক্ৰিয় কণ্ঠপাঠ ইংৰাজীত শুনিব। মূল ৰেকৰ্ডিং সলনি নহয়।</p>}
     <small>{n===3?t("Lesson complete"):stepLabel(n+1)}</small><h2>{l.title}</h2>
     {elder&&original.editable&&!translation&&<EditLesson key={l.id+'-'+l.version} lesson={original}
       update={updated=>setItems(prev=>prev.map(x=>x.id===updated.id?updated:x))}/>}
     {l.recording_id&&(l.language||'en')!==locale&&!translation&&<button disabled={loading} onClick={async()=>{
        stopSpeech();load(true)
        try{const translated=await api('/lessons/'+l.id+'/translate','POST');translate(translated)}
        catch(e){setError(e.message)}
        finally{load(false)}
     }}>{t(loading?'Translating…':'Translate lesson')}</button>}
     {translation&&<button onClick={()=>{stopSpeech();translate(null)}}>{t('Translated by Sarvam')} · {t('Original')}</button>}
     <LessonNarration item={l}/>
     {l.recording_id&&<>{t("Hear")} {l.teacher}<OriginalRecording item={l} src={audioPath(l.recording_id)}/></>}
     <p>{n===3?l.description||t("You’ve completed all three steps."):l.steps[n]}</p>
     {n<3&&<Evidence source={l.trace?.['steps.'+n]} id={l.recording_id}/>}
     {n<3&&<OriginalClip item={l} field={'steps.'+n}/>}
     {n<3&&tips.button(l.id,'steps.'+n)}
     <div className="actions">
       <ReadAloud lessonId={l.id} text={n<3?l.steps[n]:l.description||t("You’ve completed all three steps.")} label={t('Listen')}/>
       <button className="green" disabled={busy} onClick={()=>{stopSpeech();elder?setPreview((n+1)%4):change(l,{step:(n+1)%4})}}>
         {[t("Next step"),t("Next step"),t("Finish"),t("Start again")][n]}<ArrowRight/>
       </button>{mark(original)}
     </div>
     <Knowledge item={l} saveTip={tips.button}/>
     <LessonTools lesson={l} elder={elder} target={target} notices={feed.data?.items} key={l.id+':'+l.version+':'+!!translation}/>
   </section>}
 </dialog>
 </>
}
createRoot(document.getElementById('root')).render(<AccountGate>{(user,logout)=>user.role==='admin'
  ? <Admin logout={logout}/> : <App user={user} logout={logout}/>}</AccountGate>)
