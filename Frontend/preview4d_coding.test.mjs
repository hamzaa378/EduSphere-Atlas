import test from 'node:test'
import assert from 'node:assert/strict'
import fs from 'node:fs'
const view=fs.readFileSync(new URL('./src/views/instructor/QuestionBankView.vue',import.meta.url),'utf8')
const api=fs.readFileSync(new URL('./src/services/api.js',import.meta.url),'utf8')
test('reference results are guarded by session, selection and draft revision',()=>{
 assert.match(view,/ticket===detailGeneration&&epoch===getAuthEpoch\(\)&&revision===referenceRevision/)
 assert.match(view,/if\(current\(\)\)reference.result=result/)
 assert.match(view,/reference.busy\|\|codingDirty.value\|\|codingSaving.value/)
})
test('instructor uses existing multi-file bundle and longer reference timeout',()=>{
 assert.match(view,/encodeProject\(reference.language,reference.code,reference.filesText\)/)
 assert.match(view,/preflightCodingQuestion\(id,\{language:reference.language,code:source\}\)/)
 assert.match(api,/preflightCodingQuestion:[^\n]+timeoutMs:260000/)
})
