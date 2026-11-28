import test from 'node:test'
import assert from 'node:assert/strict'
import {readFileSync} from 'node:fs'
const src=(path)=>readFileSync(new URL(path,import.meta.url),'utf8')
const quizView=src('./src/views/instructor/QuestionBankView.vue')
const courseView=src('./src/views/instructor/AcademicSuiteView.vue')
const api=src('./src/services/api.js')
const submission=src('./src/components/workspace/WorkspaceAssignmentsTab.vue')
test('official quiz activation requires preview, teacher confirmation and explicit endpoint',()=>{
 assert.match(quizView,/inspectOfficialPool/)
 assert.match(quizView,/officialPreview\.value\?\.eligible/)
 assert.match(quizView,/officialReviewed\.value/)
 assert.match(quizView,/window\.confirm/)
 assert.match(api,/quizzes\/\$\{encodeURIComponent\(id\)\}\/official-pool\//)
})
test('course draft reuse options participate in exact preview confirmation',()=>{
 assert.match(courseView,/includeAssessmentDrafts=ref\(true\)/)
 assert.match(courseView,/reusePreviewKey\.value!==`.*includeAssessmentDrafts\.value/)
 assert.match(api,/include_assessment_drafts/)
 assert.match(courseView,/never live quizzes/)
})
test('file uploads remain volatile while text and code use durable keys',()=>{
 assert.match(submission,/payload instanceof FormData\s*\?retryKeyFor\(retryRequest,identity\)/)
 assert.match(submission,/:await durableRetryKey\(/)
 assert.match(submission,/forgetDurableRetry/)
 assert.doesNotMatch(submission,/localStorage\.setItem\(.*submission_text/)
})
