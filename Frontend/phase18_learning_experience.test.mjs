import {test} from 'node:test'
import assert from 'node:assert/strict'
import fs from 'node:fs'
import {scenarioProjection} from './src/utils/gradeScenarios.js'
const read=p=>fs.readFileSync(new URL(p,import.meta.url),'utf8')
const marks=[
 {component_id:1,max_marks:40,weight_percentage:30,mark_status:'RECORDED',marks_obtained:32},
 {component_id:2,max_marks:100,weight_percentage:70,mark_status:'HIDDEN',marks_obtained:null},
]
test('what-if does not assume unreleased scores are zero',()=>{
 const s=scenarioProjection(marks)
 assert.equal(s.weighted,24)
 assert.equal(s.coveredWeight,30)
 assert.equal(s.fullyProjected,false)
})
test('what-if applies explicit estimates without modifying official source rows',()=>{
 const s=scenarioProjection(marks,{'2':'85'})
 assert.equal(s.weighted,83.5)
 assert.equal(s.coveredWeight,100)
 assert.equal(s.fullyProjected,true)
 assert.equal(marks[1].marks_obtained,null)
})
test('invalid scores are excluded rather than counted as valid',()=>{
 assert.equal(scenarioProjection(marks,{'1':'99','2':'not-a-score'}).coveredWeight,0)
})
test('course pathways, inbox, progress and grade simulator connected to real API calls',()=>{
 const api=read('./src/services/api.js')
 const router=read('./src/router/index.js')
 const workspace=read('./src/views/OfferingWorkspaceView.vue')
 const dash=read('./src/views/student/StudentDashboardView.vue')
 const grades=read('./src/views/student/StudentPerformanceView.vue')
 for(const name of ['path: (id, signal)','createModule:','updateModule:','createLesson:','completion:','goal: id','saveGoal:','dashboard: ()','inbox: (','read: id'])assert.ok(api.includes(name),name)
 assert.ok(router.includes('/notifications'))
 assert.ok(workspace.includes('WorkspaceLearningPathTab'))
 assert.ok(dash.includes('StudioLearningPulse'))
 assert.ok(grades.includes('StudentGradeScenario'))
})
test('student lesson text uses escaped Vue interpolation, never v-html',()=>{
 const view=read('./src/components/workspace/WorkspaceLearningPathTab.vue')
 const renderer=read('./src/components/LessonDocument.vue')
 assert.ok(view.includes('<LessonDocument :text=') || view.includes('<LessonDocument :text='))
 assert.ok(renderer.includes('{{part.text}}') && renderer.includes('{{block.text}}'))
 assert.ok(!view.includes('v-html')&&!renderer.includes('v-html'))
})
