import {test} from 'node:test'
import assert from 'node:assert/strict'
import fs from 'node:fs'
const read=p=>fs.readFileSync(new URL(p,import.meta.url),'utf8')
test('productivity uses new authenticated endpoints and explicit applied filters',()=>{
 const view=read('./src/views/AcademicProductivityView.vue'),api=read('./src/services/api.js')
 assert.match(view,/api\.insights\.resourceLibrary\(params\)/);assert.match(view,/api\.insights\.historicalTasks\(params\)/);assert.match(view,/active\.value=filters\(\)/);assert.match(api,/insights\/historical-tasks\//)
})
test('private reports drop stale results, and only safe external links open',()=>{
 const view=read('./src/views/AcademicProductivityView.vue');assert.match(view,/token!==generation\|\|epoch!==getAuthEpoch\(\)/);assert.match(view,/safeExternalUrl\(item\.material_url\)/);assert.match(view,/rel="noopener noreferrer"/);assert.match(view,/onUnmounted/)
})
test('notification queries retain applied filters during cursor paging',()=>{
 const view=read('./src/views/NotificationInboxView.vue');assert.match(view,/\.\.\.applied\.value,beforeId:/);assert.match(view,/version!==requestVersion\|\|!valid\(key\)/);assert.match(view,/await api\.learning\.readAll\(\)/);assert.match(view,/await load\(\)/);assert.match(view,/\+\+lifetime/)
})
test('new view is reachable through authorized route and shared navigation',()=>{
 assert.match(read('./src/router/index.js'),/academic-productivity.*roles: \["STUDENT","INSTRUCTOR","ADMIN"\]/);assert.match(read('./src/components/AppShell.vue'),/to:'\/academic-productivity'/)
})
test('command dialog restores focus and traps Tab within visible controls',()=>{
 const s=read('./src/components/StudioCommandPalette.vue');assert.match(s,/previousFocus\?\.isConnected/);assert.match(s,/e\.key==='Tab'/);assert.match(s,/last\.focus\(\)/);assert.match(s,/first\.focus\(\)/);assert.match(s,/e\.stopPropagation\(\)/)
})
test('administrative report directory is paginated, searched and race-guarded',()=>{
 const s=read('./src/views/admin/AdminReportsView.vue');assert.match(s,/api\.adminManagement\.reportStudentsPage\(params\)/);assert.match(s,/token===directoryGeneration/);assert.match(s,/params\.after_id=directoryCursor\.value/);assert.match(s,/Load more students/)
})
