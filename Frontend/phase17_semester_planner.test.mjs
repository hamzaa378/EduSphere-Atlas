import { test } from 'node:test'
import { strict as assert } from 'node:assert'
import { readFileSync } from 'node:fs'
import { filteredOfferings, localRollover, enrollPct, safeCsvCell, planCsv } from './src/utils/semesterPlanning.js'
const sample=[
{offering_id:1,course_id:10,semester_id:1,course_code:'CS101',course_name:'Networks',section_code:'A',slot_day:'MONDAY',start_time:'09:00',end_time:'10:00',capacity:20,enrolled_count:10,instructor_names:['Instructor A'],offering_status:'OPEN'},
{offering_id:2,course_id:11,semester_id:1,course_code:'CS102',course_name:'Databases',section_code:'A',slot_day:null,start_time:null,end_time:null,capacity:20,enrolled_count:22,instructor_names:[],offering_status:'PLANNED'},
{offering_id:3,course_id:10,semester_id:2,course_code:'CS101',course_name:'Networks',section_code:'A',slot_day:'MONDAY',start_time:'10:00',end_time:'11:00',capacity:20,enrolled_count:3,instructor_names:[],offering_status:'OPEN'}
]
const terms=[{semester_id:1},{semester_id:2}]
test('term and text filters respect semester and issue set',()=>{
 assert.deepEqual(filteredOfferings(sample,'1','networks').map(x=>x.offering_id),[1]);
 assert.deepEqual(filteredOfferings(sample,'1','',true,[{offering_ids:[2]}]).map(x=>x.offering_id),[2]);
 assert.equal(filteredOfferings(sample,'0').length,0)
})
test('rollover previews cannot schedule an existing course section twice',()=>{
 const r=localRollover(sample,1,2,terms)
 assert.deepEqual(r.map(x=>x.review_status),['ALREADY_PRESENT','NEEDS_SCHEDULE'])
 assert.equal(r[0].enrolled_count,undefined)
 assert.deepEqual(localRollover(sample,2,2,terms),[])
})
test('fill rate warns at >100 percent without bad division',()=>{
 assert.equal(enrollPct(sample[1]),110);assert.equal(enrollPct({...sample[0],capacity:0}),null)
})
test('CSV export protects formulas and quoted titles',()=>{
 assert.match(safeCsvCell('=HYPERLINK("x")'),/^"'=HYPERLINK/)
 assert.match(safeCsvCell('  +SUM(1,2)'),/^"'  \+SUM/)
 assert.equal(safeCsvCell('Normal "title"'), '"Normal ""title"""')
 assert.match(planCsv([{course_code:'=EVIL',course_name:'Course',section_code:'A'}]),/"'=EVIL"/)
})
test('admin-only endpoint, router and site navigation are wired',()=>{
 const read=p=>readFileSync(new URL(p,import.meta.url),'utf8')
 const view=read('../Backend/administration/semester_planner_views.py')
 const policy=read('../Backend/administration/semester_planner.py')
 const routes=read('./src/router/index.js')
 const shell=read('./src/components/AppShell.vue')
 const api=read('./src/services/api.js')
 assert.match(view,/permission_classes = \[IsAdmin\]/)
 assert.match(view,/http_method_names = \['get', 'head', 'options'\]/)
 assert.match(view,/no-store, private/)
 assert.doesNotMatch(policy,/\b(INSERT|UPDATE|DELETE|MERGE)\s+INTO\b/i)
 assert.match(routes,/\/admin\/semester-planner.*roles: \['ADMIN'\]/)
 assert.match(shell,/\/admin\/semester-planner/)
 assert.match(api,/admin\/manage\/semester-planner\//)
})
