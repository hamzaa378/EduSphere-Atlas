import { recordCsvCell } from './phase50Record.js'

export function observedRate(value) {
  if (value === null || value === undefined || value === '' || typeof value === 'boolean') return null
  const n=Number(value)
  return Number.isFinite(n)&&n>=0&&n<=100?n:null
}
export function reviewRows(rows,{query='',mode='all',target=75}={}) {
  const q=String(query).trim().toLowerCase()
  const threshold=observedRate(target)??75
  return rows.filter(row=>{
    const rate=observedRate(row.observed_rate)
    return (!q||[row.student_name,row.admission_no,row.enrollment_id].some(v=>String(v??'').toLowerCase().includes(q)))&&
      (mode==='all'||mode==='missing'&&row.missing>0||mode==='below'&&rate!==null&&rate<threshold||mode==='unknown'&&rate===null)
  }).sort((a,b)=>b.missing-a.missing||a.enrollment_id-b.enrollment_id)
}
export function attendanceReviewCsv(rows) {
  if (!Array.isArray(rows)||rows.length>500) throw new Error('Attendance report exceeds export limit.')
  const fields=['enrollment_id','student_id','student_name','admission_no','expected','recorded','missing','present','absent','late','excused','observed_rate']
  return '\uFEFF'+[fields,...rows.map(r=>fields.map(k=>r[k]))].map(r=>r.map(recordCsvCell).join(',')).join('\r\n')+'\r\n'
}
export function attendanceOverview(courses,target=75) {
  const rates=courses.map(c=>observedRate(c.attendance_percentage))
  const valid=rates.filter(r=>r!==null)
  return {recorded:valid.length,unknown:rates.length-valid.length,below:valid.filter(r=>r<target).length,
    average:valid.length?valid.reduce((sum,r)=>sum+r,0)/valid.length:null}
}
