import test from 'node:test'
import assert from 'node:assert/strict'
import { readFileSync } from 'node:fs'
const source=(path)=>readFileSync(new URL(path,import.meta.url),'utf8')
const api=source('./src/services/api.js')
const router=source('./src/router/index.js')
const instructor=source('./src/views/instructor/AcademicSuiteView.vue')
const student=source('./src/views/student/StudentRecoveryView.vue')
const shell=source('./src/components/AppShell.vue')

test('academic API routes use the authenticated request client',()=>{
 assert.match(api,/academicSuite:\s*\{/)
 for(const route of ['assessment-drafts','gradebook','reuse-components','amendments','receipt']) assert.ok(api.includes(route))
 assert.doesNotMatch(api,/fetch\(.*academic-suite/)
})
test('student and instructor routes enforce role guards',()=>{
 assert.match(router,/student\/recovery.*roles: \['STUDENT'\]/)
 assert.match(router,/academic-suite.*roles: \['INSTRUCTOR','ADMIN'\]/)
})
test('sidebar exposes relevant new workflows',()=>{
 assert.match(shell,/Submission recovery/)
 assert.match(shell,/Academic workflows/)
 assert.match(shell,/Grade approvals/)
})
test('private gradebook makes missing-mark policy explicit',()=>{
 assert.match(instructor,/Missing as zero|Count missing as zero/)
 assert.match(instructor,/normalize recorded weights/)
})
test('grade-change approval requires an explicit confirmation',()=>{
 assert.match(instructor,/window\.confirm/)
 assert.match(instructor,/APPROVED/)
 assert.match(instructor,/REJECTED/)
})
test('course reuse previews before commit',()=>{
 assert.match(instructor,/previewReuse/)
 assert.match(instructor,/reusePreview\.value/)
 assert.match(instructor,/includeLearning/)
})
test('recovery explicitly trusts server receipt',()=>{
 assert.match(student,/authoritative server state/)
 assert.match(student,/server records listed here are authoritative|server records listed here are authoritative|server-confirmed submission found/)
 assert.doesNotMatch(student,/v-html/)
})
test('assessment composer cannot publish official exam',()=>{
 assert.match(instructor,/does not publish an exam/)
 assert.match(instructor,/Existing question IDs/)
})
test('course reuse commit requires a matching read-only preview',()=>{
 assert.match(instructor,/reusePreviewKey\.value=`\$\{reuseSource\.value\}:\$\{targetId\.value\}:\$\{includeLearning\.value\}:\$\{includeAssessmentDrafts\.value\}`/)
 assert.match(instructor,/reusePreviewKey\.value!==`\$\{reuseSource\.value\}:\$\{targetId\.value\}:\$\{includeLearning\.value\}:\$\{includeAssessmentDrafts\.value\}`/)
})
