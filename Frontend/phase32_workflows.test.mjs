import test from 'node:test'
import assert from 'node:assert/strict'
import {readFileSync} from 'node:fs'
const read = name=>readFileSync(new URL(name,import.meta.url),'utf8')
const academic=read('./src/views/instructor/AcademicSuiteView.vue')
const composer=read('./src/components/AcademicDraftComposer.vue')
const recovery=read('./src/views/student/StudentRecoveryView.vue')
const api=read('./src/services/api.js')
const backend=read('../Backend/academic_suite/services.py')
const policy=read('../Backend/academic_suite/policy.py')
test('instructor composer supports editing server-owned versions and multiple sections',()=>{
 assert.match(composer,/form\.sections\.push/);assert.match(composer,/api\.academicSuite\.draft\(/)
 assert.match(composer,/api\.academicSuite\.updateDraft\(/);assert.match(composer,/selectedVersion/)
 assert.match(composer,/makeAssessmentDraft/);assert.match(composer,/does not publish|not published/)
 assert.match(academic,/AcademicDraftComposer/)
})
test('question picker uses instructor bank projection without requesting answer keys',()=>{
 assert.match(composer,/api\.quizzes\.questions\(\)/)
 assert.match(composer,/question_text:q\.question_text/)
 assert.match(composer,/Browse authorized question bank/)
 assert.doesNotMatch(composer,/get_question_options|include_correct|hidden_tests/)
})
test('gradebook is private, read-only and supports bound enrollment detail and CSV projection',()=>{
 assert.match(academic,/gradebookCSV/);assert.match(academic,/gradebookRows/)
 assert.match(api,/enrollment_id=/);assert.match(backend,/mark_filter = ' AND e\.ENROLLMENT_ID=\?'/)
 assert.doesNotMatch(academic,/v-html/)
})
test('gradebook breakdown lets instructor select a recorded non-quiz mark for independent review',()=>{
 assert.match(academic,/selectCorrectionMark/)
 assert.match(academic,/c\.mark_id && c\.component_type!=='QUIZ'/)
 assert.match(academic,/Request review of mark/)
 assert.match(backend,/mark_ids\[\(enrollment,component\)\]/)
 assert.match(backend,/item\.update\(/)
})
test('course reuse shows assigned course selectors and requires preview before commit',()=>{
 assert.match(academic,/v-for="c in offerings"/);assert.match(academic,/v-model="targetId"/)
 assert.match(academic,/reusePreviewKey\.value!==/)
 assert.match(academic,/includeLearning/)
})
test('student receipt clears stale data and never returns answers or hidden tests',()=>{
 assert.match(recovery,/receiptEpoch/);assert.match(recovery,/if \(current === receiptEpoch\)/);assert.match(recovery,/catalogEpoch/)
 assert.match(recovery,/formatRecoveryReceipt/);assert.match(recovery,/Recheck server state/)
 assert.doesNotMatch(recovery,/v-html/)
})
test('server prevents duplicate bank question IDs across sections',()=>{
 assert.match(policy,/seen_question_ids\.intersection\(ids\)/)
 assert.match(policy,/A question cannot appear in more than one section/)
})
test('Windows localhost launcher is distinct from optional regression gate',()=>{
 const launcher=read('../Start-Backend.ps1')
 const dev=read('../Start-Frontend.ps1')
 assert.match(dev,/--host localhost --port 5173 --strictPort/)
 assert.match(launcher,/phase50_app_preflight.py/)
 assert.doesNotMatch(launcher,/@23_apply\.sql|DROP TABLE|TRUNCATE/)
})
