import test from 'node:test'
import assert from 'node:assert/strict'
import fs from 'node:fs'
import { buildAttachmentPlan } from './src/utils/quizAuthoringPlan.js'
test('mixed marks preserve queue order and exact cent total',()=>{
  assert.deepEqual(buildAttachmentPlan([7,2],3,2,true,{7:'1.25',2:2.51}),{payload:{items:[{question_id:7,question_marks:1.25},{question_id:2,question_marks:2.51}],start_order:3},total:3.76})
})
test('uniform payload is backwards compatible',()=>assert.deepEqual(buildAttachmentPlan([1,2],1,3,false,{}),{payload:{question_ids:[1,2],start_order:1,question_marks:3},total:6}))
test('individual defaults to uniform value',()=>assert.equal(buildAttachmentPlan([1,2],1,2,true,{1:3}).total,5))
test('invalid marks and precision are rejected',()=>{for(const m of ['',null,0,-1,NaN,Infinity,0.001,1001])assert.throws(()=>buildAttachmentPlan([1],1,m,false))})
test('duplicate questions and schema order overflow are rejected',()=>{assert.throws(()=>buildAttachmentPlan([1,'1'],1,2,false));assert.throws(()=>buildAttachmentPlan([1,2],99999,2,false));assert.throws(()=>buildAttachmentPlan([],1,2,false))})
test('layout uses dedicated endpoint and auth generation checks',()=>{const source=fs.readFileSync('src/components/workspace/QuizAuthoringLayout.vue','utf8');assert.match(source,/api\.quizzes\.authoringLayout/);assert.match(source,/epoch===getAuthEpoch\(\)/);assert.doesNotMatch(source,/v-html|startAttempt|submitAttempt/)})
test('question bank snapshots plan and explains copied answer risk',()=>{const source=fs.readFileSync('src/views/instructor/QuestionBankView.vue','utf8');assert.match(source,/JSON\.stringify\(plannedBatch\.value\?\.payload\)===signature/);assert.match(source,/duplicateStaticQuestion/);assert.match(source,/Changing wording may invalidate/)})
