import { csvCell } from './learningExplorer.js'

export const assessmentColumns = {
  assignments: [ ['assignment_id','Assignment ID'],['title','Assignment'],['kind','Scope'],['enrolled','Enrolled'],['submitted','With submission'],['no_submission','Without submission'],['participation_percent','Participation %'] ],
  quizzes: [ ['quiz_id','Quiz ID'],['title','Quiz'],['kind','Scope'],['submitted','Submitted attempts'],['scored','Recorded scores'],['awaiting_score','Without score'],['mean_percent','Mean %'],['bands','Score bands'],['suppressed','Score statistics hidden'] ],
  questions: [ ['quiz_id','Quiz ID'],['title','Quiz'],['kind','Scope'],['question_id','Question ID'],['question_type','Format'],['responses','Scored responses'],['mean_percent','Mean %'],['full_credit_percent','Full credit %'],['suppressed','Score statistics hidden'] ],
}
export function analyticsCsv(report, section, rows) {
  if (!Object.hasOwn(assessmentColumns,section)) throw new Error('Unknown report section.')
  const columns=assessmentColumns[section]
  const values=rows.map(row=>columns.map(([key])=>{
    if (row.suppressed && ['mean_percent','bands','full_credit_percent'].includes(key)) return ''
    const v=row[key]
    return Array.isArray(v)?v.join(' / '):v
  }))
  return '\uFEFF'+[
    ['Offering',report.offering_id,'Section',section,'Quiz window days',report.window_days,'Truncated',Boolean(report.truncated?.[section])],
    ['Definition',report.note,'Bands','0–<25 / 25–<50 / 50–<75 / 75–100'],
    columns.map(([,label])=>label),...values
  ].map(row=>row.map(csvCell).join(',')).join('\r\n')+'\r\n'
}
export function analyticsRows(report, section, kind) {
  const rows=Object.hasOwn(assessmentColumns,section)?report?.[section]||[]:[]
  return kind==='ALL'?rows:rows.filter(row=>row.kind===kind)
}
