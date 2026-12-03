import test from 'node:test'
import assert from 'node:assert/strict'
import {readFileSync} from 'node:fs'
const ui=readFileSync(new URL('../views/instructor/AcademicSuiteView.vue',import.meta.url),'utf8')
const api=readFileSync(new URL('../services/api.js',import.meta.url),'utf8')
test('reconciliation explicitly loads a bounded private page and invalidates on account or offering change',()=>{
 assert.match(ui,/watch\(offeringId,resetReconciliation/)
 assert.match(ui,/watch\(\(\)=>auth.state.user,resetReconciliation/)
 assert.match(ui,/onBeforeUnmount\(resetReconciliation\)/)
 assert.match(ui,/generation===reconciliationGeneration&&epoch===getAuthEpoch\(\)&&offering===offeringId.value/)
 assert.match(ui,/loadReconciliation\(reconciliation.next_after\)/)
 assert.match(api,/\/reconciliation\//)
 assert.match(ui,/No automatic correction|A discrepancy is not an automatic correction/)
})
