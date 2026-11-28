import test from 'node:test'
import assert from 'node:assert/strict'
import {readFileSync} from 'node:fs'
import {filterGradeRows,missingCells} from './src/utils/phase51Gradebook.js'
const rows=[{enrollment_id:3,components:[{component_id:1,has_mark:false},{component_id:2,has_mark:false}]},{enrollment_id:1,components:[{component_id:1,has_mark:true,marks_obtained:'0'},{component_id:2,has_mark:true}]},{enrollment_id:2,components:[{component_id:1,has_mark:true},{component_id:2,has_mark:false}]}]
const ids=r=>r.map(x=>x.enrollment_id)
test('recorded zero is not missing',()=>assert.equal(missingCells(rows[1]),0))
test('missing filters',()=>assert.deepEqual(ids(filterGradeRows(rows,'MISSING')),[2,3]))
test('recorded filters',()=>assert.deepEqual(ids(filterGradeRows(rows,'RECORDED')),[1]))
test('no marks filters',()=>assert.deepEqual(ids(filterGradeRows(rows,'NO_MARKS')),[3]))
test('component filters',()=>assert.deepEqual(ids(filterGradeRows(rows,'ALL','1')),[3]))
test('sort by gaps',()=>{assert.deepEqual(ids(filterGradeRows(rows,'ALL','','MISSING')),[3,2,1]);assert.deepEqual(ids(rows),[3,1,2])})
test('empty component does not assert complete coverage',()=>assert.equal(filterGradeRows([{enrollment_id:1,components:[]}],'RECORDED').length,0))
test('grade preview uses scoped response, filtered export and invalidates stale settings',()=>{const src=readFileSync(new URL('./src/views/instructor/AcademicSuiteView.vue',import.meta.url),'utf8');assert.match(src,/watch\(\[offeringId,missingPolicy\],clearGrade/);assert.match(src,/epoch!==getAuthEpoch\(\)/);assert.match(src,/students:visibleGrades.value/);assert.match(src,/gradebook.coverage/);assert.doesNotMatch(src,/v-html/)})
test('grading center loads only selected class and does not manufacture empty readiness results',()=>{const s=readFileSync(new URL('./src/views/instructor/GradingCenterView.vue',import.meta.url),'utf8');assert.match(s,/gradingWorkload\(selection==='ALL'\?null:selection\)/);assert.match(s,/assigned.length>40/);assert.match(s,/readinessError/);assert.match(s,/filteredTotals/);assert.match(s,/onBeforeUnmount\(invalidate\)/)})
test('amendment history cannot be mistaken for a current pending queue',()=>{const s=readFileSync(new URL('./src/views/instructor/AcademicSuiteView.vue',import.meta.url),'utf8');assert.match(s,/watch\(approvalStatus,clearApprovals/);assert.match(s,/row.status!=='PENDING'/);assert.match(s,/approvalsLoaded&&!approvalQueue.length/)})
