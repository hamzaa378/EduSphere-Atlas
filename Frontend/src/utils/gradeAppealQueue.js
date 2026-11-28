/** Instructor-only local triage of API-authorized grade appeals. */
import { csvCell } from './learningExplorer.js'
export const appealStates = ['ALL','OPEN','IN_REVIEW','UPHELD','REJECTED','WITHDRAWN']
export function filterAppeals(appeals, {state='ALL',query=''}={}) {
  const safeState=appealStates.includes(state)?state:'ALL'
  const q=String(query).trim().toLocaleLowerCase().slice(0,160)
  return (Array.isArray(appeals)?appeals:[]).filter(a => (safeState==='ALL'||a.appeal_status===safeState) &&
    (!q || [a.student_name,a.admission_no,a.attempt_no,a.appeal_id,a.reason].some(v => String(v??'').toLocaleLowerCase().includes(q))))
}
export function appealCounts(appeals) {
  const result={ALL:0,OPEN:0,IN_REVIEW:0,UPHELD:0,REJECTED:0,WITHDRAWN:0}
  for (const a of Array.isArray(appeals)?appeals:[]) {
    result.ALL++
    if (Object.hasOwn(result,a.appeal_status)) result[a.appeal_status]++
  }
  return result
}
export function exportAppealsCsv(appeals) {
  const rows=[['Appeal ID','Student','Admission','Attempt','Status','Reason','Decision note','Submitted','Resolved']]
  for (const a of (Array.isArray(appeals)?appeals:[]).slice(0,200))
    rows.push([a.appeal_id,a.student_name,a.admission_no,a.attempt_no,a.appeal_status,a.reason,a.review_note,a.created_at,a.resolved_at])
  return '\uFEFF'+rows.map(row=>row.map(csvCell).join(',')).join('\r\n')+'\r\n'
}
