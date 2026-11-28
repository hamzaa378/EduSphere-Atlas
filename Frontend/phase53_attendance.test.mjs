import test from 'node:test'
import assert from 'node:assert/strict'
import {readFileSync} from 'node:fs'
import {observedRate,reviewRows,attendanceReviewCsv,attendanceOverview} from './src/utils/phase53Attendance.js'
const rows=[{enrollment_id:1,student_name:'A',missing:0,observed_rate:0},{enrollment_id:2,student_name:'B',missing:3,observed_rate:null},{enrollment_id:3,student_name:'C',missing:1,observed_rate:80}]
test('unknown attendance stays unknown; zero remains valid',()=>{for(const x of [null,undefined,'',true,NaN,-1,101])assert.equal(observedRate(x),null);assert.equal(observedRate(0),0)})
test('missing entries and below-target filters are independent',()=>{assert.deepEqual(reviewRows(rows,{mode:'missing'}).map(r=>r.enrollment_id),[2,3]);assert.deepEqual(reviewRows(rows,{mode:'below'}).map(r=>r.enrollment_id),[1])})
test('unknown rate filter and search',()=>{assert.deepEqual(reviewRows(rows,{mode:'unknown',query:'b'}).map(r=>r.enrollment_id),[2]);assert.equal(reviewRows(rows,{query:'missing'}).length,0)})
test('csv restricts projection and protects formula values',()=>{const csv=attendanceReviewCsv([{student_name:'=cmd',admission_no:' A',remarks:'secret'}]);assert.ok(csv.includes("'=cmd"));assert.ok(!csv.includes('secret'));assert.throws(()=>attendanceReviewCsv(Array(501).fill({})))})
test('dashboard mean excludes unknown and preserves zero',()=>{assert.deepEqual(attendanceOverview([{attendance_percentage:null},{attendance_percentage:0},{attendance_percentage:100}]),{recorded:2,unknown:1,below:1,average:50});assert.equal(attendanceOverview([]).average,null)})
test('staff review is role scoped and stale loads guarded',()=>{const view=readFileSync('src/views/OfferingWorkspaceView.vue','utf8');const component=readFileSync('src/components/workspace/WorkspaceAttendanceReview.vue','utf8');assert.match(view,/activeTab==='attendance-review' && \(isInstructor\|\|isAdmin\)/);assert.match(component,/epoch===getAuthEpoch\(\)/);assert.match(component,/generation\+\+/);assert.match(component,/reportEpoch!==getAuthEpoch\(\)/)})
test('API and dashboard wiring use existing authenticated service',()=>{assert.match(readFileSync('src/services/api.js','utf8'),/\/attendance\/review\/\$\{offeringId\}\//);assert.match(readFileSync('src/views/student/StudentDashboardView.vue','utf8'),/attendanceOverview\(activeCourses.value\)/)})
