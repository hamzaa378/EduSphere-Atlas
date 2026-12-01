import { csvCell } from './learningExplorer.js'

export const assessmentColumns = {
  assignments: [ ['assignment_id','Assignment ID'],['title','Assignment'],['kind','Scope'],['enrolled','Enrolled'],['submitted','With submission'],['no_submission','Without submission'],['participation_percent','Participation %'] ],
  quizzes: [ ['quiz_id','Quiz ID'],['title','Quiz'],['kind','Scope'],['submitted','Submitted attempts'],['scored','Recorded scores'],['awaiting_score','Without score'],['mean_percent','Mean %'],['bands','Score bands'],['suppressed','Score statistics hidden'] ],
  questions: [ ['quiz_id','Quiz ID'],['title','Quiz'],['kind','Scope'],['question_id','Question ID'],['question_type','Format'],['responses','Scored responses'],['mean_percent','Mean %'],['full_credit_percent','Full credit %'],['suppressed','Score statistics hidden'] ],
}
export function analyticsCsv(report, section, rows, filters=null) {
  if (!Object.hasOwn(assessmentColumns,section)) throw new Error('Unknown report section.')
  const columns=assessmentColumns[section]
  const values=rows.map(row=>columns.map(([key])=>{
    if (row.suppressed && ['mean_percent','bands','full_credit_percent'].includes(key)) return ''
    const v=row[key]
    return Array.isArray(v)?v.join(' / '):v
  }))
  return '\uFEFF'+[
    ['Offering',report.offering_id,'Section',section,'Quiz window days',report.window_days,'Truncated',Boolean(report.truncated?.[section])],
    ...(filters ? [['Scope',filters.kind,'Follow-up filter',filters.followup]] : []),
    ['Definition',report.note,'Bands','0–<25 / 25–<50 / 50–<75 / 75–100'],
    columns.map(([,label])=>label),...values
  ].map(row=>row.map(csvCell).join(',')).join('\r\n')+'\r\n'
}
export function analyticsRows(report, section, kind) {
  const rows=Object.hasOwn(assessmentColumns,section)?report?.[section]||[]:[]
  return kind==='ALL'?rows:rows.filter(row=>row.kind===kind)
}

// Counts refer only to returned records; no inference about absent or overdue work.
export function assessmentFollowupRows(rows, section, filter) {
  if (filter==='ALL') return rows
  if (section==='assignments' && filter==='MISSING_SUBMISSION') return rows.filter(r=>r.enrolled>0 && r.no_submission>0)
  if (section==='quizzes' && filter==='MISSING_SCORE') return rows.filter(r=>r.awaiting_score>0)
  if (section==='questions' && filter==='LOW_OBSERVED_SCORE') return rows.filter(r=>!r.suppressed && typeof r.mean_percent==='number' && Number.isFinite(r.mean_percent) && r.mean_percent>=0 && r.mean_percent<50)
  return []
}
export const assessmentFollowupOptions = { assignments:['MISSING_SUBMISSION','Learners without recorded submission'], quizzes:['MISSING_SCORE','Attempts without recorded score'], questions:['LOW_OBSERVED_SCORE','Observed mean below 50% (not suppressed)'] }
