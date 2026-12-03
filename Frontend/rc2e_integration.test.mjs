import test from 'node:test'
import assert from 'node:assert/strict'
import {readFileSync} from 'node:fs'
const read=p=>readFileSync(new URL(p,import.meta.url),'utf8')
test('assigned reviews use a bounded private API and explicit finalization',()=>{
 const s=read('./src/components/workspace/AssignedPeerReviews.vue');const api=read('./src/services/api.js');const parent=read('./src/components/workspace/WorkspaceCommunityTab.vue')
 assert.match(s,/g===generation&&id===props.offeringId&&epoch===getAuthEpoch\(\)/);assert.match(s,/window.confirm\('Finalize this review/);assert.match(s,/row.can_submit/);assert.match(s,/result.next_before/);assert.match(s,/\{\{row.feedback\}\}/);assert.doesNotMatch(s,/v-html/);assert.match(api,/assigned-reviews/);assert.match(parent,/<AssignedPeerReviews v-if/);assert.match(parent,/<section v-else-if="mode==='discussions'"/)
})
test('rubric reuse targets the selected assignment and remains a draft',()=>{
 const s=read('./src/components/workspace/WorkspaceAssignmentsTab.vue');assert.match(s,/api.assignments.rubricReusePreview\(source.assignment_id,target\)/);assert.match(s,/Number\(result.target_assignment_id\)!==Number\(target\)/);assert.match(s,/Review before saving/)
})
test('admin readiness uses authorized reconciliation pages and clears stale account state',()=>{
 const s=read('./src/views/admin/AdminReadinessView.vue');assert.match(s,/api.academicSuite.reconciliation\(oid,after\)/);assert.match(s,/epoch===getAuthEpoch\(\)&&oid===course.value/);assert.match(s,/reconcile\(gradePage.next_after\)/);assert.match(s,/watch\(\(\)=>auth.state.user/)
})
test('profile security history uses capped rendering and no credential values',()=>{
 const s=read('./src/views/ProfileView.vue');assert.match(s,/hourlyRows.value.slice\(hourPage.value\*25,hourPage.value\*25\+25\)/);assert.match(s,/securitySummary.readiness.checks/);assert.match(s,/onBeforeUnmount\(clearAccount\)/);assert.doesNotMatch(s,/ADMIN_MFA_SECRETS|AUTH_REDIS_URL/)
})
