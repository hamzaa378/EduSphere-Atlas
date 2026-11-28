// UI-only projection. The server remains authoritative for policy/reference validation.
const id = value => {
  const s = String(value)
  if (!/^[1-9][0-9]{0,9}$/.test(s) || Number(s) > 2147483647) throw new Error('Enter a valid positive record ID.')
  return s
}
const decimal = (value, max) => {
  const s = String(value).trim()
  if (!/^\d+(\.\d{1,2})?$/.test(s) || Number(s) <= 0 || Number(s) > max) throw new Error(`Enter a positive value up to ${max}, with at most two decimal places.`)
  return s
}
function unique(rows, key, make) {
  const out = {}
  for (const row of rows) {
    const k = id(row[key]); if (Object.hasOwn(out,k)) throw new Error('Duplicate record ID: '+k)
    out[k] = make(row)
  }
  return out
}
export function policyDraft(raw) {
  return { useDefaults: raw == null, credit: raw?.defaults?.credit_limit ?? '', clash: raw?.defaults?.prevent_clash ?? false,
    duplicate: raw?.defaults?.prevent_duplicate ?? false,
    programs: Object.entries(raw?.program_credit_limits ?? {}).map(([program, credit]) => ({program,credit})),
    courses: Object.entries(raw?.courses ?? {}).map(([course, rules]) => ({course,
      prerequisites: Object.entries(rules.prerequisites ?? {}).map(([course,grade]) => ({course,grade})),
      corequisites: (rules.corequisites ?? []).map(course => ({course:String(course)}))})) }
}
export function policyPayload(draft) {
  if (draft.useDefaults) return null
  if (draft.courses.length > 500 || draft.programs.length > 100) throw new Error('Policy exceeds configured record limits.')
  const defaults={credit_limit:String(draft.credit).trim()===''?null:decimal(draft.credit,200),prevent_duplicate:!!draft.duplicate,prevent_clash:!!draft.clash}
  const courses=unique(draft.courses,'course', row=>{
    if (row.prerequisites.length>30 || row.corequisites.length>30) throw new Error('Maximum 30 prerequisites and co-requisites per course.')
    const prerequisites=unique(row.prerequisites,'course',r=>decimal(r.grade,10))
    const corequisites=Object.keys(unique(row.corequisites,'course',()=>true)).map(Number)
    if (Object.hasOwn(prerequisites,id(row.course)) || corequisites.includes(Number(row.course))) throw new Error('A course cannot require itself.')
    return {prerequisites,corequisites}
  })
  const result={defaults,courses,program_credit_limits:unique(draft.programs,'program',r=>decimal(r.credit,200))}
  if(new TextEncoder().encode(JSON.stringify(result)).length>4000) throw new Error('Policy exceeds the database storage limit (4000 bytes).')
  return result
}
