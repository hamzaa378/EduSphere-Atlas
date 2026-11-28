import { test } from 'node:test'
import assert from 'node:assert/strict'
import fs from 'node:fs'
import {safeExternalUrl} from './src/utils/safeLinks.js'
const read=p=>fs.readFileSync(new URL(`./src/${p}`,import.meta.url),'utf8')

test('resource URLs allow only external HTTP(S) without embedded credentials',()=>{
  assert.equal(safeExternalUrl(' https://example.org/notes '),'https://example.org/notes')
  assert.equal(safeExternalUrl('http://example.org/course'),'http://example.org/course')
  for(const s of ['javascript:alert(1)','data:text/html,<svg>','file:///etc/passwd','/relative','https://u:p@host.example/a','https://',null,'x'.repeat(501)]) assert.equal(safeExternalUrl(s),null)
})
test('course workspace has navigable accessible sections and recovery',()=>{
  const s=read('views/OfferingWorkspaceView.vue')
  assert.match(s,/StudioCourseControlCenter/)
  assert.match(s,/role="tablist"/)
  assert.match(s,/:aria-selected="activeTab===tab\[0\]"/)
  assert.match(s,/ArrowRight/)
  assert.match(s,/partialErrors/)
  assert.match(s,/Try again/)
})
test('practice scores are course-only, linked to existing assignment UI',()=>{
  const a=read('components/workspace/WorkspaceAssignmentsTab.vue')
  const q=read('components/workspace/WorkspaceQuizzesTab.vue')
  assert.match(a,/practice_max_marks:createForm.mode==='PRACTICE'\?createForm.practice_max_marks:null/)
  assert.match(a,/Course-only|course only|this course only/)
  assert.match(q,/My course practice quiz results/)
})
test('table sorting is keyboard-operable and links are safe',()=>{
  const table=read('components/DataTable.vue')
  assert.match(table,/table-sort-button/)
  assert.match(table,/scope="col"/)
  assert.match(read('components/workspace/WorkspaceMaterialsTab.vue'),/safeExternalUrl\(value\)/)
  assert.match(read('components/workspace/WorkspaceAssignmentsTab.vue'),/safeExternalUrl\(row\.file_url\)/)
})
