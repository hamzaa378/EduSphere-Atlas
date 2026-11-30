import test from 'node:test'
import assert from 'node:assert/strict'
import { readFileSync } from 'node:fs'
const src=(p)=>readFileSync(new URL(p,import.meta.url),'utf8')
const assign=src('./src/components/workspace/WorkspaceAssignmentsTab.vue')
const quiz=src('./src/components/workspace/WorkspaceQuizzesTab.vue')
const api=src('./src/services/api.js')
const rubric=src('../Backend/assignments/rubrics.py')
const flow=src('../Backend/assignments/workflows.py')
const qs=src('../Backend/quiz/services.py')
const migration=src('../Database/install.sql').split('-- BEGIN INSTALL SECTION: 13_rubrics_and_quiz_randomization.sql\n')[1].split('-- END INSTALL SECTION: 13_rubrics_and_quiz_randomization.sql')[0]

test('rubric editor and per-criterion grading are present in instructor workspace',()=>{
  assert.match(assign,/async function configureRubric\(/)
  assert.match(assign,/async function gradeWithRubric\(/)
  assert.match(assign,/v-model\.number="row\.rubric_draft\[criterion\.id\]"/)
  assert.match(assign,/Save rubric grade/)
})
test('rubric criteria are visible to enrolled students but answers are not added',()=>{
  assert.match(assign,/studentRubric\.criteria/)
  assert.doesNotMatch(assign,/studentRubric\.answer_key/)
  assert.match(api,/assignments\.rubric|rubric: \(id\)/)
})
test('CSV export, imported reviews and atomic bulk saving exist',()=>{
  assert.match(api,/bulkFeedback:/)
  assert.match(api,/importFeedbackCsv:/)
  assert.match(assign,/Export review CSV/)
  assert.match(assign,/changed matching feedback rows/)
  assert.match(assign,/feedbackChanges\(reviewDisplayRows.value,reviewAssignmentId.value\)/)
  assert.match(flow,/with oracle_transaction\(\):/)
})
test('instructor marks do not bypass rubric and no official grade writes from workflow',()=>{
  assert.match(flow,/Rubric grade stored|rubric_total|RUBRIC_TOTAL/)
  assert.doesNotMatch(flow,/UPDATE\s+STUDENT_MARK/i)
  assert.match(src('../Backend/assignments/services.py'),/Use criterion-level rubric grading/)
})
test('question order is teacher-controlled, seeded per attempt and stable on refresh',()=>{
  assert.match(quiz,/form\.randomize_questions/)
  assert.match(quiz,/toggleRandomization/)
  assert.match(qs,/def _student_question_shuffle/)
  assert.match(qs,/hmac\.new\(/)
  assert.match(qs,/if attempt and quiz\.get\('randomize_questions'\) == 'Y'/)
})
test('randomization blocks configuration changes after attempts have begun',()=>{
  assert.match(qs,/if quiz_has_attempts\(int\(quiz_id\)\)/)
  assert.match(src('../Backend/quiz/repository.py'),/NOT EXISTS \(/)
})
test('migration adds columns, JSON validation and no tables',()=>{
  assert.match(migration,/RUBRIC_CONFIG CLOB/)
  assert.match(migration,/RUBRIC_SCORES CLOB/)
  assert.match(migration,/RANDOMIZE_QUESTIONS CHAR\(1\)/)
  assert.match(migration,/CHECK \(RUBRIC_CONFIG IS JSON\)/)
  assert.doesNotMatch(migration,/CREATE TABLE/i)
})
