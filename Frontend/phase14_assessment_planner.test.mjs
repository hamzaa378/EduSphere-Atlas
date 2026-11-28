import test from 'node:test'
import assert from 'node:assert/strict'
import {makeActivityRows, timelineStatus, planningCsv, poolSummary} from './src/utils/assessmentPlanning.js'
test('planning rows distinguish practice and graded without exposing scores',()=>{
 const entries=makeActivityRows({offering_id:82,course_code:'QA',section_code:'A'},
 [{quiz_id:1,quiz_title:'Sample',is_practice:'Y',question_draw_count:2,max_attempts:3}],
 [{assignment_id:2,assignment_title:'Lab',is_practice:'N',submission_mode:'CODE_ONLY'}])
 assert.equal(entries.length,2)
 assert.deepEqual(entries.map(e=>e.practice),[true,false])
 assert.equal(entries[0].draw_count,2)
 assert.equal('student_id' in entries[0],false)
})
test('CSV neutralizes spreadsheet formulas',()=>{
 const text=planningCsv([{course_code:'QA',section_code:'A',kind:'Quiz',title:'=HYPERLINK("bad")',practice:true,deadline:'',status:'No deadline',draw_count:2}])
 assert.ok(text.includes("'=HYPERLINK"))
 assert.ok(!text.includes('"=HYPERLINK'))
})
test('timeline classes and pool summary are deterministic',()=>{
 const now=Date.parse('2026-11-10T00:00:00Z')
 assert.equal(timelineStatus('2026-11-11T00:00:00Z',now),'Next 7 days')
 assert.equal(timelineStatus('',now),'No deadline')
 assert.equal(poolSummary([{question_type:'MCQ_SINGLE'},{question_type:'LONG_TEXT'}],2).possible,false)
})
