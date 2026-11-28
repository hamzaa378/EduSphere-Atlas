// Read-only instructor planning helpers. No assessment edits or grade writes.
const number = n => Number.isFinite(Number(n)) ? Number(n) : 0
export const asRows = result => Array.isArray(result) ? result : (Array.isArray(result?.results)?result.results:Array.isArray(result?.items)?result.items:[])
export function makeActivityRows(offering, quizRows, assignmentRows) {
  const basic={offering_id:Number(offering.offering_id),course_code:String(offering.course_code||''),section_code:String(offering.section_code||''),course_name:String(offering.course_name||'')}
  return [
    ...asRows(quizRows).map(q=>({...basic,kind:'Quiz',id:Number(q.quiz_id),title:String(q.quiz_title||'Untitled quiz'),deadline:q.close_at||'',open_at:q.open_at||'',practice:q.is_practice==='Y',draw_count:q.question_draw_count??null,max_attempts:q.max_attempts??null,allow_mark_view:q.allow_mark_view||'N'})),
    ...asRows(assignmentRows).map(a=>({...basic,kind:'Assignment',id:Number(a.assignment_id),title:String(a.assignment_title||'Untitled assignment'),deadline:a.due_date||'',open_at:'',practice:a.is_practice==='Y',draw_count:null,max_attempts:null,format:a.web_project_mode==='Y'?'Web project':a.submission_mode||'ANY'})),
  ].filter(x=>Number.isSafeInteger(x.id)&&x.id>0&&Number.isSafeInteger(x.offering_id)&&x.offering_id>0)
}
export function timelineStatus(value, now=Date.now()) {
  const stamp=Date.parse(value)
  if(!value||!Number.isFinite(stamp))return 'No deadline'
  if(stamp<now)return 'Past'
  return stamp-now <= 7*86400000 ? 'Next 7 days' : 'Later'
}
export function csvCell(value) {
  // Spreadsheet formula injection protection in exported instructor reports.
  const raw=String(value??'').replace(/\r?\n/g,' ')
  const neutral=/^[\s\uFEFF\u200B]*[=+@\-]/.test(raw)?"'"+raw:raw
  return '"'+neutral.replace(/"/g,'""')+'"'
}
export function planningCsv(rows) {
  const columns=['Course','Section','Type','Title','Practice','Deadline','Status','Draw count']
  return '\ufeff'+[columns.map(csvCell).join(','),...rows.map(r=>[r.course_code,r.section_code,r.kind,r.title,r.practice?'Yes':'No',r.deadline,r.status,r.draw_count??''].map(csvCell).join(','))].join('\r\n')+'\r\n'
}
export function poolSummary(questions, drawCount) {
  const n=number(drawCount)
  const pool=asRows(questions).filter(q=>q.question_type==='MCQ_SINGLE')
  return {available:pool.length,requested:n,possible:Number.isInteger(n)&&n>0&&pool.length>=n}
}
