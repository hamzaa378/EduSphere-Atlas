import test from 'node:test'
import assert from 'node:assert/strict'
import fs from 'node:fs'
import {outputMatches} from './src/utils/outputComparison.js'
const read=p=>fs.readFileSync(new URL(p,import.meta.url),'utf8')
test('unordered tokens preserve multiplicity and case',()=>{
 const spec={expected_output:'1 2 2',comparison:'unordered_tokens'};assert.ok(outputMatches('2 1 2',spec));assert.equal(outputMatches('1 1 2',spec),false);assert.equal(outputMatches('1 2',spec),false)
})
test('numeric tolerance accepts finite decimal tokens only',()=>{
 const spec={expected_output:'3.141593 -2 0',comparison:'numeric'};assert.ok(outputMatches('3.141592 -2.0000002 0.0000001',spec));for(const bad of ['3.14 -2 0','NaN -2 0','0x3 -2 0','3.141593 -2','3.141593 -2 1e-999'])assert.equal(outputMatches(bad,spec),false)
})
test('numeric configurable tolerance and alternative outputs',()=>{
 const spec={expected_output:'100',accepted_outputs:['200'],comparison:'numeric',absolute_tolerance:0,relative_tolerance:.01};assert.ok(outputMatches('201',spec));assert.equal(outputMatches('203',spec),false);assert.equal(outputMatches('200.01',{...spec,relative_tolerance:0}),false)
})
test('exact and tokens stay backward compatible',()=>{assert.ok(outputMatches('a\r\n',{expected_output:'a'}));assert.ok(outputMatches('b  a',{expected_output:'a b',accepted_outputs:['b a'],comparison:'tokens'}));assert.equal(outputMatches('a  b',{expected_output:'a b'}),false)})
test('staged edit invalidates preview and disables commit until reviewed',()=>{const bank=read('./src/views/instructor/QuestionBankView.vue');for(const marker of ['StagedQuestionEditor','editingImportRow!==null','importPreview.value=null;cancelImportEdit();previewImport()','Download staged batch (includes answers)'])assert.ok(bank.includes(marker),marker)})
test('both authoring forms and public sample hints use comparison options',()=>{const bank=read('./src/views/instructor/QuestionBankView.vue');assert.equal((bank.match(/<CodingComparisonFields /g)||[]).length,2);assert.ok(read('./src/components/workspace/WorkspaceAssignmentsTab.vue').includes('outputMatches(result.stdout'));assert.ok(read('./src/views/student/QuizAttemptView.vue').includes('comparisonLabels[example.comparison]'))})

test("row editor supports form and JSON repair",()=>{const editor=read("./src/components/StagedQuestionEditor.vue");for(const marker of ["Save row and revalidate","Edit JSON instead","Add choice","Correct answer","Original CSV problem"])assert.ok(editor.includes(marker),marker)})
