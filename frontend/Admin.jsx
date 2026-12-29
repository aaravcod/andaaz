import {ReadAloud,LessonNarration} from './Narration'
import React,{useEffect,useRef,useState} from 'react'
import {Flower,LayoutDashboard,AudioLines,RefreshCw,LogOut,BookOpen,Users,MessageCircle,CheckCircle2,ArrowUpRight,Star,X,LockKeyhole,Flag,Search} from 'lucide-react'
import {api,audioPath,categories} from './api'
import './admin.css'
import {Knowledge} from './Knowledge'

const sections=['Overview','Lessons','Sessions','Questions','Feedback']
const icons={Overview:LayoutDashboard,Lessons:BookOpen,Sessions:AudioLines,Questions:MessageCircle,Feedback:Star}
const total=(rows,key)=>rows.reduce((n,row)=>n+(row[key]||0),0)
const count=(n,label)=>n+' '+label+(n===1?'':'s')
const percent=(n,d)=>d?Math.round(n/d*100)+'%':'—'
const dates=new Intl.DateTimeFormat('en-GB',{day:'numeric',month:'short',timeZone:'UTC'})
const metrics={
  Learning:{started:'First starts',completed:'Finishes'},
  Practice:{correct:'Correct',partial:'Partial',incorrect:'Incorrect',unclear:'Unclear'},
  Companion:{supported:'With sources',unsupported:'No match'},
  Questions:{asked:'Asked',answered:'Answered'},
  Publishing:{published:'Lessons published'}
}
const colors=['#226756','#d96839','#be4453','#8b75aa']

function Activity({rows,days,range,metric,select}){
  const keys=Object.keys(metrics[metric])
  const sum=row=>keys.reduce((n,k)=>n+(row[k]||0),0)
  const max=Math.max(0,...rows.map(sum))
  const activeDays=rows.filter(sum).length
  const labels=rows.map(row=>dates.format(new Date(row.day)))
  return <section className="panel">
    <div className="spread"><h2>Daily activity</h2>
      <select aria-label="Activity period" value={days} onChange={e=>range(e.target.value)}>
        {[7,30,90].map(n=><option key={n} value={n}>Last {n} days</option>)}</select>
    </div>
    <div className="metric">{Object.keys(metrics).map(k=>
      <button key={k} aria-pressed={metric===k} onClick={()=>select(k)}>{k}</button>)}</div>
    <div className="legend"><strong>{activeDays} of {rows.length} days active</strong>{keys.map((k,i)=><span key={k}><i style={{background:colors[i]}}/>{metrics[metric][k]} · {total(rows,k)}</span>)}</div>
    <div className="plot" role="group" aria-label={metric+" activity by date in UTC"}>
      {!max&&<span>No {metric.toLowerCase()} activity in this period</span>}
      {rows.map((row,j)=>{
        const description=labels[j]+' · '+keys.map(k=>metrics[metric][k]+' '+(row[k]||0)).join(', ')
        return <div key={row.day} role="img" className="column" tabIndex={sum(row)?0:undefined} aria-label={description}
          data-label={description} style={{'--point':j<rows.length/3?'0%':j>=rows.length*2/3?'-100%':'-50%'}}>
          {keys.map((k,i)=><i key={k} style={{background:colors[i],height:84*(row[k]||0)/(max||1)+'%'}}/>)}
          {sum(row)>0&&days==='7'&&sum(row)}
        </div>
      })}
    </div>
    <div className="axis" data-days={days}>{(days==='7'?labels:[labels[0],labels[Math.floor(labels.length/2)],labels.at(-1)]).map(label=><span key={label}>{label}</span>)}</div>
    <p className="sub">{metric==='Practice'?'Free-form attempts only. ':metric==='Learning'?'Finishes include repeated completions. ':''}Dates are UTC.</p>
  </section>
}

function Overview({stats:s,go,days,range,open,metric,select}){
  const lessons=s.lessons,starts=total(lessons,'starts'),completed=total(lessons,'completed')
  const published=lessons.filter(l=>l.recording).length
  const ratings=total(lessons,'ratings')
  const cards=[
    [Users,'Community',s.learners+s.elders,count(s.learners,'learner')+' · '+count(s.elders,'elder')],
    [BookOpen,'Library',lessons.length,published+' published · '+(lessons.length-published)+' starter'],
    [CheckCircle2,'Completion',percent(completed,starts),completed+' of '+count(starts,'start')+' finished'],
    [MessageCircle,'Pending questions',s.pending,s.answered+' answered']
  ]
  return <>
    <div className="stats" aria-label="All-time totals">{cards.map(([Icon,label,value,note])=>
      <div key={label} className="panel"><div className="spread">{label}<Icon size={21}/></div>
        <b>{value}</b><span>{note}</span></div>)}</div>
    <div className="adminSplit">
      <Activity rows={s.activity} days={days} range={range} metric={metric} select={select}/>
      <section className="panel quick"><h2>Review queue</h2>
        {[['Questions',s.pending,'Waiting for elders'],['Sessions',s.sessions,'Recorded sessions'],['Feedback',ratings,'Learner ratings']].map(([key,n,label])=>{
          const Icon=icons[key]
          return <button key={key} onClick={()=>go(key,key==='Questions'?'Pending':'All')}><Icon/>{label}<b>{n}</b><ArrowUpRight/></button>
        })}
      </section>
    </div>
    <div className="panel"><div className="spread"><h2>Lesson performance</h2><button onClick={()=>go('Lessons')}>All lessons <ArrowUpRight/></button></div>
      <LessonTable lessons={[...lessons].sort((a,b)=>b.starts-a.starts).slice(0,5)} open={open}/></div>
  </>
}

