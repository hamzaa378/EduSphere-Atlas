// Phase 14: instructor-only convenience presets, stored on this browser/device.
// Not an Oracle assessment, not shared across devices and never holds answer keys,
// coding tests, assessment IDs, course IDs, deadlines, student data or credentials.
const PREFIX = 'edusphere:instructor:presets:v1:'
const MAX_PRESETS = 20
const MAX_BYTES = 24000
const kinds = new Set(['quiz', 'assignment'])
const namePattern = /^[\p{L}\p{N} _.,:()\-]{1,65}$/u
const safeOwner = username => encodeURIComponent(String(username || '').trim().toLowerCase()).slice(0, 300)
const key = (username, kind) => username && kinds.has(kind) && safeOwner(username) ? PREFIX + safeOwner(username) + ':' + kind : null
const integer = (n, min, max, fallback) => Number.isInteger(Number(n)) && Number(n) >= min && Number(n) <= max ? Number(n) : fallback
const short = (v, max) => String(v ?? '').slice(0, max)
const flag = value => value === 'N' ? 'N' : 'Y'
function normalizeQuiz(source) {
  return {
    quiz_title: short(source.quiz_title, 180),
    duration_minutes: integer(source.duration_minutes, 1, 600, 30),
    max_attempts: integer(source.max_attempts, 1, 25, 3),
    randomize_questions: source.randomize_questions === 'Y' ? 'Y' : 'N',
    question_draw_count: source.question_draw_count === '' || source.question_draw_count == null ? null : integer(source.question_draw_count, 1, 500, null),
  }
}
function normalizeAssignment(source) {
  return {
    assignment_title: short(source.assignment_title, 180),
    assignment_description: short(source.assignment_description, 4000),
    allow_resubmission: flag(source.allow_resubmission),
    practice_max_marks: Number.isFinite(Number(source.practice_max_marks)) && Number(source.practice_max_marks) > 0 && Number(source.practice_max_marks) <= 999999.99 ? Number(source.practice_max_marks) : 10,
    submission_mode: ['ANY', 'CODE_ONLY', 'WEB_PROJECT'].includes(source.submission_mode) ? source.submission_mode : 'ANY',
  }
}
export function cleanPreset(kind, source) {
  if (!kinds.has(kind) || !source || typeof source !== 'object' || Array.isArray(source)) return null
  // Force practice mode. Official assessment components must be chosen each time.
  return {mode:'PRACTICE', ...(kind === 'quiz' ? normalizeQuiz(source) : normalizeAssignment(source))}
}
export function loadPresets(username, kind) {
  const storageKey = key(username, kind)
  if (!storageKey) return []
  try {
    const raw = localStorage.getItem(storageKey)
    if (!raw || raw.length > MAX_BYTES) return []
    const parsed = JSON.parse(raw)
    if (!Array.isArray(parsed)) return []
    return parsed.slice(0, MAX_PRESETS).filter(x => x && typeof x.name === 'string' && namePattern.test(x.name) && x.value && typeof x.value === 'object')
      .map(x => ({name:x.name, value:cleanPreset(kind,x.value)})).filter(x=>x.value)
  } catch { return [] }
}
export function savePreset(username, kind, name, source) {
  const storageKey = key(username,kind)
  const trimmed = String(name||'').trim()
  if (!storageKey || !namePattern.test(trimmed)) return {ok:false,error:'Use a name of 1–65 letters, numbers or basic punctuation.'}
  const value = cleanPreset(kind,source)
  if (!value) return {ok:false,error:'Invalid template.'}
  try {
    const next = loadPresets(username,kind).filter(x=>x.name.toLowerCase() !== trimmed.toLowerCase())
    next.unshift({name:trimmed,value})
    if (next.length > MAX_PRESETS) next.length = MAX_PRESETS
    const raw=JSON.stringify(next)
    if (raw.length>MAX_BYTES) return {ok:false,error:'Template storage limit reached.'}
    localStorage.setItem(storageKey,raw)
    return {ok:true}
  } catch {return {ok:false,error:'Local storage is unavailable. Try another browser or clear old templates.'}}
}
export function deletePreset(username,kind,name) {
  const storageKey=key(username,kind)
  if (!storageKey) return false
  try {localStorage.setItem(storageKey,JSON.stringify(loadPresets(username,kind).filter(x=>x.name!==name))); return true}
  catch{return false}
}

// Import only practice templates. Validate the entire file before one storage write;
// failed imports cannot leave half of a preset bundle installed.
export function importPresetBundle(username,kind,doc){
  const storageKey=key(username,kind)
  if(!storageKey || !doc || doc.format!=='edusphere-practice-presets-v1' || doc.kind!==kind ||
       !Array.isArray(doc.items) || doc.items.length<1 || doc.items.length>MAX_PRESETS)
    return {ok:false,error:'Invalid practice preset bundle or template type.'}
  const imported=[],seen=new Set()
  for(const item of doc.items){
    const name=typeof item?.name==='string'?item.name.trim():''
    if(!namePattern.test(name) || seen.has(name.toLocaleLowerCase()))
      return {ok:false,error:'Preset names must be valid and unique.'}
    const value=cleanPreset(kind,item.value)
    if(!value)return {ok:false,error:'Invalid preset in bundle.'}
    seen.add(name.toLocaleLowerCase());imported.push({name,value})
  }
  const existing=loadPresets(username,kind).filter(x=>!seen.has(x.name.toLocaleLowerCase()))
  const next=[...imported,...existing].slice(0,MAX_PRESETS)
  const raw=JSON.stringify(next)
  if(raw.length>MAX_BYTES)return {ok:false,error:'Imported preset bundle exceeds local storage limits.'}
  try{localStorage.setItem(storageKey,raw);return {ok:true,imported_count:imported.length}}
  catch{return {ok:false,error:'Browser storage is unavailable.'}}
}
