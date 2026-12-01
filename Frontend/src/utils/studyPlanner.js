import { academicId, scheduleLink } from './lmsNavigation.js'
// Validate untrusted, browser-local planner imports. Never interpret task text as markup.
export function normalizeTask(value, fallbackId) {
  if (!value || typeof value !== 'object' || Array.isArray(value) || typeof value.title !== 'string') return null
  const title = value.title.trim().slice(0, 140)
  if (!title) return null
  const date = typeof (value.date || value.due) === 'string' && /^\d{4}-\d{2}-\d{2}$/.test(value.date || value.due) ? (value.date || value.due) : ''
  return {id:String(value.id || fallbackId).slice(0,70),title,date,done:value.done === true}
}
export function importStudyTasks(text, existing=[]) {
  if (typeof text !== 'string' || text.length > 150000) throw new Error('Planner file is too large.')
  let parsed
  try { parsed = JSON.parse(text) } catch { throw new Error('This file does not contain valid JSON.') }
  if (parsed?.format !== 'edusphere-study-tasks-v1' || !Array.isArray(parsed.tasks)) throw new Error('Choose an EduSphere planner backup file.')
  if (parsed.tasks.length > 100) throw new Error('The planner supports a maximum of 100 tasks.')
  const output = (Array.isArray(existing) ? existing : []).map((x,i)=>normalizeTask(x,`existing-${i}`)).filter(Boolean)
  const seen = new Set(output.map(x=>x.id))
  let added = 0
  for (const [i,raw] of parsed.tasks.entries()) {
    const task = normalizeTask(raw,`import-${i}`)
    if (!task) continue
    if (seen.has(task.id)) continue
    if (output.length >= 100) break
    seen.add(task.id); output.push(task); added++
  }
  return {tasks:output,added}
}
export function exportStudyTasks(tasks) {
  return JSON.stringify({format:'edusphere-study-tasks-v1',exported_at:new Date().toISOString(),tasks:(Array.isArray(tasks)?tasks:[]).map((x,i)=>normalizeTask(x,`task-${i}`)).filter(Boolean)},null,2)
}

// Explicitly copied planning task, not an official assessment or completion record.
export function addScheduledTask(tasks,event,timezone='UTC') {
  if(!Array.isArray(tasks)||!event||typeof event.name!=='string'||!event.name.trim()||!academicId(event.offeringId)||!scheduleLink({...event,offering_id:event.offeringId}))throw Error('Invalid academic activity.')
  const id=`academic:${event.offeringId}:${event.id}`
  if(tasks.some(task=>task.id===id))return {tasks,added:false}
  if(tasks.length>=100)throw Error('The planner supports a maximum of 100 tasks.')
  const at=new Date(event.at)
  if(!Number.isFinite(at.getTime()))throw Error('Invalid academic date.')
  let date
  if(event.all_day){date=String(event.at).slice(0,10);if(!/^\d{4}-\d{2}-\d{2}$/.test(date))throw Error('Invalid academic date.')}
  else {const parts=new Intl.DateTimeFormat('en-CA',{timeZone:timezone,year:'numeric',month:'2-digit',day:'2-digit'}).formatToParts(at);date=['year','month','day'].map(type=>parts.find(p=>p.type===type).value).join('-')}
  const task=normalizeTask({id,title:`${event.course?event.course+' · ':''}${event.name} (${event.kind.replaceAll('_',' ').toLowerCase()})`,date,done:false},id)
  return {tasks:[task,...tasks],added:true}
}
