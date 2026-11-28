import {safeReadinessCsvCell} from './phase35Readiness.js'
export const portfolioColumns=[['offering_count','Offerings'],['open_offerings','Open'],['enrolled','Enrolled'],['completed','Completed'],['open_occupied','Open occupied'],['open_capacity','Open capacity'],['open_over_capacity','Open over capacity'],['published','Published grades'],['unpublished_records','Without published grade'],['publication_pct','Grade coverage (%)'],['legacy_waitlisted','Legacy waitlist records']]
export function filterPortfolio(report,group,query=''){
  const key=group==='program'?'programs':'departments'
  const q=String(query).trim().toLowerCase()
  return (Array.isArray(report?.[key])?report[key]:[]).filter(r=>`${r.department_name??''} ${r.program_name??''}`.toLowerCase().includes(q))
}
export function portfolioCsv(report,group,rows){
  if(!report?.read_only||!Array.isArray(rows)||rows.length>500)throw new Error('Invalid portfolio export')
  const cells=[['semester_id','department','program',...portfolioColumns.map(([k])=>k)],...rows.map(r=>[report.semester_id,r.department_name,group==='program'?r.program_name:'',...portfolioColumns.map(([k])=>r[k]??'')])]
  return '\uFEFF'+cells.map(row=>row.map(safeReadinessCsvCell).join(',')).join('\r\n')+'\r\n'
}
// The readiness counter counts missing slots and collision pairs, not unique offerings.
export function operationalFindings(snapshot){
  if(!snapshot?.read_only||!Array.isArray(snapshot.offerings)||!Array.isArray(snapshot.findings)||snapshot.offerings.length>1200||snapshot.findings.length>250)return null
  const map=new Map(snapshot.offerings.map(o=>[Number(o.offering_id),o]))
  if(map.size!==snapshot.offerings.length||[...map.keys()].some(id=>!Number.isSafeInteger(id)||id<1))return null
  const out=[]
  for(const f of snapshot.findings){
    if(!['INCOMPLETE_SLOT','INSTRUCTOR_CLASH','SECTION_CLASH','NO_INSTRUCTOR','OVER_CAPACITY'].includes(f?.kind)||!Array.isArray(f.offering_ids)||!f.offering_ids.length||f.offering_ids.some(id=>!map.has(Number(id))))return null
    out.push({kind:f.kind,detail:String(f.detail??'').slice(0,500),offerings:f.offering_ids.map(id=>{const o=map.get(Number(id));return {id:Number(id),course:String(o.course_code??''),section:String(o.section_code??''),semester_id:Number(o.semester_id),status:String(o.offering_status??'')}})})
  }
  return out
}
