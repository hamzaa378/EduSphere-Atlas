import test from 'node:test'
import assert from 'node:assert/strict'
import {normalizeCaseBatch,parseCaseBatch,caseBatchSummary,codingDraftSignature} from './codingCaseBatch.js'
const row=(override={})=>({input:'1\n2',expected_output:'3\n',weight:3,hidden:true,...override})
test('JSON import preserves multiline and empty outputs, alternatives, visibility',()=>{
 const rows=[row({expected_output:'',accepted_outputs:['a\nb',''],hidden:false}),row()]
 assert.deepEqual(parseCaseBatch('\uFEFF'+JSON.stringify(rows)),rows)
})
test('invalid JSON, unknown keys and invalid row shapes are rejected',()=>{
 for(const text of ['{}','{','[]','[null]','[[]]',JSON.stringify([row({command:'run'})])])assert.throws(()=>parseCaseBatch(text))
})
test('strict weights and boolean visibility',()=>{
 for(const weight of [0,-1,101,1.5,'1',null,true])assert.throws(()=>normalizeCaseBatch([row({weight})]))
 for(const hidden of ['false',0,null])assert.throws(()=>normalizeCaseBatch([row({hidden})]))
})
test('numeric mode validates all alternative outputs and tolerance',()=>{
 const cases=normalizeCaseBatch([row({comparison:'numeric',expected_output:'2 3',accepted_outputs:['3 4']})]);assert.equal(cases[0].absolute_tolerance,1e-6)
 for(const bad of [{expected_output:'NaN'},{accepted_outputs:['2x']},{relative_tolerance:1e-15},{absolute_tolerance:0.2},{absolute_tolerance:null}])assert.throws(()=>normalizeCaseBatch([row({comparison:'numeric',...bad})]))
 assert.throws(()=>normalizeCaseBatch([row({absolute_tolerance:0})]))
})
test('limits and invalid surrogate rejection',()=>{
 for(const rows of [Array.from({length:21},()=>row()),[row({input:'a'.repeat(4097)})],[row({expected_output:'\ud800'})],[row({accepted_outputs:Array(9).fill('a')})],Array.from({length:20},()=>row({expected_output:'😀'.repeat(8000)}))])assert.throws(()=>normalizeCaseBatch(rows))
 assert.throws(()=>parseCaseBatch(' '.repeat(256001)))
})
test('visibility, weight and repeated input summaries',()=>{
 assert.deepEqual(caseBatchSummary([row({hidden:false}),row({weight:7})]),{count:2,publicCount:1,hiddenCount:1,publicWeight:3,hiddenWeight:7,totalWeight:10,repeated:[2]})
})
test('normalized signature is order-sensitive for cases, not language order',()=>{
 const a=row(),b=row({input:'different'})
 assert.equal(codingDraftSignature(['python','c'],[a,b]),codingDraftSignature(['c','python'],[a,b]))
 assert.notEqual(codingDraftSignature(['python'],[a,b]),codingDraftSignature(['python'],[b,a]))
 assert.equal(codingDraftSignature(['python'],[]),null)
})
test('case normalizer does not mutate source',()=>{
 const source=row({accepted_outputs:['one']});const out=normalizeCaseBatch([source]);out[0].accepted_outputs.push('two');assert.deepEqual(source.accepted_outputs,['one'])
})

test('multibyte test inputs obey the worker byte limit',()=>{
 assert.equal(normalizeCaseBatch([row({input:'é'.repeat(2048)})])[0].input.length,2048)
 assert.throws(()=>normalizeCaseBatch([row({input:'é'.repeat(2049)})]),/4096 bytes/)
 assert.throws(()=>normalizeCaseBatch([row({input:'😀'.repeat(1025)})]),/4096 bytes/)
})
