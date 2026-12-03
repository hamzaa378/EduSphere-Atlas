import test from 'node:test'
import assert from 'node:assert/strict'
import {validateImportedCodingDraft} from './importCodingDraft.js'
const base={languages:['python'],tests:[{input:'2',expected_output:'4',hidden:true,weight:1}]}
test('coding configuration imports validate without dropping hidden case fields',()=>{assert.deepEqual(validateImportedCodingDraft(JSON.stringify(base)).tests,base.tests)})
test('invalid config and invalid language types fail before applying draft',()=>{for(const v of [[],{...base,languages:[1]},{...base,languages:['python','python']},{...base,extra:1},{...base,assessment_mode:'unknown'}])assert.throws(()=>validateImportedCodingDraft(JSON.stringify(v)));assert.throws(()=>validateImportedCodingDraft('bad'))})
test('structured import validates signature and arguments',()=>{const c={...base,assessment_mode:'python_function',function_signature:{name:'twice',parameters:['n']},tests:[{...base.tests[0],input:'[2]'}]};assert.equal(validateImportedCodingDraft(JSON.stringify(c)).assessment_mode,'python_function');assert.throws(()=>validateImportedCodingDraft(JSON.stringify({...c,tests:base.tests})))})
