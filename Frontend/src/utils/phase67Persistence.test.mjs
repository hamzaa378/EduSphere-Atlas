import {test} from 'node:test'
import assert from 'node:assert/strict'
import {evidenceActions,evidenceBytes,bookmarkFilter} from './phase67Persistence.js'
const active=(items=[],more={})=>({project_status:'ACTIVE',milestone_status:'PENDING',items,max_versions:20,...more})
test('student can submit initial version and requested revision only',()=>{
 assert.equal(evidenceActions(active(),'STUDENT').submit,true)
 assert.equal(evidenceActions(active([{status:'REVISION_REQUIRED'}]),'STUDENT').submit,true)
 for(const status of ['SUBMITTED','ACKNOWLEDGED'])assert.equal(evidenceActions(active([{status}]),'STUDENT').submit,false)
})
test('review requires staff and latest pending evidence',()=>{
 for(const role of ['ADMIN','INSTRUCTOR'])assert.equal(evidenceActions(active([{status:'SUBMITTED'}]),role).review,true)
 assert.equal(evidenceActions(active([{status:'SUBMITTED'}]),'STUDENT').review,false)
 assert.equal(evidenceActions(active([{status:'ACKNOWLEDGED'}]),'ADMIN').review,false)
})
test('closed and missing projects do not offer mutation',()=>{
 for(const r of [null,active([],{project_status:'COMPLETED'}),active([],{milestone_status:'ACCEPTED'})])assert.deepEqual(evidenceActions(r,'STUDENT'),{submit:false,review:false})
})
test('version cap prevents submission',()=>assert.equal(evidenceActions(active(Array(20).fill({status:'REVISION_REQUIRED'})),'STUDENT').submit,false))
test('UTF-8 budget counts bytes rather than JavaScript code units',()=>{assert.equal(evidenceBytes('  hello  '),5);assert.equal(evidenceBytes('é'),2);assert.equal(evidenceBytes('😀'),4)})
test('bookmark filter disabled before capability and after reset',()=>{assert.deepEqual(bookmarkFilter(false,true),{});assert.deepEqual(bookmarkFilter(true,false),{});assert.deepEqual(bookmarkFilter(true,true),{saved_only:'1'})})
