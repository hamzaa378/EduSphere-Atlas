import test from 'node:test'
import assert from 'node:assert/strict'
import fs from 'node:fs'
const read=p=>fs.readFileSync(new URL(p,import.meta.url),'utf8')
test('structured authoring restores and sends mode and signature with tests',()=>{const s=read('./src/views/instructor/QuestionBankView.vue');assert.match(s,/codingMode.value=c\?\.assessment_mode/);assert.match(s,/signatureParams.value=c\?\.function_signature/);assert.match(s,/tests,\.\.\.modeFields\(\)/);assert.match(s,/draftSignature=computed/);assert.match(s,/SQLite SELECT \(experimental\)/)})
test('structured mode is explicit in student quiz and assignment editors',()=>{const q=read('./src/views/student/QuizAttemptView.vue'),a=read('./src/components/workspace/WorkspaceAssignmentsTab.vue');assert.match(q,/SQLite SELECT query/);assert.match(q,/function_signature\?\.parameters/);assert.match(a,/assessmentMode.value=data\?\.assessment_mode/);assert.match(a,/Structured assessments require their designated language/);assert.match(a,/functionSignature\?\.parameters/);})
