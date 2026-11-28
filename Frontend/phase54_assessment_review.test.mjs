import test from 'node:test'
import assert from 'node:assert/strict'
import {readFileSync} from 'node:fs'
const view=readFileSync(new URL('./src/views/instructor/QuestionBankView.vue',import.meta.url),'utf8')
const panel=readFileSync(new URL('./src/components/workspace/QuizReadinessReport.vue',import.meta.url),'utf8')
const workspace=readFileSync(new URL('./src/components/workspace/WorkspaceQuizzesTab.vue',import.meta.url),'utf8')
test('course workspace offers guarded staff audit',()=>{assert.match(workspace,/!isStudent && auditReport/);assert.match(workspace,/epoch===getAuthEpoch\(\)/);assert.match(workspace,/onUnmounted\(clearAudit\)/);assert.match(workspace,/api\.quizzes\.assessmentReadiness\(q.quiz_id\)/)})
test('report renders raw pool and possible form maxima separately',()=>{for(const key of ['total_marks','form_min_marks','form_max_marks','component_max_marks','configuration_review_required'])assert.ok(panel.includes(key));assert.doesNotMatch(panel,/v-html|option_text|is_correct/);assert.match(panel,/Not publication approval/)})
test('bank scope selection does not load unselected broad bank',()=>{assert.match(view,/bankScope.value!=='teacher'&&!bankScopeValue.value\)return/);assert.match(view,/ticket===bankGeneration&&epoch===getAuthEpoch\(\)/);assert.match(view,/questions.value=\[\];clearQuestionDetail\(\)/)})
test('readiness tied to current selected question',()=>{assert.match(view,/ticket===readinessGeneration&&epoch===getAuthEpoch\(\)&&detail.value\?\.question\?\.question_id===id/);assert.match(view,/clearQuestionDetail\(\);const ticket=detailGeneration/)})
test('official preview bound to quiz and draw count',()=>{assert.match(view,/Number\(officialPreview.value.quiz_id\)!==Number\(selectedQuiz.value\?\.quiz_id\)/);assert.match(view,/Number\(result\?\.quiz_id\)===id/)})
test('batch target captured before async checks',()=>{assert.match(view,/quizId=Number\(selectedQuiz.value.quiz_id\)/);assert.match(view,/api.quizzes.attachQuestionBatch\(quizId,/);assert.match(view,/if\(!current\(\)\)throw new Error\('Quiz or bank selection changed/ )})
