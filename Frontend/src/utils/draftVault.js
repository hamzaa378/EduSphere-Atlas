// Local convenience drafts only. Never an Oracle submission or an official grade.
// Storage is scoped by authenticated user + role and bounded to prevent quota abuse.
const PREFIX = 'edusphere:draft:v1:'
const MAX_BYTES = 280000
const MAX_AGE_MS = 30 * 24 * 60 * 60 * 1000
const safeName = name => String(name || '').trim().toLowerCase().replace(/[^a-z0-9_.-]/g, '_').slice(0, 100)
const positiveId = value => Number.isSafeInteger(Number(value)) && Number(value) > 0 ? String(Number(value)) : null

export function draftKey({ username, role, kind, offeringId, assignmentId }) {
  if (!username || !['STUDENT', 'INSTRUCTOR', 'ADMIN'].includes(String(role))) return null
  const owner = safeName(username)
  if (!owner) return null
  if (kind === 'studio') return `${PREFIX}${owner}:${role}:studio`
  if (kind !== 'assignment') return null
  const offering = positiveId(offeringId), assignment = positiveId(assignmentId)
  return offering && assignment ? `${PREFIX}${owner}:${role}:assignment:${offering}:${assignment}` : null
}
function stores() {
  const result = []
  for (const name of ['sessionStorage', 'localStorage']) {
    try { const storage = globalThis[name]; if (storage) result.push({storage, mode:name==='localStorage'?'device':'session'}) } catch {}
  }
  return result
}
function readOne(storage, key, now = Date.now()) {
  try {
    const raw = storage.getItem(key)
    if (!raw || raw.length > MAX_BYTES) return null
    const entry = JSON.parse(raw)
    if (entry && typeof entry.savedAt === 'number' && now - entry.savedAt > MAX_AGE_MS) { storage.removeItem(key); return null }
    if (!entry || entry.version !== 1 || typeof entry.savedAt !== 'number' || !Number.isFinite(entry.savedAt) ||
        entry.savedAt > now + 60000 || now - entry.savedAt > MAX_AGE_MS ||
        !entry.data || typeof entry.data !== 'object' || Array.isArray(entry.data) ||
        typeof entry.label !== 'string') return null
    return entry
  } catch { return null }
}
export function readDraft(key) {
  if (!key || !key.startsWith(PREFIX)) return null
  let newest = null
  for (const {storage,mode} of stores()) {
    const entry = readOne(storage,key)
    if (entry && (!newest || entry.savedAt > newest.savedAt || (entry.savedAt === newest.savedAt && mode === 'device'))) newest = {...entry, mode}
  }
  return newest
}
export function saveDraft(key, data, {device = false, label = ''} = {}) {
  if (!key || !key.startsWith(PREFIX) || !data || typeof data !== 'object' || Array.isArray(data)) return {ok:false,reason:'Invalid draft.'}
  const entry = {version:1,savedAt:Date.now(),label:String(label).slice(0,120),data}
  let encoded
  try { encoded = JSON.stringify(entry) } catch { return {ok:false,reason:'Draft cannot be encoded.'} }
  if (encoded.length > MAX_BYTES) return {ok:false,reason:'Draft exceeds the browser save limit (280 KB). Export your files instead.'}
  const mode = device?'device':'session'
  const target = stores().find(item=>item.mode===mode)
  if (!target) return {ok:false,reason:'Browser storage is unavailable.'}
  try {
    target.storage.setItem(key, encoded)
    // Switching from device to session mode must not leave a stale persistent copy.
    for(const other of stores())if(other.mode!==mode){try{other.storage.removeItem(key)}catch{}}
    return {ok:true,mode,savedAt:entry.savedAt}
  }
  catch { return {ok:false,reason:'Browser storage is full or disabled. Export your source files.'} }
}
export function deleteDraft(key) {
  if (!key || !key.startsWith(PREFIX)) return false
  let removed = false
  for (const {storage} of stores()) {
    try { if (storage.getItem(key) !== null) {storage.removeItem(key);removed=true} } catch {}
  }
  return removed
}
export function listDrafts({username,role}) {
  const keyStart = draftKey({username,role,kind:'studio'})?.replace(/studio$/, '')
  if (!keyStart) return []
  const all = new Map()
  for (const {storage,mode} of stores()) {
    try {
      for (let i=0;i<storage.length;i++) {
        const key = storage.key(i)
        if (!key?.startsWith(keyStart)) continue
        const entry = readOne(storage,key)
        if (!entry) continue
        const details = key.slice(keyStart.length).split(':')
        if (!(details.length===1&&details[0]==='studio') &&
            !(details.length===3&&details[0]==='assignment'&&positiveId(details[1])&&positiveId(details[2]))) continue
        const previous = all.get(key)
        if (!previous || entry.savedAt > previous.savedAt) all.set(key,{
          key, label:entry.label || (details[0]==='studio'?'Code Studio':'Assignment draft'),
          kind:details[0],offeringId:details[1]||null,assignmentId:details[2]||null,
          savedAt:entry.savedAt,mode,
        })
      }
    } catch {}
  }
  return [...all.values()].sort((a,b)=>b.savedAt-a.savedAt).slice(0,150)
}
