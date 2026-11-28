// A retry key is retained until acknowledgement or the draft content changes.
// Never store code or file bytes in local/session storage.
export function newSubmissionRequestKey(cryptoApi=globalThis.crypto){
  if(!cryptoApi || typeof cryptoApi.getRandomValues!=='function')throw new Error('Secure random generator unavailable. Submit from localhost or HTTPS.')
  const bytes=new Uint8Array(24);cryptoApi.getRandomValues(bytes)
  return Array.from(bytes,x=>x.toString(16).padStart(2,'0')).join('')
}
export function submissionIdentity(assignmentId,payload){
  const assignment=Number(assignmentId)
  if(!Number.isSafeInteger(assignment)||assignment<=0)throw new Error('Choose a valid assignment.')
  if(payload instanceof FormData){
    const file=payload.get('file')
    return `${assignment}|FILE|${file?.name||''}|${file?.size||0}|${file?.lastModified||0}`
  }
  return `${assignment}|${JSON.stringify(payload)}`
}
export function retryKeyFor(state,identity,cryptoApi=globalThis.crypto){
  if(state.identity!==identity){state.identity=identity;state.key=newSubmissionRequestKey(cryptoApi)}
  return state.key
}

// Phase37: persist ONLY an opaque request key and salted payload fingerprint.
// Does not persist student answers, source code, file bytes, or auth tokens.
// A missing/blocked storage API falls back to the active-page retry behavior.
const RETRY_PREFIX='edusphere:v37:request:'
const RETRY_TTL_MS=7*24*60*60*1000
function retryStorageKey(username,assignment){
  // Store only a bound, nonempty account namespace. Never expose DB IDs in UI.
  if(typeof username!=='string'||!username.trim()||username.length>200)throw new Error('Sign in before submitting.')
  if(!Number.isSafeInteger(Number(assignment))||Number(assignment)<1)throw new Error('Choose a valid assignment.')
  return RETRY_PREFIX+encodeURIComponent(username.trim())+':'+Number(assignment)
}
async function fingerprint(value,cryptoApi,salt){
  if(typeof cryptoApi?.subtle?.digest!=='function')return null
  const result=await cryptoApi.subtle.digest('SHA-256',new TextEncoder().encode(salt+'|'+value))
  return Array.from(new Uint8Array(result),x=>x.toString(16).padStart(2,'0')).join('')
}
export async function durableRetryKey(state,identity,username,assignment,{
  storage=undefined,cryptoApi=globalThis.crypto,now=Date.now()
}={}){
  const volatile=retryKeyFor(state,username+'|'+identity,cryptoApi)
  if(!cryptoApi?.subtle?.digest)return volatile
  try{
    // Browsers can throw merely by accessing the localStorage property.
    const store=storage===undefined?globalThis.localStorage:storage
    if(!store)return volatile
    const key=retryStorageKey(username,assignment)
    const raw=store.getItem(key)
    if(raw){
      const saved=JSON.parse(raw)
      if(saved?.v===1 && typeof saved.key==='string' && /^[a-f0-9]{48}$/.test(saved.key) &&
         typeof saved.digest==='string' && Number.isFinite(saved.at) &&
         saved.at<=now && now-saved.at<=RETRY_TTL_MS){
        const savedDigest=await fingerprint(identity,cryptoApi,saved.key)
        if(savedDigest===saved.digest){
          state.identity=username+'|'+identity;state.key=saved.key
          return saved.key
        }
      }
    }
    const digest=await fingerprint(identity,cryptoApi,volatile)
    if(digest)store.setItem(key,JSON.stringify({v:1,digest,key:volatile,at:now}))
  }catch{/* storage or digest unavailable; use the existing in-page request key */}
  return state.key
}
export function forgetDurableRetry(username,assignment,{storage=undefined}={}){
  try{
    const store=storage===undefined?globalThis.localStorage:storage
    store?.removeItem(retryStorageKey(username,assignment))
  }catch{}
}
