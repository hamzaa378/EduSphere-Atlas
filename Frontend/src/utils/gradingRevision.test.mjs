import test from 'node:test'
import assert from 'node:assert/strict'
import {readFileSync} from 'node:fs'
import {validGradingRevision,gradingDraftSignature,gradingQueueSummary} from './gradingRevision.js'
test('only canonical revisions are valid',()=>{
  assert.ok(validGradingRevision('a'.repeat(64)))
  for(const x of [null,0,true,'a'.repeat(63),'A'.repeat(64),'g'.repeat(64)])assert.equal(validGradingRevision(x),false)
})
test('draft signature stable regardless of question key order',()=>{
  const a={marks_awarded:0,feedback:'x',override:false},b={marks_awarded:2,feedback:'y',override:true}
  assert.equal(gradingDraftSignature({final_marks:2,notes:''},{1:a,2:b}),gradingDraftSignature({final_marks:'2',notes:''},{2:b,1:a}))
})
test('draft signature detects feedback, marks, override, and header notes',()=>{
  const f={final_marks:0,notes:''},a={marks_awarded:0,feedback:'x',override:false},sig=gradingDraftSignature(f,{1:a})
  for(const change of [{marks_awarded:1},{feedback:'changed'},{override:true}])assert.notEqual(sig,gradingDraftSignature(f,{1:{...a,...change}}))
  assert.notEqual(sig,gradingDraftSignature({...f,notes:'changed'},{1:a}))
  assert.notEqual(sig,gradingDraftSignature({...f,final_marks:1},{1:a}))
})
test('queue summary distinguishes unreleased reviewed and missing grades',()=>{
  assert.deepEqual(gradingQueueSummary(['NOT_GRADED','REVIEWED','AUTO_GRADED','RELEASED','REVIEWED',null].map(grading_status=>({grading_status}))),{total:6,notGraded:1,autoGraded:1,reviewed:2,released:1,unknown:1})
  assert.equal(gradingQueueSummary([]).total,0)
})
const view=readFileSync(new URL('../views/instructor/QuizGradingView.vue',import.meta.url),'utf8')
const api=readFileSync(new URL('../services/api.js',import.meta.url),'utf8')
test('review and release send the loaded snapshot version',()=>{
  assert.match(view,/expected_revision:revision/);assert.match(view,/releaseGrading\(id,revision\)/);assert.match(api,/expected_revision: expectedRevision/)
})
test('release cannot publish unsaved or conflicted drafts',()=>{
  assert.match(view,/!draftDirty\.value && !conflict\.value/);assert.match(view,/!releaseConfirm\.value\)return/);assert.match(view,/e\.status===409/);assert.match(view,/Reload grading record/)
})
test('grading detail and integrity results are scoped to selected attempt and session',()=>{
  assert.match(view,/c\.epoch===getAuthEpoch\(\)/);assert.match(view,/ticket===selectionGeneration/);assert.match(view,/if\(!selectionCurrent\(c,ticket\)\)return/);assert.match(view,/if\(selectionCurrent\(c,ticket\)\)integrity\.value=result/)
})
