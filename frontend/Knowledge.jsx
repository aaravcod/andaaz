import {ReadAloud} from './Narration'
import React from 'react'
import {OriginalClip} from './VoiceClips'
import {tr,t} from './language'

const groups={
  prerequisites:tr('Prerequisites','तैयारी','Taiyaari'),
  tips:tr('Expert tips','अनुभव के सुझाव','Expert tips'),
  decisions:tr('Decision rules','निर्णय के संकेत','Faisle ke sanket'),
  mistakes:tr('Common mistakes','आम गलतियाँ','Aam galtiyan'),
  warnings:tr('Warnings','सावधानियाँ','Savdhaniyan'),
  examples:tr('Examples','उदाहरण','Examples')
}
const levels={Beginner:tr('Beginner','शुरुआती','Beginner'),Intermediate:tr('Intermediate','मध्यम','Intermediate'),Advanced:tr('Advanced','उन्नत','Advanced')}

export function Evidence({source,id}){
  if(!source)return null
  if(source.kind==='edit')return <small>{tr('Teacher edit','शिक्षक का संपादन','Teacher edit')}</small>
  return <details className="turn">
    <summary>{source.turn?tr('Answer','जवाब','Jawaab')+' #'+source.turn:tr('Transcript','प्रतिलेख','Transcript')} · {tr('Recording','रिकॉर्डिंग','Recording')} #{id||source.recording_id}</summary>
    <p>“{source.quote}”</p>
    <small>{tr('Characters','अक्षर','Characters')} {source.start+1}–{source.end}</small>
  </details>
}

export function Knowledge({item,review=false,id=item.recording_id,saveTip}){
  const keys=Object.keys(item.knowledge||{})
  if(!item.difficulty&&!keys.length&&!item.trace)return null
  return <section className="knowledge">
    {review&&<>
      <h3>{tr('Review extracted knowledge','निकाली गई जानकारी जाँचें','Knowledge review karein')}</h3>
      <label>{tr('Difficulty','कठिनाई','Level')}<select name="difficulty" defaultValue={item.difficulty||'Beginner'}>
        {Object.entries(levels).map(([key,label])=><option key={key} value={key}>{label}</option>)}
      </select></label>
      {item.gaps?.length>0&&<details><summary>{tr('Open questions · private','अधूरे सवाल · निजी','Baaki sawaal · private')}</summary>
        {item.gaps.map((text,i)=><p key={i}>{text}</p>)}</details>}
      {keys.length>0&&<p>{tr('Tick only the notes you want to publish.','सिर्फ वे बातें चुनें जिन्हें प्रकाशित करना है।','Sirf publish karne wale notes chunein.')}</p>}
    </>}
    {!review&&item.difficulty&&<small>{levels[item.difficulty]}</small>}
    {keys.map(k=><div key={k}><h3>{groups[k]}</h3>
      {item.knowledge[k].map((text,i)=><div key={i}>
        {review?<label className="check"><input type="checkbox" name="selected" value={k+'.'+i}/>{text}</label>:<p>{text}</p>}
        <Evidence source={item.trace?.['knowledge.'+k+'.'+i]} id={id}/>
        <ReadAloud lessonId={item.id} text={text} label={t('Listen')}/>
        <OriginalClip item={item} field={'knowledge.'+k+'.'+i}/>
        {saveTip?.(item.id,'knowledge.'+k+'.'+i)}
      </div>)}
    </div>)}
    {Object.keys(item.trace||{}).some(k=>!k.startsWith('knowledge.'))&&
      <details><summary>{tr('Source references','स्रोत देखें','Sources dekhein')}</summary>
        {Object.entries(item.trace).filter(([k])=>!k.startsWith('knowledge.')).map(([k,ref])=>{
          const [group,index]=k.split('.')
          const label=group==='steps'?t('Step')+' '+(+index+1):group==='cues'?t(index):
            group==='interview'?t('Voice interview')+' '+(+index+1):group==='practice'?
            (index==='correct'?t('Correct action'):t('Why is that the right action?')):t('Your answer')
          return <div key={k}><h4>{label}</h4><Evidence source={ref} id={id}/><OriginalClip item={item} field={k}/></div>
        })}
      </details>}
    {review&&item.interview?.length>0&&<label className="check">
      <input type="checkbox" name="excerpts"/>
      {tr('Allow the quoted parts of my answers used in these steps, signs, selected notes and practice. Full answers are chosen separately.',
      'चरणों, संकेतों, चुनी बातों और अभ्यास में इस्तेमाल किए गए मेरे जवाबों के अंश प्रकाशित करें। पूरे जवाब अलग चुनें।',
      'Steps, signs, chune notes aur practice mein mere jawaabon ke quotes publish karein. Poore jawaab alag chunein.')}
    </label>}
  </section>
}
