// Navigation hints only: every target still goes through existing server authorization.
export function academicId(value) {
  if (typeof value !== 'string' && typeof value !== 'number') return null
  const text=String(value)
  return /^[1-9]\d*$/.test(text) && !/\s/.test(text) && Number.isSafeInteger(Number(text)) && Number(text)<=2147483647 ? text : null
}
const tabs=new Set(['overview','path','materials','announcements','community','sessions','assignments','quizzes','exams'])
export function academicCourseLink(offering,tab='overview') {
  const id=academicId(offering)
  return id ? `/offerings/${id}?tab=${tabs.has(tab)?tab:'overview'}` : null
}
export function assessmentLink(offering,id,kind,role) {
  const course=academicId(offering), activity=academicId(id)
  if(!course || !['ASSIGNMENT','QUIZ'].includes(kind))return null
  const base=academicCourseLink(course,kind==='ASSIGNMENT'?'assignments':'quizzes')
  if(kind==='ASSIGNMENT' && activity && role==='STUDENT')return `${base}&assignment=${activity}`
  if(kind==='ASSIGNMENT' && activity && role==='INSTRUCTOR')return `${base}&review_assignment=${activity}`
  return base
}
export function scheduleLink(event) {
  const course=academicId(event?.offering_id)
  if(!course || typeof event.id!=='string')return null
  const [kind,id,...rest]=event.id.split(':')
  if(rest.length || kind!==event.kind || !academicId(id))return null
  if(kind==='ASSIGNMENT')return assessmentLink(course,id,kind,'STUDENT')
  if(kind==='QUIZ_OPEN'||kind==='QUIZ_CLOSE')return academicCourseLink(course,'quizzes')
  if(kind==='EXAM')return academicCourseLink(course,'exams')
  return null
}
// Restrict stored course resource links to their own course and an explicit tab.
export function courseResourceLink(path,offering) {
  const id=academicId(offering)
  if(!id || typeof path!=='string' || path.length>250)return null
  const match=/^\/offerings\/([1-9]\d*)(?:\?tab=([a-z-]+))?$/.exec(path)
  if(!match || match[0]!==path || match[1]!==id || (match[2]&&!tabs.has(match[2])))return null
  return path
}