function LessonTable({lessons,open}){
  return <div className="tableScroll"><table>
    <thead><tr>{['Lesson','Starts','Finished','Completion','Saved','Rating'].map(x=><th key={x}>{x}</th>)}</tr></thead>
    <tbody>{lessons.map(l=><tr key={l.id}>
      <td><div className="lessonCell">
        <img src={'/'+Math.max(0,categories.indexOf(l.category)%4)+'.png'} alt=""/>
        <div><button onClick={()=>open('/lessons/'+l.id)}>{l.title}<ArrowUpRight/></button>
        <span>{l.teacher} · {l.recording?'Published':'Starter'}</span></div>
      </div></td>
      <td>{l.starts}</td><td>{l.completed}</td><td><div className="completion">{l.starts>0&&<meter min="0" max={l.starts} value={l.completed} aria-label="Lesson completion"/>}{percent(l.completed,l.starts)}</div></td><td>{l.saved}</td>
      <td>{l.ratings?l.average.toFixed(1)+' ('+l.ratings+')':'—'}</td>
    </tr>)}</tbody>
  </table></div>
}

function Review({path,close}){
  const ref=useRef()
  const [item,set]=useState(null),[error,report]=useState('')
  useEffect(()=>{
    ref.current.showModal()
    api('/admin'+path).then(set).catch(e=>report(e.message))
  },[path])
  return <dialog ref={ref} className="adminReview" aria-label="Source review" onClose={close}>
    <button className="close" aria-label="Close review" onClick={()=>ref.current.close()}><X/></button>
    {!item?<p role="status">{error||'Opening review…'}</p>:<>
      <small>{item.sources?'Published content':'Shared draft'} · {item.category}</small>
      <h2>{item.title||'Untitled draft'}</h2>
      {item.teacher&&<p>{item.teacher}</p>}
      {item.recording_id&&<><h3>Recording #{item.recording_id}</h3><audio controls preload="none" src={audioPath(item.recording_id)}/></>}
      {item.transcript&&<><h3>Source transcript</h3><p>{item.transcript}</p></>}
      <LessonNarration item={item}/>
      <Knowledge item={item}/>
      {item.sources?<><h3>Companion sources</h3>
        {item.sources.map(s=><div className="citation" key={s.id}>
          <small>#{s.id} · {s.label}</small>{s.context&&<p>{s.context}</p>}<p>{s.text}</p><ReadAloud lessonId={item.id} text={s.text}/>
        </div>)}</>:<>
          <h3>Extracted steps</h3><ol>{item.steps.map((step,i)=><li key={i}>{step||'Awaiting input'}</li>)}</ol>
          {Object.entries(item.cues||{}).map(([sense,text])=><p key={sense}>{sense} · {text}</p>)}
          {item.interview?.map((turn,i)=><div className="citation" key={i}>{turn.question}<p>{turn.answer}</p></div>)}
          {item.follow_up&&<p>{item.follow_up}</p>}
        </>}
      {item.practice&&<><h3>Practice decision</h3>
        {Object.entries(item.practice).map(([label,value])=><div key={label}><small>{label}</small><p>{value}</p></div>)}</>}
    </>}
  </dialog>
}

const notes={
  Lessons:'Starts count each learner once per lesson. Completion reflects current progress. Open a lesson to review its sources.',
  Sessions:'Only published lessons and drafts shared by an elder can be opened.',
  Questions:'Prioritize a question to move it up the elder’s inbox. Its text stays private until the elder answers.',
  Feedback:'Each learner can update one rating per lesson. Account details are hidden.'
}
const filters={
  Lessons:['Published','Starter'],Sessions:['Shared','Published','Private'],
  Questions:['Pending','Priority','Answered'],Feedback:['1 star','2 stars','3 stars','4 stars','5 stars']
}
function Browse({page,rows,open,flag,busy,initialFilter}){
  const [query,search]=useState(''),[filter,pick]=useState(initialFilter)
  const items=rows.filter(r=>{
    const state=r.status||(page==='Questions'?(r.answer?'Answered':'Pending'):
      page==='Feedback'?r.rating+(r.rating===1?' star':' stars'):r.recording?'Published':'Starter')
    return (filter==='All'||filter===state||(filter==='Priority'&&r.priority))&&
      [r.id,r.title,r.teacher,r.lesson,r.comment,r.question,r.answer,r.category].join(' ').toLowerCase().includes(query.trim().toLowerCase())
  })
  return <section className="panel browse">
    <div className="spread">
      <label><Search size={17}/><input type="search" aria-label="Search" placeholder={'Search '+page.toLowerCase()} value={query} onChange={e=>search(e.target.value)}/></label>
      <select aria-label="Filter" value={filter} onChange={e=>pick(e.target.value)}>
        {['All',...filters[page]].map(k=><option key={k}>{k}</option>)}
      </select>
    </div>
    <p className="sub"><span role="status">{items.length} of {rows.length}</span> · {notes[page]}</p>
    {!items.length?<p>{rows.length?'No matching results.':'No '+page.toLowerCase()+' yet.'}</p>:
      page==='Lessons'?<LessonTable lessons={items} open={open}/>:
      items.map((r,i)=><div className="spread entry" key={r.id??i}>
        {page==='Sessions'?<>
          <div><small>Session #{r.id} · {r.format}</small>{r.title||r.status+' recording'}</div>
          {r.status==='Private'?<span><LockKeyhole size={15}/> Private</span>:
          <button className="green" onClick={()=>open(r.lesson?'/lessons/'+r.lesson:'/sessions/'+r.id)}>
            {r.lesson?'Review lesson':'Review draft'}<ArrowUpRight/></button>}
        </>:page==='Questions'?<>
          <div><small>#{r.id} · {r.teacher} · {r.answer?'Answered':r.priority?'Priority':'Pending'}</small>{r.lesson}
            {r.answer&&<><p>{r.question}</p><p>{r.answer}</p></>}</div>
          {!r.answer&&<button className="green" disabled={busy} onClick={()=>flag(r)}><Flag/>{r.priority?'Remove priority':'Prioritize'}</button>}
        </>:<>
          <div><small>{r.day}</small>{r.title}{r.comment&&<p>{r.comment}</p>}</div>
          <span><Star size={17} fill="#ffd083"/> {r.rating} / 5</span>
        </>}
      </div>)}
  </section>
}

export default function Admin({logout}){
  const [metric,select]=useState('Learning')
  const [page,setPage]=useState('Overview'),[days,range]=useState('7'),[path,open]=useState('')
  const [data,set]=useState(null),[error,report]=useState(''),[busy,wait]=useState(false),[version,reload]=useState(0)
  const [initialFilter,setFilter]=useState('All')
  function go(name,filter='All'){
    setFilter(filter)
    setPage(name)
    window.scrollTo(0,0)
  }
  const endpoint=['Overview','Lessons'].includes(page)?'dashboard?days='+days:page.toLowerCase()
  useEffect(()=>{
    const abort=new AbortController()
    wait(true);report('')
    api('/admin/'+endpoint,'GET',undefined,abort.signal)
      .then(value=>{if(!abort.signal.aborted)set({endpoint,value})})
      .catch(e=>{if(!abort.signal.aborted)report(e.message)})
      .finally(()=>{if(!abort.signal.aborted)wait(false)})
    return ()=>abort.abort()
  },[endpoint,version])
  async function flag(row){
    wait(true);report('')
    try{await api('/admin/questions/'+row.id,'PUT',{priority:!row.priority});reload(n=>n+1)}
    catch(e){report(e.message);wait(false)}
  }
  const result=data?.endpoint===endpoint?data.value:null
  return <div className="admin" lang="en">
    <header className="adminBar">
      <div className="adminBrand"><strong><Flower size={32}/>Andaaza</strong><span>Admin dashboard</span></div>
      <nav aria-label="Administration">{sections.map(name=>{
        const Icon=icons[name]
        return <button key={name} aria-current={page===name?'page':undefined} onClick={()=>go(name)}><Icon/>{name}</button>
      })}</nav>
      <button className="signOut" onClick={logout}><LogOut/>Log out</button>
    </header>
    <main className="wrap" aria-busy={busy}>
      <div className="spread heading"><div><h1>{page}</h1>
        {page==='Overview'&&<p className="sub">All-time totals across Andaaza</p>}</div>
        <button disabled={busy} onClick={()=>reload(n=>n+1)}><RefreshCw/>{busy?'Loading…':'Refresh'}</button></div>
      {error&&<p role="alert">{error}</p>}
      {busy&&!result&&<p role="status">Loading {page.toLowerCase()}…</p>}
      {result&&(page==='Overview'?<Overview stats={result} go={go} days={days} range={range} open={open} metric={metric} select={select}/>:
        <Browse key={page+initialFilter} initialFilter={initialFilter} page={page} rows={page==='Lessons'?result.lessons:result} open={open} flag={flag} busy={busy}/>)}
      {path&&<Review path={path} close={()=>open('')}/>}
    </main>
  </div>
}
