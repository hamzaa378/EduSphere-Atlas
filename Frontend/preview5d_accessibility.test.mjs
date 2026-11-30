import test from 'node:test'
import assert from 'node:assert/strict'
import {readFileSync} from 'node:fs'
import {drawerTabTarget,visibleDrawerControls} from './src/utils/preview5dNavigation.js'
import {nextAssignmentDeadline} from './src/utils/courseSummary.js'
import {formatDate,formatDateTime,compactNumber} from './src/utils/format.js'
const read=p=>readFileSync(new URL(p,import.meta.url),'utf8')

test('mobile navigation cycles only at keyboard boundaries',()=>{
  const controls=['close','search','last']
  assert.equal(drawerTabTarget(controls,'last',false),'close')
  assert.equal(drawerTabTarget(controls,'close',true),'last')
  assert.equal(drawerTabTarget(controls,'search',false),null)
  assert.equal(drawerTabTarget(controls,'search',true),null)
})
test('drawer keyboard recovery handles focus outside and empty/single controls',()=>{
  assert.equal(drawerTabTarget(['a','b'],'outside',false),'a')
  assert.equal(drawerTabTarget(['a','b'],'outside',true),'b')
  assert.equal(drawerTabTarget([],'outside',false),null)
  assert.equal(drawerTabTarget(['a'],'a',false),'a')
})
test('drawer ignores invisible and negative-tabindex elements',()=>{
  const first={tabIndex:0,getClientRects:()=>[{}]},hidden={tabIndex:0,getClientRects:()=>[]},negative={tabIndex:-1,getClientRects:()=>[{}]}
  assert.deepEqual(visibleDrawerControls({querySelectorAll:()=>[first,hidden,negative]}),[first])
  assert.deepEqual(visibleDrawerControls(null),[])
})
test('cached date and numeric formatters preserve existing output',()=>{
  const cases=['2024-01-01T00:00:00Z','2026-11-30T17:10:35+05:30','2026-12-31']
  const dateOptions={day:'2-digit',month:'short',year:'numeric'}
  for(const value of cases){
    const d=new Date(value)
    assert.equal(formatDate(value),new Intl.DateTimeFormat('en-IN',dateOptions).format(d))
    assert.equal(formatDateTime(value),new Intl.DateTimeFormat('en-IN',{...dateOptions,hour:'2-digit',minute:'2-digit'}).format(d))
  }
  for(const value of [0,1.234,1000000,-12.345,'42'])assert.equal(compactNumber(value),new Intl.NumberFormat('en-IN',{maximumFractionDigits:2}).format(Number(value)))
  assert.equal(formatDate(null),'—');assert.equal(formatDateTime('invalid'),'invalid');assert.equal(compactNumber(null),'—')
})
test('native confirmation dialog is labelled and cannot cancel while busy',()=>{
  const s=read('./src/components/ConfirmDialog.vue')
  assert.match(s,/\.showModal\(\)/);assert.match(s,/\.close\(\)/)
  assert.match(s,/:aria-labelledby="titleId"/);assert.match(s,/:aria-describedby="messageId"/)
  assert.match(s,/if\(!props\.busy\)emit\('cancel'\)/);assert.match(s,/@cancel\.prevent="cancel"/)
  assert.match(s,/cancelButton\.value\?\.focus\(\)/);assert.match(s,/onBeforeUnmount/)
})
test('course editors are dynamically imported while permissions and tab panel remain wired',()=>{
  const s=read('./src/views/OfferingWorkspaceView.vue')
  assert.equal((s.match(/=lazyTab\(\(\)=>import\(/g)||[]).length,9)
  assert.match(s,/role="tabpanel"/);assert.match(s,/aria-labelledby="`atlas-tab-\$\{activeTab\}`"/)
  assert.match(s,/activeTab==='insights' && \(isInstructor\|\|isAdmin\)/)
  assert.match(s,/activeTab==='attendance-review' && \(isInstructor\|\|isAdmin\)/)
  assert.match(s,/attempts===1\)retry\(\);else fail\(\)/)
})
test('shared table resets paging and distinguishes empty filter from empty source',()=>{
  const s=read('./src/components/DataTable.vue')
  assert.match(s,/watch\(\[search, pageSizeValue, sortKey, sortDir\]/)
  assert.match(s,/No matching records/);assert.match(s,/aria-label="Scrollable records" tabindex="0"/)
  assert.match(s,/watch\(\(\)=>props\.pageSize/);assert.match(s,/role="status"/)
})
test('shell drawer is inert when closed and reduced motion preserves its position',()=>{
  const s=read('./src/components/AppShell.vue'), css=read('./src/styles/main.css')
  assert.match(s,/mobileViewport&&!mobileOpen/);assert.match(s,/:inert="mobileOpen\|\|commandOpen"/)
  assert.match(s,/aria-controls="atlas-main-navigation"/);assert.match(s,/querySelector\('dialog\[open\]'\)/)
  assert.match(s,/<slot name="title">/);assert.match(s,/removeEventListener\('change',syncViewport\)/)
  assert.match(css,/\.studio-sidebar:not\(\.sidebar-open\)\{visibility:hidden/)
  assert.doesNotMatch(css,/\.studio-sidebar\s*\{[^}]*transform:none!important/)
})

test('next deadline uses the earliest valid future date with stable ties',()=>{
  const now=Date.parse('2026-11-30T00:00:00Z')
  const rows=[{due_date:'invalid'},{due_date:'2026-12-02'},{due_date:'2026-11-30'},{due_date:'2026-11-30'},{due_date:'2026-11-29'}]
  assert.equal(nextAssignmentDeadline(rows,now),rows[2]);assert.equal(nextAssignmentDeadline(rows.slice(-1),now),null)
  assert.equal(nextAssignmentDeadline([],now),null)
})
test('course hero distinguishes failed activity retrieval from zero activities',()=>{
  const s=read('./src/components/StudioCourseControlCenter.vue'),view=read('./src/views/OfferingWorkspaceView.vue')
  assert.match(s,/Assignment deadlines unavailable/);assert.match(s,/available\('Assignments'\)\?practiceAssignments.length:'—'/)
  assert.match(s,/emit\('navigate','path'\)/);assert.match(view,/unavailableSections.value.push\(label\)/)
  assert.match(view,/:unavailable-sections="unavailableSections"/)
})
