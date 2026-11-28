import test from 'node:test'
import assert from 'node:assert/strict'
import {readFileSync} from 'node:fs'
import {filterPortfolio,portfolioCsv,operationalFindings} from './src/utils/phase56Portfolio.js'
const report={semester_id:3,read_only:true,departments:[{department_name:'Engineering',publication_pct:null}],programs:[{department_name:'Engineering',program_name:'=unsafe',publication_pct:0,secret:'PRIVATE'}]}
test('group filtering and null coverage',()=>{assert.equal(filterPortfolio(report,'department','engi').length,1);assert.equal(filterPortfolio(report,'program','other').length,0)})
test('csv is allowlisted and guards formula, distinguishes zero',()=>{const s=portfolioCsv(report,'program',report.programs);assert.match(s,/"'=unsafe"/);assert.match(s,/"0"/);assert.doesNotMatch(s,/PRIVATE|secret/)})
test('csv bound and read-only guard',()=>{assert.throws(()=>portfolioCsv({},'department',[]));assert.throws(()=>portfolioCsv(report,'program',Array(501).fill({})))})
const snapshot={read_only:true,offerings:[{offering_id:1,course_code:'CS1',section_code:'A',semester_id:2,offering_status:'OPEN',student_name:'PRIVATE'},{offering_id:2,course_code:'CS2',section_code:'B',semester_id:2,offering_status:'PLANNED'}],findings:[{kind:'INSTRUCTOR_CLASH',offering_ids:[1,2],detail:'Overlap'}]}
test('actionable findings map both offerings and omit personal data',()=>{const r=operationalFindings(snapshot);assert.deepEqual(r[0].offerings.map(x=>x.course),['CS1','CS2']);assert.doesNotMatch(JSON.stringify(r),/PRIVATE/)})
test('invalid finding or absent scope cannot show clean report',()=>{assert.equal(operationalFindings(null),null);assert.equal(operationalFindings({...snapshot,findings:[{kind:'INCOMPLETE_SLOT',offering_ids:[9]}]}),null);assert.equal(operationalFindings({...snapshot,offerings:[snapshot.offerings[0],snapshot.offerings[0]]}),null)})
test('portfolio requests and export tied to semester and account',()=>{const s=readFileSync(new URL('./src/components/InstitutionPortfolio.vue',import.meta.url),'utf8');assert.match(s,/watch\(semester,invalidate/);assert.match(s,/epoch!==getAuthEpoch\(\)/);assert.match(s,/semesterPortfolio\(id\)/);assert.match(s,/onBeforeUnmount/)})
test('reports no longer enumerate every offering roster on load',()=>{const s=readFileSync(new URL('./src/views/admin/AdminReportsView.vue',import.meta.url),'utf8');assert.match(s,/adminManagement\.reportStudentsPage\(params\)/);assert.doesNotMatch(s,/offeringRows\.map/);assert.match(s,/studentGeneration/);assert.match(s,/rosterGeneration/)})
