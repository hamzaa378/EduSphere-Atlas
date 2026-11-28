import test from 'node:test'
import assert from 'node:assert/strict'
import {createHash} from 'node:crypto'
import {durableRetryKey,forgetDurableRetry} from './phase36Submission.js'
function storage(){const map=new Map();return {getItem:k=>map.get(k)||null,setItem:(k,v)=>map.set(k,v),removeItem:k=>map.delete(k),entries:()=>[...map]}}
let serial=0
const cryptoApi={
 getRandomValues(bytes){bytes.fill(++serial%255);return bytes},
 subtle:{async digest(alg,text){assert.equal(alg,'SHA-256');return createHash('sha256').update(text).digest()}}
}
test('same account assignment and text across reload retains the original key without saving content',async()=>{
 const db=storage(), state={identity:null,key:null}
 const one=await durableRetryKey(state,'13|source-private-123','studentA',13,{storage:db,cryptoApi,now:100})
 const two=await durableRetryKey({identity:null,key:null},'13|source-private-123','studentA',13,{storage:db,cryptoApi,now:200})
 assert.equal(one,two)
 assert.equal(db.entries().length,1)
 assert.doesNotMatch(JSON.stringify(db.entries()),/source-private-123/)
})
test('different content, user, or assignment does not reuse a key',async()=>{
 const db=storage()
 const get=(identity,user,id)=>durableRetryKey({identity:null,key:null},identity,user,id,{storage:db,cryptoApi,now:100})
 const first=await get('13|A','a',13)
 assert.notEqual(await get('13|B','a',13),first)
 assert.notEqual(await get('13|B','b',13),await get('13|B','a',13))
 assert.notEqual(await get('14|B','a',14),await get('13|B','a',13))
})
test('expired receipt rotates and acknowledged receipt is removed',async()=>{
 const db=storage(),options={storage:db,cryptoApi}
 const one=await durableRetryKey({identity:null,key:null},'13|A','a',13,{...options,now:100})
 const next=await durableRetryKey({identity:null,key:null},'13|A','a',13,{...options,now:9*24*60*60*1000})
 assert.notEqual(one,next)
 forgetDurableRetry('a',13,{storage:db})
 assert.equal(db.entries().length,0)
})
test('storage blocked falls back to volatile in-page key',async()=>{
 const db={getItem(){throw Error('disabled')},setItem(){throw Error('disabled')}}
 const state={identity:null,key:null}
 const one=await durableRetryKey(state,'13|C','c',13,{storage:db,cryptoApi,now:100})
 const two=await durableRetryKey(state,'13|C','c',13,{storage:db,cryptoApi,now:200})
 assert.equal(one,two)
})
