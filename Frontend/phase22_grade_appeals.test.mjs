import test from 'node:test'
import assert from 'node:assert/strict'
import fs from 'node:fs'
import {canRequestGradeReview,canCloseAppeal,isReasonedReview} from './src/utils/gradeAppealRules.js'
const read=p=>fs.readFileSync(p,'utf8')
test('only released and visible grades present grade-review control',()=>{
  const valid={attempt_id:51,marks_visible:true,grading_status:'RELEASED'}
  assert.equal(canRequestGradeReview(valid),true)
  assert.equal(canRequestGradeReview({...valid,marks_visible:false}),false)
  assert.equal(canRequestGradeReview({...valid,grading_status:'REVIEWED'}),false)
  assert.equal(canRequestGradeReview(valid,new Set([51])),false)
  assert.equal(canRequestGradeReview({attempt_id:'bad',marks_visible:true,grading_status:'RELEASED'}),false)
})
test('finalized appeals are no longer editable',()=>{
  for(const s of ['OPEN','IN_REVIEW'])assert.equal(canCloseAppeal(s),true)
  for(const s of ['UPHELD','REJECTED','WITHDRAWN'])assert.equal(canCloseAppeal(s),false)
})
test('final review decisions require substantive reasons',()=>{
  assert.equal(isReasonedReview('Reasonably substantiated grading concerns.','UPHELD'),true)
  assert.equal(isReasonedReview('tiny','REJECTED'),false)
  assert.equal(isReasonedReview('', 'IN_REVIEW'),true)
  assert.equal(isReasonedReview('Valid review note', 'FORCED'),false)
  assert.equal(isReasonedReview('x'.repeat(2001),'UPHELD'),false)
})
test('student screen offers grade review without revealing answer keys',()=>{
  const file=read('src/views/student/StudentQuizAttemptsView.vue')
  assert.match(file,/api\.gradeAppeals\.submit/)
  assert.match(file,/My grade review requests/)
  assert.doesNotMatch(file,/correct_answer|hidden_test_case/i)
})
test('instructor review and email opt-in are explicit controls',()=>{
  assert.match(read('src/views/instructor/QuizGradingView.vue'),/api\.gradeAppeals\.decide/)
  assert.match(read('src/views/NotificationInboxView.vue'),/emailEnabled/)
  assert.match(read('src/views/NotificationInboxView.vue'),/api\.learning\.savePreferences/)
})
test('keyboard skip link and reduced motion are present',()=>{
  assert.match(read('src/components/AppShell.vue'),/atlas-skip-link/)
  assert.match(read('src/styles/main.css'),/prefers-reduced-motion/)
})
