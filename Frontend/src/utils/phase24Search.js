import { academicId, academicCourseLink, assessmentLink } from './lmsNavigation.js'
// Search only resources already returned by authenticated, role-scoped APIs.
// Never index question answer keys, grading metadata, hidden tests, or locked lesson bodies.
const compact = s => String(s??'').trim().toLowerCase().replace(/\s+/g,' ')
const bounded = (s,n=180)=>String(s??'').slice(0,n)
const safeID = academicId
const allowedTabs=new Set(['overview','path','materials','announcements','assignments','quizzes'])
export function courseRoute(id,tab='overview'){
 const key=safeID(id);if(!key)return null
 return academicCourseLink(key,allowedTabs.has(tab)?tab:'overview')
}
export function flattenAuthorizedCourse(course, path={}, extras={}, role=null){
 const id=safeID(course?.offering_id)
 if(!id)return []
 const code=bounded(course.course_code,80),title=bounded(course.course_name,180)
 const base=[{kind:'Course',title:`${code} · ${title}`,detail:bounded(course.section_code,50),to:courseRoute(id)}]
 if(path && Array.isArray(path.modules)) for(const module of path.modules.slice(0,100)){
  // Trust the server access filter but never index a locked module's body.
  const heading=bounded(module.title,160)
  base.push({kind:'Module',title:heading,detail:code,to:courseRoute(id,'path'),text:bounded(module.outcome_label,160)})
  if(module.locked)continue
  for(const lesson of (module.lessons||[]).slice(0,50)){
   base.push({kind:'Lesson',title:bounded(lesson.title,160),detail:`${code} · ${heading}`,to:courseRoute(id,'path'),text:bounded(lesson.body,1200)})
  }
 }
 for(const [kind,tab,key] of [['Material','materials','materials'],['Assignment','assignments','assignments'],['Quiz','quizzes','quizzes'],['Announcement','announcements','announcements']]){
  for(const item of (Array.isArray(extras[key])?extras[key]:[]).slice(0,120)){
   const label=item.title||item.material_title||item.assignment_title||item.quiz_title||item.announcement_title||item.filename
   if(label)base.push({kind,title:bounded(label,180),detail:code,to:kind==='Assignment'?assessmentLink(id,item.assignment_id,'ASSIGNMENT',role):courseRoute(id,tab)})
  }
 }
 return base.slice(0,650)
}
export function searchAuthorized(items,query,{limit=80,kind='All'}={}){
 const words=compact(query).slice(0,140).split(' ').filter(Boolean)
 const safeLimit=Math.min(500,Math.max(1,Number(limit)||80))
 const allowed=new Set(['All','Course','Module','Lesson','Material','Assignment','Quiz','Announcement','Question'])
 return (Array.isArray(items)?items:[]).filter(item=>item && allowed.has(item.kind) && (kind==='All'||item.kind===kind) &&
   words.every(word=>compact(`${item.title} ${item.detail} ${item.text||''}`).includes(word)))
  .slice(0,safeLimit).map(item=>({kind:item.kind,title:bounded(item.title,180),detail:bounded(item.detail,180),to:item.to})) // explicitly allowlisted presentation fields; never forward hidden properties
}
export function searchQuestionInventory(questions){
 return (Array.isArray(questions)?questions:[]).slice(0,500).filter(q=>safeID(q.question_id)).map(q=>({
  kind:'Question',title:bounded(q.question_text,170),detail:`${bounded(q.question_type,40)} · ${bounded(q.topic_tag,80)}`,to:'/question-bank'
 }))
}
