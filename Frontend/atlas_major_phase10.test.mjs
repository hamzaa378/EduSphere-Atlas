import test from 'node:test'
import assert from 'node:assert/strict'
import { readFileSync } from 'node:fs'
const root=new URL('./',import.meta.url)
const source=path=>readFileSync(new URL(path,root),'utf8')

test('instructor choice-variant UI supports single, multi and true-false',()=>{
 const ui=source('src/views/instructor/QuestionBankView.vue')
 assert.match(ui,/MCQ_SINGLE','MCQ_MULTI','TRUE_FALSE/)
 assert.match(ui,/ARITHMETIC_MULTI/)
 assert.match(ui,/ARITHMETIC_TRUE_FALSE/)
 assert.match(ui,/correct_option_ids/)
})
test('course topic trajectory gets scoped authenticated response',()=>{
 const api=source('src/services/api.js')
 assert.match(api,/topicTrajectory:.*offerings\/\$\{encodeURIComponent\(offeringId\)\}\/topic-trajectory/)
 const student=source('src/components/StudioTopicTrajectory.vue')
 assert.match(student,/api\.insights\.topicTrajectory\(c\.offering,controller\.signal\)/)
 assert.match(student,/released, closed practice quizzes/)
})
test('instructor topic progression warns about small cohorts',()=>{
 const ui=source('src/components/workspace/WorkspaceInsightsTab.vue')
 assert.match(ui,/Small cohort hidden/)
 assert.match(ui,/api.insights.topicTrajectory/)
})
test('email notifications require explicit student opt-in',()=>{
 const ui=source('src/components/StudioReminderSettings.vue')
 assert.match(ui,/type="checkbox" v-model="enabled"/)
 assert.match(ui,/updateReminderPreferences\(enabled.value\)/)
 assert.match(ui,/administrator must enable the daily email service/)
})
test('Phase 10 keeps production secrets out of source',()=>{
 const sample=source('../Backend/.env.example')
 assert.match(sample,/EMAIL_BACKEND=django\.core\.mail\.backends\.console\.EmailBackend/)
 assert.match(sample,/QUIZ_JUDGE_IMAGE=edusphere-quiz-judge:atlas-preview3/)
 assert.match(sample,/ODBC_PASSWORD=REPLACE_WITH_APP_USER_PASSWORD/)
})
test('Fresh install provides separate read-only Oracle verification',()=>{
 const sql=source('../Database/verify.sql')
 assert.match(sql,/ATLAS_DATABASE_VERIFIED/)
 assert.doesNotMatch(sql,/^\s*(CREATE|DROP|ALTER|INSERT|UPDATE|DELETE)\s/m)
})
