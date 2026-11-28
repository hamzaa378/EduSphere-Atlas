import test from 'node:test'
import assert from 'node:assert/strict'
import { readFileSync } from 'node:fs'
import { recoveryCatalog, recoveryChoices, findRecoverySelection, recoveryChoiceLabel } from './phase33Recovery.js'
const source = readFileSync(new URL('../views/student/StudentRecoveryView.vue', import.meta.url),'utf8')
const api = readFileSync(new URL('../services/api.js', import.meta.url),'utf8')
const sample = () => recoveryCatalog({
  assignments: [{id:7,title:'Homework A',offering_id:2,course_name:'Algorithms',course_code:'CS101',answer_key:'PRIVATE'}],
  quizzes: [{id:15,quiz_id:3,attempt_no:2,title:'Midterm',course_code:'CS101',course_name:'Algorithms',offering_id:2,submitted:true,final_marks:95}],
})
test('catalog deliberately drops extra sensitive API fields', () => {
  const list = sample()
  assert.equal(list.assignments.length,1)
  assert.equal(list.quizzes.length,1)
  assert.equal(JSON.stringify(list).includes('PRIVATE'),false)
  assert.equal(JSON.stringify(list).includes('final_marks'),false)
})
test('only visible title and course search/filter can change choices',()=>{
  const list=sample()
  assert.equal(recoveryChoices(list,'assignment','2','HOMEWORK').length,1)
  assert.equal(recoveryChoices(list,'assignment','3','HOMEWORK').length,0)
  assert.equal(recoveryChoices(list,'quiz','','mid').length,1)
})
test('selection rejects unknown resources instead of sending arbitrary numeric IDs',()=>{
  const list=sample()
  assert.equal(findRecoverySelection(list,'quiz',999),null)
  assert.equal(findRecoverySelection(list,'assignment','-2'),null)
  assert.equal(findRecoverySelection(list,'quiz',15).quiz_id,3)
})
test('labels show course and activity names, not backend identifiers',()=>{
  assert.equal(recoveryChoiceLabel('assignment',sample().assignments[0]),'CS101 · Homework A')
  assert.match(recoveryChoiceLabel('quiz',sample().quizzes[0]),/Attempt 2 · Submitted/)
})
test('recovery page has no numeric identifier input and uses owner-scoped picker',()=>{
  assert.match(source,/recoveryOptions\(\)/)
  assert.match(source,/findRecoverySelection/)
  assert.doesNotMatch(source,/<input[^>]+type="number"/)
  assert.match(api,/recoveryOptions: \(\)/)
})

test('quiz history links directly to selected server receipt and drafts hide raw IDs',()=>{
 const history=readFileSync(new URL('../views/student/StudentQuizAttemptsView.vue',import.meta.url),'utf8')
 const drafts=readFileSync(new URL('../views/DraftsView.vue',import.meta.url),'utf8')
 assert.match(history,/student\/recovery\?kind=quiz&id=/)
 assert.match(drafts,/Draft or assignment name/)
 assert.doesNotMatch(drafts,/Course offering \{\{entry\.offeringId/)
})
