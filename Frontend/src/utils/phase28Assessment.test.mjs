import test from 'node:test'
import assert from 'node:assert/strict'
import {canReleaseReviewedGrade,gradeReleasePrompt,filterStudentAttempts} from './phase28Assessment.js'

test('release requires reviewed valid finite scored marks',()=>{
  assert.equal(canReleaseReviewedGrade({grading_status:'REVIEWED',final_marks:7.5,max_marks:10}),true)
  for(const mark of [null,'',NaN,Infinity,-1,11,7.555]){
    assert.equal(canReleaseReviewedGrade({grading_status:'REVIEWED',final_marks:mark,max_marks:10}),false,`invalid ${mark}`)
  }
  assert.equal(canReleaseReviewedGrade({grading_status:'NOT_GRADED',final_marks:5,max_marks:10}),false)
  assert.equal(canReleaseReviewedGrade({grading_status:'RELEASED',final_marks:5,max_marks:10}),false)
})
test('publication prompt identifies attempt and does not include student personal data',()=>{
  const message=gradeReleasePrompt({attempt_id:18,grading_status:'REVIEWED',final_marks:7,max_marks:10})
  assert.match(message,/attempt #18/)
  assert.match(message,/academic publication/)
  assert.doesNotMatch(message,/answer_key|reference_solution/)
})
test('student filters preserve server visibility and never invent a score',()=>{
  const rows=[
    {course_code:'CS101',quiz_title:'Security',attempt_no:1,marks_visible:false,answer_review_visible:false},
    {course_code:'CS102',quiz_title:'Networks',attempt_no:2,marks_visible:true,answer_review_visible:true},
  ]
  assert.equal(filterStudentAttempts(rows,{visibility:'VISIBLE'}).length,1)
  assert.equal(filterStudentAttempts(rows,{visibility:'HIDDEN'}).length,1)
  assert.equal(filterStudentAttempts(rows,{visibility:'REVIEW_AVAILABLE'}).length,1)
  assert.equal(filterStudentAttempts(rows,{query:'SECURity'}).length,1)
  assert.equal(filterStudentAttempts(rows,{visibility:'UNTRUSTED'}).length,2)
  assert.equal(Object.hasOwn(rows[0],'marks_obtained'),false)
})
