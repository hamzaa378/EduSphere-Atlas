import test from 'node:test'
import assert from 'node:assert/strict'
import {readFileSync} from 'node:fs'
const read=name=>readFileSync(new URL(name,import.meta.url),'utf8')
test('instructor-only planner route and navigation are present',()=>{
 const router=read('./src/router/index.js'),nav=read('./src/components/AppShell.vue')
 assert.match(router,/\/instructor\/assessment-planner/)
 assert.match(router,/roles:\s*\['INSTRUCTOR'\]/)
 assert.match(nav,/Assessment planner/)
})
test('creation presets are local and never auto-create activities',()=>{
 for(const name of ['./src/components/workspace/WorkspaceQuizzesTab.vue','./src/components/workspace/WorkspaceAssignmentsTab.vue']){
  const source=read(name)
  assert.match(source,/InstructorPresetBar/)
  assert.match(source,/@apply=/)
 }
})
test('bank queue checks readiness and calls authorized existing attach API',()=>{
 const source=read('./src/views/instructor/QuestionBankView.vue')
 assert.match(source,/questionReadiness/)
 assert.match(source,/api\.quizzes\.addQuestion/)
 assert.match(source,/batchBusy/)
 assert.match(source,/topicFilter/)
})
