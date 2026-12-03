import { test } from 'node:test'
import assert from 'node:assert/strict'
import { readFileSync } from 'node:fs'
const read=p=>readFileSync(new URL(p,import.meta.url),'utf8')
test('assignment reuse forces a separate practice draft and checks request context',()=>{
 const s=read('./src/components/workspace/WorkspaceAssignmentsTab.vue');assert.match(s,/Reuse as practice draft/);assert.match(s,/epoch!==getAuthEpoch\(\)\|\|oid!==props.offeringId\|\|prior!==JSON.stringify\(createForm\)/);assert.match(s,/applyAssignmentPreset\(fields\)/);assert.match(s,/mode:'PRACTICE',component_id:'',due_date:''/)
})
test('independent academic draft fork does not retain the old draft identity',()=>{
 const s=read('./src/components/AcademicDraftComposer.vue');assert.match(s,/function forkDraft\(/);assert.match(s,/selectedId.value=null;selectedVersion.value=null;form.mode='PRACTICE'/);assert.match(s,/account!==getAuthEpoch\(\)/)
})
test('verdict history is staff-scoped with cancellation, aggregate coverage warning and no raw fields',()=>{
 const s=read('./src/components/workspace/PrivateVerdictHistory.vue');assert.match(s,/INSTRUCTOR','ADMIN/);assert.match(s,/req.signal.aborted/);assert.match(s,/summary.truncated/);assert.doesNotMatch(s,/activity_description|expected_output|source_code/)
})
test('discussion acknowledgement is explicit and peer feedback remains public',()=>{
 const s=read('./src/components/workspace/WorkspaceCommunityTab.vue');assert.match(s,/Mark current thread read/);assert.match(s,/Post public peer feedback/);assert.match(s,/peer_feedback:peer/)
})
test('learning path breakdown displays partial coverage and accessible completion separately',()=>{
 const s=read('./src/components/workspace/WorkspaceLearningPathTab.vue');assert.match(s,/accessible_completed/);assert.match(s,/Partial path: completion cannot be certified/)
})
