import test from 'node:test'
import assert from 'node:assert/strict'
import {readFileSync} from 'node:fs'
import {exampleQuestionImport,parseQuestionImport} from './src/utils/questionBatchImport.js'
const read=p=>readFileSync(new URL(p,import.meta.url),'utf8')
test('new static formats round trip without CSV coercion',()=>{
 const q=parseQuestionImport('exchange.json',exampleQuestionImport()).questions
 assert.equal(q.length,10);assert.deepEqual(q.find(x=>x.question_type==='NUMERICAL').numeric_rule,{expected_value:'3.14',tolerance:'0.01'});assert.equal(q.find(x=>x.question_type==='MATCHING').pairs.length,2)
})
test('advanced repair starts in JSON and never coerces the question type',()=>{const v=read('./src/components/StagedQuestionEditor.vue');assert.match(v,/raw=ref\(advanced\.includes\(initial\.question_type\)\)/);assert.match(v,/if\(advanced\.includes\(value\.question_type\)\)throw/)})
test('private export requires confirmation and identity guard; import uses preview token',()=>{const v=read('./src/views/instructor/QuestionBankView.vue');assert.match(v,/Export selected questions including private answers and hidden tests/);assert.match(v,/epoch!==getAuthEpoch\(\)\|\|ticket!==bankGeneration/);assert.match(v,/preview_token:importPreview\.value\.preview_token/)})
test('quiz recovery captures route, generation and account; group evidence is separate',()=>{const v=read('./src/views/student/QuizAttemptView.vue'),g=read('./src/components/workspace/OfficialGroups.vue');assert.match(v,/ticket===initializationGeneration&&epoch===getAuthEpoch\(\)&&id===quizId\.value/);assert.match(v,/startedNow=!started\.recovered/);assert.match(g,/expected_count:contributions\.value\?\.items\?\.length/);assert.match(g,/does not change grades/);assert.match(read('./src/services/university.js'),/appendGroupContribution:.*send\(.*'POST'/)})
