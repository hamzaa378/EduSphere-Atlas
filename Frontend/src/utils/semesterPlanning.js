/** Read-only term planning calculations. Server owns all authorized records. */
export const termKey = value => Number.isSafeInteger(Number(value)) && Number(value) > 0 ? Number(value) : null
export const enrollPct = row => {
  const cap = Number(row?.capacity)
  if (!Number.isFinite(cap) || cap <= 0) return null
  return Math.round(100 * Number(row.enrolled_count || 0) / cap)
}
export function filteredOfferings(rows, termId, search = '', issues = false, findings = []) {
  const id = termKey(termId)
  if (!id) return []
  const q = String(search || '').trim().toLowerCase()
  const flagged = new Set(findings.flatMap(x => x.offering_ids || []).map(Number))
  return (Array.isArray(rows) ? rows : []).filter(r => Number(r.semester_id) === id && (!issues || flagged.has(Number(r.offering_id))) &&
    (!q || [r.course_code, r.course_name, r.section_code, r.offering_status, ...(r.instructor_names || [])].some(v => String(v || '').toLowerCase().includes(q))))
}
export function localRollover(rows, sourceId, targetId, terms = []) {
  const source = termKey(sourceId), target = termKey(targetId)
  if (!source || !target || source === target || !terms.some(t => Number(t.semester_id) === source) || !terms.some(t => Number(t.semester_id) === target)) return []
  const offered = (Array.isArray(rows) ? rows : [])
  const targetRows = offered.filter(o => Number(o.semester_id) === target)
  return offered.filter(o => Number(o.semester_id) === source && String(o.offering_status).toUpperCase() !== 'CANCELLED')
    .sort((a,b) => String(a.course_code).localeCompare(String(b.course_code)) || String(a.section_code).localeCompare(String(b.section_code)))
    .map(o => {
      const matches = targetRows.filter(t => Number(t.course_id) === Number(o.course_id) && String(t.section_code).toUpperCase() === String(o.section_code).toUpperCase())
      return {source_offering_id:o.offering_id, course_id:o.course_id, course_code:o.course_code,
        course_name:o.course_name, section_code:o.section_code, slot_day:o.slot_day || '',
        start_time:o.start_time || '', end_time:o.end_time || '', capacity:o.capacity,
        target_semester_id:target, instructor_ids_for_review:[...(o.instructor_ids || [])],
        matching_target_ids:matches.map(t=>t.offering_id),
        review_status:matches.length ? 'ALREADY_PRESENT' : !o.slot_day || !o.start_time || !o.end_time ? 'NEEDS_SCHEDULE' : 'REVIEW'}
    })
}
// CSV-cell hardening prevents Excel/Sheets formula injection from course metadata.
export function safeCsvCell(value) {
  let s = String(value ?? '').replace(/\r\n?/g, ' ').replace(/\n/g, ' ')
  if (/^[\s\u0000-\u001f]*[=+@-]/.test(s)) s = "'" + s
  return `"${s.replace(/"/g,'""')}"`
}
export function planCsv(rows) {
  const cols = ['course_code','course_name','section_code','slot_day','start_time','end_time','capacity','target_semester_id','review_status','source_offering_id','matching_target_ids','instructor_ids_for_review']
  return '\uFEFF' + cols.map(safeCsvCell).join(',') + '\r\n' + rows.map(r => cols.map(k => safeCsvCell(Array.isArray(r[k]) ? r[k].join(';') : r[k])).join(',')).join('\r\n') + '\r\n'
}

// Advisory single-slot preview only; does not persist a schedule.
export function previewSlot(rows, offeringId, day, start, end) {
  const days=['MONDAY','TUESDAY','WEDNESDAY','THURSDAY','FRIDAY','SATURDAY','SUNDAY']
  const valid=(d,s,e)=>days.includes(d)&&/^(?:[01]\d|2[0-3]):[0-5]\d$/.test(s)&&/^(?:[01]\d|2[0-3]):[0-5]\d$/.test(e)&&s<e
  const active=r=>['OPEN','PLANNED'].includes(r.offering_status)
  const target=rows.find(r=>Number(r.offering_id)===termKey(offeringId))
  if(!target||!active(target)||!valid(day,start,end))return null
  const clashes=[],unknown=[]
  for(const r of rows){
    if(r===target||!active(r)||Number(r.semester_id)!==Number(target.semester_id))continue
    const shared=(r.instructor_ids||[]).some(id=>(target.instructor_ids||[]).some(t=>Number(t)===Number(id)))
    const section=Number(r.course_id)===Number(target.course_id)&&String(r.section_code).toUpperCase()===String(target.section_code).toUpperCase()
    if(!shared&&!section)continue
    if(!valid(r.slot_day,r.start_time,r.end_time)){unknown.push(r.offering_id);continue}
    if(r.slot_day===day&&start<r.end_time&&r.start_time<end)clashes.push({offering_id:r.offering_id,kind:shared?'INSTRUCTOR_CLASH':'SECTION_CLASH'})
  }
  return {clashes,unknown,has_instructor:!!target.instructor_ids?.length}
}
