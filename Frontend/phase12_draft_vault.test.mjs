import {test} from 'node:test'
import assert from 'node:assert/strict'
import {draftKey,saveDraft,readDraft,deleteDraft,listDrafts} from './src/utils/draftVault.js'
class MemoryStorage {
  constructor(){this.map=new Map()}
  get length(){return this.map.size}
  key(i){return [...this.map.keys()][i]||null}
  setItem(k,v){this.map.set(k,String(v))}
  getItem(k){return this.map.get(k)??null}
  removeItem(k){this.map.delete(k)}
}
globalThis.sessionStorage=new MemoryStorage()
globalThis.localStorage=new MemoryStorage()
const a=draftKey({username:'student1',role:'STUDENT',kind:'assignment',offeringId:82,assignmentId:48})
const b=draftKey({username:'student2',role:'STUDENT',kind:'assignment',offeringId:82,assignmentId:48})
test('draft IDs are scoped to a user and assignment, never guest',()=>{
  assert.ok(a&&b&&a!==b)
  assert.equal(draftKey({username:'student1',role:'STUDENT',kind:'assignment',offeringId:'../../../',assignmentId:1}),null)
  assert.equal(draftKey({username:'',role:'STUDENT',kind:'studio'}),null)
})
test('drafts save to session, can be restored and deleted without touching another student',()=>{
  assert.equal(saveDraft(a,{code:'print(1)',language:'python'},{label:'Lab 1'}).ok,true)
  assert.equal(readDraft(a).data.code,'print(1)')
  assert.equal(readDraft(b),null)
  assert.equal(listDrafts({username:'student1',role:'STUDENT'}).length,1)
  assert.equal(listDrafts({username:'student2',role:'STUDENT'}).length,0)
  deleteDraft(a)
  assert.equal(readDraft(a),null)
})
test('opt-in device copy and recency are respected',()=>{
  saveDraft(a,{code:'old'})
  saveDraft(a,{code:'saved to device'},{device:true,label:'Saved'})
  assert.equal(readDraft(a).data.code,'saved to device')
  assert.equal(readDraft(a).mode,'device')
  deleteDraft(a)
})
test('rejects unsafe and oversize drafts, expired records and foreign identity',()=>{
  assert.equal(saveDraft(a,{code:'x'.repeat(300000)}).ok,false)
  deleteDraft(a)
  globalThis.localStorage.setItem(a,JSON.stringify({version:1,savedAt:Date.now()-40*86400000,label:'old',data:{code:'hello'}}))
  assert.equal(readDraft(a),null)
  globalThis.localStorage.removeItem(a)
  assert.equal(listDrafts({username:'another',role:'STUDENT'}).length,0)
})
