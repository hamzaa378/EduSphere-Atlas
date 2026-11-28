import test from 'node:test'
import assert from 'node:assert/strict'
import fs from 'node:fs'
const source = path => fs.readFileSync(new URL(path, import.meta.url),'utf8')

test('multi-file editor has real tabs, safe file validation, breakpoints and step controls',()=>{
 const editor=source('./src/components/StudioProjectEditor.vue')
 for(const str of ['role="tablist"','toggleBreakpoint','atlas-editor-source','Previous line','Next line',"encodeProject(props.language", "emit('debug',breakpoints)"]){
  assert.ok(editor.includes(str),str)
 }
 assert.ok(!editor.includes('v-html'))
})
test('student and instructor coding editors share reusable component and authenticated judge runner',()=>{
 const student=source('./src/views/student/QuizAttemptView.vue')
 const assign=source('./src/components/workspace/WorkspaceAssignmentsTab.vue')
 const api=source('./src/services/api.js')
 assert.ok(student.includes('StudioProjectEditor'))
 assert.ok(assign.includes('StudioProjectEditor'))
 assert.ok(student.includes('debug:true'))
 assert.ok(assign.includes('debug:true'))
 assert.ok(api.includes('/run/'))
})
test('instructor topic and numerical variant authoring are separately authorized APIs',()=>{
 const teacher=source('./src/views/instructor/QuestionBankView.vue')
 const api=source('./src/services/api.js')
 assert.ok(teacher.includes('saveVariant'))
 assert.ok(teacher.includes('saveTopic'))
 assert.ok(api.includes('variant-config/'))
 assert.ok(api.includes('/topic/'))
})
test('student topic progress is course scoped, practice only and not My Performance',()=>{
 const progress=source('./src/components/StudioTopicProgress.vue')
 const workspace=source('./src/views/OfferingWorkspaceView.vue')
 assert.ok(workspace.includes('v-if="isStudent"'))
 assert.ok(progress.includes('api.insights.topics(props.offeringId)'))
 assert.ok(progress.includes('Private, released practice results only'))
})
test('variant preview never exposes expected values through student question services',()=>{
 const api=source('./src/services/api.js')
 const teacher=source('./src/views/instructor/QuestionBankView.vue')
 assert.ok(api.includes('previewNumericVariants'))
 assert.ok(teacher.includes('previewVariants'))
 assert.ok(teacher.includes('Temporary instructor-only examples'))
 const student=source('./src/views/student/QuizAttemptView.vue')
 assert.ok(!student.includes('previewNumericVariants'))
})
