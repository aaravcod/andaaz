import {ReadAloud,LessonNarration,stopSpeech} from './Narration'
import {t,tr,locale,languageHeaders,stepLabel,Language,SpeechPreference} from './language'
import React,{useState,useRef,useEffect} from 'react'
import {createRoot} from 'react-dom/client'
import {AudioLines,MessageCircle,Bookmark,Compass,BookOpen,Mic,Search,Play,Flower,Clock,X,ArrowRight,Leaf,Spool,CookingPot,Amphora,LayoutGrid} from 'lucide-react'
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
import './experience.css'

const artwork=item=>'/'+Math.max(0,categories.indexOf(item.category)%4)+'.png'

function Feature({elder,items,open,mark,busy}){
 const [index,choose]=useState(0)
 const featured=items[index]
 return <section className={'hero'+(elder?' teachingHero':'')}>
   <div className="featureArt">
     <img className="cover" key={featured.id} alt="" src={elder?'/3.png':artwork(featured)}/>
     {!elder&&<div className="featurePicker" role="group" aria-label={t('Featured lesson')}>
       {items.slice(0,4).map((lesson,i)=><button key={lesson.id} aria-pressed={index===i}
          aria-label={t('Featured lesson')+' · '+lesson.title} title={lesson.title}
          onClick={()=>{if(i!==index){stopSpeech();choose(i)}}}>
         <img src={artwork(lesson)} alt=""/>
       </button>)}
     </div>}
   </div>
   {elder?<div className="intro">
     <small><Mic/>{t('Elder')}</small>
     <h1>{tr('What would you like to teach?','आप क्या सिखाना चाहते हैं?','Aap kya sikhana chahte hain?')}</h1>
     <p>{t('Record your skills and answer learners’ questions.')}</p>
     <button className="green" onClick={()=>open()}><AudioLines/>{t('Voice studio')}</button>
   </div>:<div className="intro">
     <div aria-live="polite" aria-atomic="true">
       <small><BookOpen/>{t('Featured lesson')} · {t(featured.category)}</small>
       <h1>{featured.title}</h1><p>{featured.description}</p>
       <div className="by">{t('With')} {featured.teacher} <span>·</span> <Clock/> {t('3 min')}</div>
     </div>
     <div className="actions">
       <button className="gold" disabled={busy} onClick={()=>open(featured)}>
         <Play fill="currentColor"/>{featured.step==null?t('Start lesson'):featured.step===3?t('Review lesson'):t('Continue lesson')}
       </button>
       {mark(featured)}
       <ReadAloud key={featured.id} lessonId={featured.id} text={[featured.title,featured.description]} label={tr('Listen to introduction','परिचय सुनें','Introduction sunein')}/>
     </div>
   </div>}
 </section>
}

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
 const home=page==='Explore'&&cat==='All'&&!show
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
 <header className="appHeader"><div className="wrap bar"><strong><Flower size={36}/>Andaaza</strong>
 <nav>{tabs.map((name,i)=>{
   const Icon=name==='Questions'?MessageCircle:[Compass,BookOpen,Bookmark][i]
   return <button key={name} aria-current={page===name?'page':undefined} className={page===name?'active':''} onClick={()=>reset(name)}><Icon/>{t(name)}</button>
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
 <button className="searchToggle" aria-expanded={show} aria-label={t("Search lessons")} onClick={()=>{stopSpeech();if(page==='Questions')go('Explore');toggle(!show);search('')}}>{show?<X/>:<Search/>}</button>
  {elder&&<button className="green" onClick={()=>open()}><Mic/>{t("Share a skill")}</button>}
 <details className="profile"><summary>{user.name.slice(0,1).toUpperCase()}<span>{elder?t("Elder"):t("Learner")}</span></summary>
 <section><b>{user.name}</b><p>{user.email}</p><SpeechPreference/><Recovery/><button onClick={logout}>{t("Log out")}</button></section></details></div></header>
 <main className="wrap libraryPage">
 {alert}
 {locale==='as'&&<p className="note" role="note">লিখিত পাঠ আৰু প্ৰশ্ন অসমীয়াত। স্বয়ংক্ৰিয় কণ্ঠপাঠ ইংৰাজীত শুনিব। মূল ৰেকৰ্ডিং সলনি নহয়।</p>}
 {page==='Questions'?<Inbox target={target} notices={feed.data?.items}/>:<>
 {show&&<div className="librarySearch"><Search/><input autoFocus type="search" maxLength={160} aria-label={t("Search skills or teachers")}
   placeholder={t("Search skills or teachers")} value={q} onChange={e=>search(e.target.value)}
   onKeyDown={e=>{if(e.key==='Escape'){search('');toggle(false);document.querySelector('.searchToggle')?.focus()}}}/></div>}
 {home&&<Feature elder={elder} items={items} open={open} mark={mark} busy={busy}/>}
 <div className="shelf"><h2>{page==='Explore'?t("Explore lessons"):t(page)}</h2>
 <div className="chips">{['All',...categories].map((x,i)=>{
   if(x==='Other'&&!items.some(t=>t.category===x))return null
   const Icon=[LayoutGrid,CookingPot,Amphora,Leaf,Spool,Flower][i]
   return <button key={x} aria-pressed={cat===x} className={cat===x?'green':''} onClick={()=>{stopSpeech();filter(x)}}><Icon/>{t(x)}</button>
 })}</div></div>
 {page==='My learning'&&!q&&id===null&&<LearningPath items={items} category={cat} open={(item,stage)=>{
   open(item)
   const target={signs:'.signs',decide:'.practice',explain:'.freePractice',review:'.practice'}[stage]
   if(target)requestAnimationFrame(()=>(dialog.current.querySelector(target)||dialog.current.querySelector('.practice'))?.scrollIntoView({block:'center'}))
 }}/>}
 {page==='Saved'&&<SavedTips items={items} tips={tips} open={open} q={q} cat={cat}/>}
 <div className="grid">{cards.map(item=><article key={item.id}>
   <button className="card" disabled={busy} onClick={()=>open(item)}>
     <img src={artwork(item)} alt="" loading="lazy"/>
     <span className="lessonCopy">
       <span className="lessonInfo">{t(item.category)} <span>·</span>
         {item.recording_id?<><Mic/>{t("Original voice")}</>:<><Clock/>{t("3 min")}</>}
       </span>
       <b>{item.title}</b>
       <span>{t("With")} {item.teacher}</span>
       {item.step!=null&&<em>{item.step===3?t("Completed"):stepLabel(item.step+1)}</em>}
     </span>
   </button>{mark(item)}
   {hits.get(item.id)?.excerpt&&<div className="searchExcerpt"><p>{hits.get(item.id).excerpt}</p>
     <OriginalClip item={item} field={hits.get(item.id).field}/></div>}
 </article>)}</div>
 {!cards.length&&!(page==='Saved'&&tips.pins.length>0&&!q&&cat==='All')&&<p>{q||cat!=='All'?t("No matches. Try another category or search."):page==='Saved'?t("Bookmark a lesson to find it here."):t("Start a lesson to track your progress here.")}</p>}
 </>}
 </main>
 <dialog className="workspace" ref={dialog} onClose={e=>{if(e.target===dialog.current){stopSpeech();select(null)}}}>
   <button aria-label={t("Close")} className="close" onClick={()=>dialog.current.close()}><X/></button>
   {id===-1?<Studio user={user} sarvam={sarvam} onPublish={lesson=>{
     setItems(prev=>[...prev,{...lesson,editable:true}])
     reset('Explore')
     dialog.current.close()
     window.scrollTo(0,0)
   }}/> : l&&<section className="lessonReader">
     {alert}
 {locale==='as'&&<p className="note" role="note">লিখিত পাঠ আৰু প্ৰশ্ন অসমীয়াত। স্বয়ংক্ৰিয় কণ্ঠপাঠ ইংৰাজীত শুনিব। মূল ৰেকৰ্ডিং সলনি নহয়।</p>}
     <div className="readerHeading">
       <img src={artwork(l)} alt=""/>
       <div><small>{n===3?t("Lesson complete"):stepLabel(n+1)}</small><h2>{l.title}</h2>
       <div className="stepTrack" aria-hidden="true">{[0,1,2].map(i=><span key={i} className={i<=n?'filled':''}/>)}</div></div>
     </div>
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
     <p className="stepText">{n===3?l.description||t("You’ve completed all three steps."):l.steps[n]}</p>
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
