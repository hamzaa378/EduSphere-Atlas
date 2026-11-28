import test from 'node:test'
import assert from 'node:assert/strict'
import { readFileSync } from 'node:fs'
import { execFileSync } from 'node:child_process'
import path from 'node:path'
const p = (name) => readFileSync(new URL(name, import.meta.url),'utf8')

test('Phase 15 uses authenticated, class-scoped collaboration API', () => {
  const api = p('./src/services/api.js')
  for (const command of ['overview','post','setPostStatus','addItem','updateItem','deleteItem','createTeam','team','addMember','removeMember','submitRevision','reviewRevision','archiveTeam']) {
    assert.match(api,new RegExp(`${command}:\\s*(?:\\(|[A-Za-z_$])`))
  }
  assert.match(api,/collaboration\/offerings\/\$\{encodeURIComponent\(id\)\}/)
  const url = p('../Backend/collaboration/urls.py')
  assert.match(url,/teams\/<int:team_id>\/revisions\//)
})

test('Phase 15 renders student-owned notes and practice-only group workflow', () => {
  const view = p('./src/components/workspace/WorkspaceCommunityTab.vue')
  for(const phrase of ['Discussions & Q&A','My notes & bookmarks','Practice groups','Practice assignment','Save team revision','official grade','Group contributions']) {
    assert.ok(view.toLowerCase().includes(phrase.toLowerCase()), phrase)
  }
  assert.doesNotMatch(view, /v-html=/)
  const workspace = p('./src/views/OfferingWorkspaceView.vue')
  assert.match(workspace, /\['community','Community'/)
  assert.match(workspace, /WorkspaceCommunityTab/)
})

test('Phase 15 schema is additive, isolated, with unique practice assignment membership', () => {
  const sql = p('../Database/install.sql').split('-- BEGIN INSTALL SECTION: Migration18/18_apply.sql\n')[1].split('-- END INSTALL SECTION: Migration18/18_apply.sql')[0]
  for(const t of ['EDU15_POST','EDU15_STUDY_ITEM','EDU15_TEAM','EDU15_TEAM_MEMBER','EDU15_TEAM_REVISION','EDU15_TEAM_EVENT']) {
    assert.ok(sql.includes(`CREATE TABLE ${t}`))
  }
  assert.match(sql,/UQ_E15_MEMBER_ASSIGN UNIQUE \(ASSIGNMENT_ID, STUDENT_ID\)/)
  assert.match(sql,/UQ_E15_TEAM_VERSION UNIQUE \(TEAM_ID, VERSION_NO\)/)
  assert.doesNotMatch(sql, /(?:INSERT INTO|UPDATE|DELETE FROM)\s+(?:STUDENT_MARK|ASSIGNMENT_SUBMISSION)/)
})

test('Phase 15 Vue setup script parses as JavaScript', () => {
  const vue = p('./src/components/workspace/WorkspaceCommunityTab.vue')
  const code = vue.match(/<script setup>([\s\S]*?)<\/script>/)?.[1]
  assert.ok(code)
  execFileSync(process.execPath,['--check','--input-type=module'],{input:code,encoding:'utf8'})
})
