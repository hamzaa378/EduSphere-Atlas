import { academicId, assessmentLink } from './lmsNavigation.js'
/** Bounded teaching activity projection: no marks, grading tests, or student identities. */
export const MAX_QUEUE_OFFERINGS = 40
export const MAX_QUEUE_PER_TYPE = 150
export const MAX_QUEUE_ROWS = 500
const positive = value => academicId(value) ? Number(value) : null
const clean = (value, fallback) => String(value || fallback).slice(0, 180)
function normalizeDue(value) {
  if (value == null || value === '') return null
  const d = new Date(value)
  return Number.isFinite(d.getTime()) ? d.getTime() : null
}

export function projectTeachingQueue(offerings, activities, now=Date.now()) {
  if (!Array.isArray(offerings) || offerings.length > MAX_QUEUE_OFFERINGS || !Array.isArray(activities) || activities.length > MAX_QUEUE_ROWS) {
    throw new Error('Teaching queue exceeds the supported bounded preview size.')
  }
  const scope = new Map()
  for (const o of offerings) {
    const id = positive(o?.offering_id)
    if (id) scope.set(id, {code:clean(o.course_code, 'Course'), name:clean(o.course_name,'Untitled'), section:clean(o.section_code, '')})
  }
  const output = []
  for (const a of activities) {
    const id = positive(a?.id), offeringId = positive(a?.offering_id)
    if (!id || !scope.has(offeringId) || !['QUIZ','ASSIGNMENT'].includes(a?.type)) continue
    const due = normalizeDue(a.due_at)
    const isPractice = String(a.is_practice || '').toUpperCase() === 'Y'
    output.push({id, offeringId, type:a.type, title:clean(a.title,'Untitled activity'),
      ...scope.get(offeringId), dueAt:due === null ? null : new Date(due).toISOString(),
      timing:due === null ? 'UNSCHEDULED' : due < now ? 'PAST_DATE' : due - now <= 7*86400000 ? 'COMING_SOON' : 'LATER',
      isPractice, route:a.type === 'QUIZ' && !isPractice ? `/instructor/quizzes/${id}/grading` : assessmentLink(offeringId,id,a.type,'INSTRUCTOR')})
  }
  return output.sort((a,b) => (a.dueAt === null ? 1 : 0)-(b.dueAt===null?1:0) ||
    (a.dueAt === null ? 0 : b.dueAt===null ? -1 : a.dueAt.localeCompare(b.dueAt)) || a.title.localeCompare(b.title)).slice(0,MAX_QUEUE_ROWS)
}

/** API results are authorized on the server; never trust user-supplied offering IDs. */
export function projectActivityRows(type, offeringId, list) {
  const scopeId = positive(offeringId)
  if (!scopeId || !['QUIZ','ASSIGNMENT'].includes(type) || !Array.isArray(list) || list.length > MAX_QUEUE_PER_TYPE) {
    throw new Error('Invalid or oversized activity list.')
  }
  return list.map(a => ({
    type, offering_id:scopeId, id:type==='QUIZ'?a.quiz_id:a.assignment_id,
    title:type==='QUIZ'?a.quiz_title:a.assignment_title,
    due_at:type==='QUIZ'?a.close_at:a.due_date,
    is_practice:a.is_practice,
  }))
}
