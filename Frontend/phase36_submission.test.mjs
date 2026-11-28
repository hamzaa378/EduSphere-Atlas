import test from 'node:test'
import assert from 'node:assert/strict'
import {newSubmissionRequestKey,submissionIdentity,retryKeyFor} from './src/utils/phase36Submission.js'
const cryptoApi={getRandomValues(arr){for(let i=0;i<arr.length;i++)arr[i]=i;return arr}}
test('secure key has bounded expected shape and generates from random bytes',()=>{
 const key=newSubmissionRequestKey(cryptoApi)
 assert.match(key,/^[a-f0-9]{48}$/)
 assert.throws(()=>newSubmissionRequestKey({}),/Secure random/)
})
test('same exact draft reuses request key, edits change it',()=>{
 const state={identity:null,key:null}
 const a=submissionIdentity(12,{submission_kind:'TEXT',submission_text:'x'})
 const b=submissionIdentity(12,{submission_kind:'TEXT',submission_text:'y'})
 const k=retryKeyFor(state,a,cryptoApi)
 assert.equal(retryKeyFor(state,a,cryptoApi),k)
 retryKeyFor(state,b,cryptoApi)
 assert.equal(state.identity,b)
 assert.notEqual(a,b)
})
test('invalid assignment never forms an idempotency identity',()=>{
 assert.throws(()=>submissionIdentity('NaN',{}),/valid assignment/)
 assert.throws(()=>submissionIdentity(-1,{}),/valid assignment/)
})
test('file identity uses metadata, not raw file bytes',()=>{
 const data=new FormData()
 data.append('file',new Blob(['hello']), 'answer.txt')
 const id=submissionIdentity(7,data)
 assert.match(id,/7\|FILE\|answer\.txt\|5/)
 assert.doesNotMatch(id,/hello/)
})
