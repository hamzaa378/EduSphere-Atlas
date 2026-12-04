import test from 'node:test'
import assert from 'node:assert/strict'
import { readFileSync } from 'node:fs'
const source = readFileSync(new URL('./http.js',import.meta.url),'utf8')
  .replace(/^import .*\n/gm,'').replaceAll('import.meta.env','{}')
const stub = `const trustedApiUrl=(base,path)=>base+path;const normalizeApiError=({status})=>({message:'HTTP '+status});`
const client = await import('data:text/javascript;base64,'+Buffer.from(stub+source).toString('base64'))
const tokens = new Map()
globalThis.sessionStorage = {getItem:k=>tokens.get(k)||null,setItem:(k,v)=>tokens.set(k,v),removeItem:k=>tokens.delete(k)}
const json = (status,data) => ({status,ok:status>=200&&status<300,headers:{get:()=> 'application/json'},json:async()=>data})
const deferred = () => {let resolve;const promise=new Promise(r=>resolve=r);return {promise,resolve}}
const auth = opts => new Headers(opts.headers).get('Authorization')
function start(){client.clearTokens();client.setTokens({access:'old',refresh:'r1'})}

test('late JSON 401 uses existing rotated token, avoiding second refresh',async()=>{
  start();const late=deferred();let rotations=0
  globalThis.fetch=async(url,opts)=>{
    if(url.endsWith('/auth/refresh/')){rotations++;return json(200,{access:'new',refresh:'r2'})}
    if(auth(opts)==='Bearer new')return json(200,{ok:true})
    if(url.endsWith('/late/'))return late.promise
    return json(401,{})
  }
  const second=client.request('/late/');await client.request('/fast/');late.resolve(json(401,{}))
  assert.deepEqual(await second,{ok:true});assert.equal(rotations,1)
})
test('late download 401 also avoids a second refresh',async()=>{
  start();const late=deferred();let rotations=0
  globalThis.fetch=async(url,opts)=>{
    if(url.endsWith('/auth/refresh/')){rotations++;return json(200,{access:'new',refresh:'r2'})}
    if(url.endsWith('/download/'))return auth(opts)==='Bearer new'?{status:200,ok:true,blob:async()=>new Blob(['csv'])}:late.promise
    return auth(opts)==='Bearer new'?json(200,{}):json(401,{})
  }
  const download=client.requestBlob('/download/');await client.request('/fast/');late.resolve({status:401,ok:false})
  assert.equal(await (await download).text(),'csv');assert.equal(rotations,1)
})
test('concurrent unauthorized requests still share a refresh in flight',async()=>{
  start();const rotation=deferred();let rotations=0,started=deferred()
  globalThis.fetch=async(url,opts)=>{
    if(url.endsWith('/auth/refresh/')){rotations++;started.resolve();return rotation.promise}
    return auth(opts)==='Bearer new'?json(200,{ok:true}):json(401,{})
  }
  const a=client.request('/a/');const b=client.request('/b/');await started.promise
  await new Promise(r=>setImmediate(r));rotation.resolve(json(200,{access:'new',refresh:'r2'}))
  await Promise.all([a,b]);assert.equal(rotations,1)
})
test('changed access token alone invalidates an outstanding response',async()=>{
  start();const late=deferred();globalThis.fetch=async()=>late.promise
  const old=client.request('/private/');client.setTokens({access:'different'});late.resolve(json(200,{private:true}))
  await assert.rejects(old,e=>e.kind==='cancelled')
})
test('nondefault GET options are not coalesced',async()=>{
  start();let calls=0;const late=deferred();globalThis.fetch=async()=>{calls++;return late.promise}
  const a=client.request('/same/',{credentials:'omit'});const b=client.request('/same/',{credentials:'include'})
  assert.notEqual(a,b);late.resolve(json(200,{}));await Promise.all([a,b]);assert.equal(calls,2)
})
test('cancelled account cannot reuse another account rotation',async()=>{
  start();const late=deferred();let calls=0;globalThis.fetch=async()=>{calls++;return late.promise}
  const pending=client.request('/old/');client.setTokens({access:'new-account',refresh:'new-refresh'});late.resolve(json(401,{}))
  await assert.rejects(pending,e=>e.kind==='cancelled');assert.equal(calls,1)
})

test('already cancelled read does not dispatch a network call',async()=>{
  start();let calls=0;globalThis.fetch=async()=>{calls++;return json(200,{})}
  const controller=new AbortController();controller.abort()
  await assert.rejects(client.request('/private/',{signal:controller.signal}),e=>e.kind==='cancelled');assert.equal(calls,0)
})
test('cancelled read cannot deliver late success or refresh late unauthorized response',async()=>{
  for(const status of [200,401]){
    start();let calls=0;const late=deferred();globalThis.fetch=async()=>{calls++;return late.promise}
    const controller=new AbortController();const job=client.request('/private/',{signal:controller.signal});controller.abort();late.resolve(json(status,{}))
    await assert.rejects(job,e=>e.kind==='cancelled');assert.equal(calls,1)
  }
})

test('RC3G1 authenticated requests cannot override redirect refusal',async()=>{
  start();globalThis.fetch=async(url,opts)=>{assert.equal(opts.redirect,'error');assert.equal(auth(opts),'Bearer old');return json(200,{ok:true})}
  assert.deepEqual(await client.request('/private/',{redirect:'follow'}),{ok:true})
})
test('RC3G1 refresh and downloads refuse redirects',async()=>{
  start();let rotated=false;globalThis.fetch=async(url,opts)=>{
    assert.equal(opts.redirect,'error')
    if(url.endsWith('/auth/refresh/')){rotated=true;return json(200,{access:'new',refresh:'r2'})}
    if(!rotated)return json(401,{})
    return {ok:true,status:200,blob:async()=>new Blob(['private'])}
  }
  assert.equal(await (await client.requestBlob('/download/')).text(),'private');assert.equal(rotated,true)
})
test('RC3G1 keepalive revocation refuses redirects',async()=>{
  start();let options;globalThis.fetch=async(url,opts)=>{options=opts;return json(204,{})}
  client.revokeCurrentSessionOnExit();assert.equal(options.redirect,'error');assert.equal(options.keepalive,true)
})
