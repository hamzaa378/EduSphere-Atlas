// Read-only LMS projections. Never infer grades or overdue status from these counts.
export function offeringKey(value) {
  if (typeof value !== 'number' && typeof value !== 'string') return null
  return /^[1-9]\d*$/.test(String(value)) && Number.isSafeInteger(Number(value)) ? String(value) : null
}
const validCount = v => Number.isSafeInteger(v) && v >= 0
const counts = ['pending', 'submitted', 'reviewed']
export function gradingOverview(data) {
  if (!Array.isArray(data?.offerings) || !Array.isArray(data?.activities) || data.offerings.length > 40 || data.activities.length > 8000) throw Error('Invalid workload response')
  const groups = new Map(), seen = new Set()
  for (const o of data.offerings) {
    const id = offeringKey(o.offering_id)
    if (!id || groups.has(id)) throw Error('Invalid class in workload')
    groups.set(id, {id, code:String(o.course_code??''), section:String(o.section_code??''), pending:0, submitted:0, reviewed:0, activities:0, pendingActivities:0})
  }
  for (const r of data.activities) {
    const id=offeringKey(r?.id), group=groups.get(offeringKey(r?.offering_id)), key=`${r?.kind}:${r?.offering_id}:${id}`
    if (!group || !id || !['QUIZ','ASSIGNMENT'].includes(r.kind) || seen.has(key) || !counts.every(c=>validCount(r[`${c}_count`])) || r.pending_count+r.reviewed_count>r.submitted_count) throw Error('Invalid grading activity')
    seen.add(key)
    for (const c of counts) {group[c]+=r[`${c}_count`]; if(!validCount(group[c])) throw Error('Workload count overflow')}
    group.activities++; if(r.pending_count>0)group.pendingActivities++
  }
  const courses=[...groups.values()].sort((a,b)=>b.pending-a.pending||a.code.localeCompare(b.code)||a.section.localeCompare(b.section)||Number(a.id)-Number(b.id))
  const total=Object.fromEntries(counts.map(c=>[c,courses.reduce((s,r)=>s+r[c],0)]))
  if(!counts.every(c=>validCount(total[c])&&total[c]===data.totals?.[c]))throw Error('Inconsistent workload totals')
  return {courses,total}
}
export function gradingRows(rows,{offering='ALL',kind='ALL',pendingOnly=true,search='',sort='PENDING'}={}) {
  const needle=String(search).trim().toLowerCase()
  return rows.filter(r=>(offering==='ALL'||offeringKey(r.offering_id)===offering)&&(kind==='ALL'||r.kind===kind)&&(!pendingOnly||r.pending_count>0)&&`${r.course_code} ${r.section_code} ${r.title}`.toLowerCase().includes(needle)).sort((a,b)=>{
    const byCourse=String(a.course_code).localeCompare(String(b.course_code))||String(a.section_code).localeCompare(String(b.section_code))
    const byTitle=String(a.title).localeCompare(String(b.title))
    return (sort==='COURSE'?byCourse||byTitle:sort==='TITLE'?byTitle||byCourse:b.pending_count-a.pending_count||byCourse||byTitle)||a.kind.localeCompare(b.kind)||Number(a.id)-Number(b.id)
  })
}
export function pageRows(rows,page=1,size=25){
  if(!Number.isSafeInteger(size)||size<1||size>100)throw Error('Invalid page size')
  const pages=Math.max(1,Math.ceil(rows.length/size)), current=Math.max(1,Math.min(pages,Number.isSafeInteger(page)?page:1))
  return {rows:rows.slice((current-1)*size,current*size),page:current,pages}
}
export function needsAttention(event,now=Date.now()){
  const at=Date.parse(event.at)
  return ['ASSIGNMENT','QUIZ_CLOSE'].includes(event.kind)&&!event.all_day&&['NO_SUBMISSION_RECORDED','STARTED_OR_DRAFT'].includes(event.progress)&&Number.isFinite(at)&&Number.isFinite(now)&&at>=now
}
export function learningProgress(data){
  if(!Array.isArray(data?.courses)||data.courses.length>100)throw Error('Invalid learning progress response')
  const ids=new Set()
  return data.courses.map(c=>{
    const id=offeringKey(c.offering_id), total=c.total_lessons, done=c.completed_lessons
    if(!id||ids.has(id)||!validCount(total)||!validCount(done)||done>total)throw Error('Invalid lesson counts')
    ids.add(id)
    return {...c, offering_id:id, completion_percent:total?Math.round(done/total*100):null, remaining:total-done, status:!total?'NO_LESSONS':done===total?'COMPLETE':done?'IN_PROGRESS':'NOT_STARTED'}
  })
}
