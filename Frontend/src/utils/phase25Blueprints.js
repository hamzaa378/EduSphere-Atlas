// Portable INSTRUCTOR learning content only. No grades, exam answers, enrollments,
// student IDs, scheduling or links scoped to the originating course.
export const BLUEPRINT_FORMAT='edusphere-learning-blueprint-v1'
export function exportLearningBlueprint(modules){
 if(!Array.isArray(modules)||!modules.length||modules.length>100)throw Error('Export requires 1–100 instructor-visible modules.')
 const indexes=new Map(modules.map((m,i)=>[Number(m.module_id),i]))
 const prepared=modules.map((m,i)=>{
  const prerequisite=m.prerequisite_module_id==null?null:indexes.get(Number(m.prerequisite_module_id))
  if(m.prerequisite_module_id!=null&&(prerequisite===undefined||prerequisite>=i))throw Error('Invalid prerequisite order for portable export.')
  return {title:String(m.title||''),description:String(m.description||''),outcome_label:String(m.outcome_label||''),prerequisite_index:prerequisite,
   lessons:(Array.isArray(m.lessons)?m.lessons:[]).map(l=>({title:String(l.title||''),body:String(l.body||'')}))}
 })
 const result={format:BLUEPRINT_FORMAT,modules:prepared}
 validateLearningBlueprint(result)
 return result
}
export function validateLearningBlueprint(value){
 if(!value||typeof value!=='object'||Array.isArray(value)||Object.keys(value).sort().join(',')!=='format,modules'||value.format!==BLUEPRINT_FORMAT)throw Error('Unsupported blueprint format.')
 if(!Array.isArray(value.modules)||value.modules.length<1||value.modules.length>100)throw Error('Blueprint must contain 1–100 modules.')
 let count=0;const seen=new Set()
 value.modules.forEach((module,index)=>{
  if(!module||typeof module!=='object'||Array.isArray(module)||Object.keys(module).some(k=>!['title','description','outcome_label','prerequisite_index','lessons'].includes(k)))throw Error(`Invalid module ${index+1}.`)
  if(typeof module.title!=='string'||!module.title.trim()||module.title.length>160)throw Error(`Invalid module title ${index+1}.`)
  if(seen.has(module.title.trim().toLowerCase()))throw Error('Duplicate module title.');seen.add(module.title.trim().toLowerCase())
  for(const key of ['description','outcome_label'])if(module[key]!=null&&(typeof module[key]!=='string'||module[key].length>(key==='description'?2000:160)))throw Error(`Invalid ${key}.`)
  if(module.prerequisite_index!=null&&(!Number.isSafeInteger(module.prerequisite_index)||module.prerequisite_index<0||module.prerequisite_index>=index))throw Error('Invalid prerequisite index.')
  if(!Array.isArray(module.lessons)||module.lessons.length>50)throw Error(`Too many lessons in module ${index+1}.`)
  const titles=new Set()
  module.lessons.forEach(l=>{
   if(!l||typeof l!=='object'||Array.isArray(l)||Object.keys(l).some(k=>!['title','body'].includes(k))||typeof l.title!=='string'||!l.title.trim()||l.title.length>160||typeof l.body!=='string'||l.body.length>4000)throw Error('Invalid lesson data.')
   const key=l.title.trim().toLowerCase();if(titles.has(key))throw Error('Repeated lesson title.');titles.add(key)
  })
  count+=module.lessons.length
  if(count>5000)throw Error('Too many lessons.')
 })
 return {modules:value.modules.length,lessons:count}
}
export function readLearningBlueprint(filename,text){
 if(!String(filename).toLowerCase().endsWith('.json')||typeof text!=='string'||text.length>220000)throw Error('Select a blueprint JSON file under 220 KB.')
 let value
 try{value=JSON.parse(text)}catch{throw Error('Blueprint JSON could not be parsed.')}
 validateLearningBlueprint(value)
 return value
}
