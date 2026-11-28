import {test} from 'node:test'
import assert from 'node:assert/strict'
import {readFileSync} from 'node:fs'
import {spawnSync} from 'node:child_process'
const src = path => readFileSync(new URL(path, import.meta.url),'utf8')
const assignment=src('./src/components/workspace/WorkspaceAssignmentsTab.vue')
const studio=src('./src/views/WebStudioView.vue')
const router=src('./src/router/index.js')
const draftPage=src('./src/views/DraftsView.vue')
test('app uses lazy route loading for student, instructor, admin and IDE screens',()=>{
  assert.match(router, /const StudentDashboardView = \(\) => import\('/)
  assert.match(router, /const InstructorDashboardView = \(\) => import\('/)
  assert.match(router, /const AdminDashboardView = \(\) => import\('/)
  assert.match(router, /const WebStudioView = \(\) => import\('/)
  assert.match(router, /path: '\/drafts', component: DraftsView/)
  assert.match(router, /if \(!auth\.state\.user\) return/)
})
test('draft recovery keeps submission authoritatively on the API and clears browser copy only after success',()=>{
  assert.match(assignment, /saveDraft\(snapshot\.key/)
  assert.match(assignment, /restorableDraft/)
  assert.match(assignment, /Restore saved draft/)
  assert.match(assignment, /deleteDraft\(draftKeyNow\.value\)/)
  assert.ok(assignment.indexOf('await api.assignments.submit') < assignment.indexOf('deleteDraft(submittedDraftKey);restorableDraft.value=null'))
  assert.match(assignment, /sessionStorage|session|this tab/)
  assert.match(assignment, /Keep on this device after closing the browser/)
  assert.match(assignment, /Browser draft/)
  assert.doesNotMatch(assignment, /localStorage\.setItem\([^\n]*access_token/)
})
test('student-only assignment drafts are scoped and preserve approved languages and left question pane',()=>{
  assert.match(assignment, /if \(!props\.isStudent \|\| !draftKeyNow\.value/)
  assert.match(assignment, /enabledLanguages\.value\.includes|allowed\.includes\(data\.language\)/)
  assert.match(assignment, /class="coding-question-pane"/)
  assert.match(assignment, /class="coding-editor-pane"/)
  assert.match(assignment, /route\.query\.assignment/)
})
test('scratch source uses local drafts and never sends autosave to Oracle',()=>{
  assert.match(studio, /saveDraft\(snapshot\.key/)
  assert.match(studio, /Restore draft/)
  assert.match(studio, /Keep on device/)
  assert.match(studio, /validateWebFiles\(d\.webFiles\)/)
  assert.match(studio, /No network access or persistent files/)
  assert.match(studio, /api\.studio\.run\(/)
  assert.doesNotMatch(studio, /api\.assignments\.submit\(/)
})
test('run history is bounded and stores output without source code',()=>{
  assert.match(studio,/runHistory\.value=\[entry,\.\.\.runHistory\.value\]\.slice\(0,12\)/)
  assert.match(studio,/Copy output/)
  assert.match(studio,/Clear history/)
  assert.match(studio,/Viewing saved output/)
})
test('draft manager exposes only local metadata and authoritatively routes to course assignments',()=>{
  assert.match(draftPage,/listDrafts\(\{username:auth\.state\.user\?\.username,role:auth\.state\.user\?\.role\}\)/)
  assert.match(draftPage,/tab=assignments&assignment=/)
  assert.match(draftPage,/Delete copy/)
  assert.match(draftPage,/not.*Oracle|not.*formal/i)
  assert.doesNotMatch(draftPage,/api\./)
})
test('command palette keeps keyboard navigation and screen-reader labels',()=>{
  const command=src('./src/components/StudioCommandPalette.vue')
  assert.match(command,/ArrowDown/)
  assert.match(command,/ArrowUp/)
  assert.match(command,/aria-label="Search pages and classes"/)
  assert.match(command,/is-keyboard-active/)
})
test('all changed Vue setup scripts parse as JavaScript',()=>{
  for(const name of [
    './src/components/StudioCommandPalette.vue','./src/components/AppShell.vue',
    './src/views/DraftsView.vue','./src/views/WebStudioView.vue',
    './src/views/student/StudentDashboardView.vue','./src/components/workspace/WorkspaceAssignmentsTab.vue',
  ]){
    const source=src(name)
    const match=source.match(/<script setup>([\s\S]*?)<\/script>/)
    assert.ok(match,`${name} script setup found`)
    const result=spawnSync(process.execPath,['--check','--input-type=module'],{input:match[1],encoding:'utf8'})
    assert.equal(result.status,0,`${name}: ${result.stderr}`)
  }
})
