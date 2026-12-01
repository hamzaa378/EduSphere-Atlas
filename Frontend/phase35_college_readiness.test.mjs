import test from 'node:test'
import assert from 'node:assert/strict'
import {readFileSync} from 'node:fs'
import {buildInstitutionReadiness,readinessCsv,REVIEW_BASELINE_TABLES} from './src/utils/phase35Readiness.js'
import {projectTeachingQueue,projectActivityRows,MAX_QUEUE_OFFERINGS} from './src/utils/phase35TeachingQueue.js'
const base = {checks:[{name:'Visible application tables',value:56},{name:'Visible invalid objects',value:0}]}
const term = {read_only:true,offerings:[{offering_id:1,offering_status:'OPEN',instructor_ids:[7],capacity:30,enrolled_count:25,slot_day:'MON',start_time:'09:00',end_time:'10:00'}],findings:[]}
const src = name=>readFileSync(new URL(name,import.meta.url),'utf8')

test('56-table Phase 36 baseline is recognized, not the stale 55-table expectation',()=>{
  assert.equal(REVIEW_BASELINE_TABLES,56)
  const data=buildInstitutionReadiness(base,term)
  assert.equal(data.status,'AUTOMATED_CHECKS_PASSED')
  assert.equal(data.checks.every(x=>x.status==='PASS'),true)
  assert.equal(data.external.length,6)
  assert.ok(data.external.every(x=>x.status==='NOT_VERIFIED'))
})
test('schema changes and invalid Oracle objects require review, never false green',()=>{
  for(const n of [43,55,57]) assert.equal(buildInstitutionReadiness({...base,checks:[{name:'Visible application tables',value:n},{name:'Visible invalid objects',value:0}]},term).checks[0].status,'REVIEW')
  assert.equal(buildInstitutionReadiness({...base,checks:[{name:'Visible application tables',value:56},{name:'Visible invalid objects',value:2}]},term).checks[1].status,'ACTION')
})
test('malformed, missing or oversized inventory fails closed',()=>{
  assert.equal(buildInstitutionReadiness(base,{}).checks[2].status,'UNKNOWN')
  assert.equal(buildInstitutionReadiness(base,{read_only:true,offerings:Array(1201).fill({}),findings:[]}).checks[2].status,'UNKNOWN')
  assert.equal(buildInstitutionReadiness({},term).checks[0].status,'UNKNOWN')
})
test('instructor gaps, excess enrollment and missing slots are flagged with no personal rows',()=>{
  const report=buildInstitutionReadiness(base,{read_only:true,offerings:[{offering_id:10,offering_status:'OPEN',instructor_ids:[],capacity:2,enrolled_count:4}],findings:[]})
  assert.equal(report.checks.find(c=>c.code==='STAFF').status,'ACTION')
  assert.equal(report.checks.find(c=>c.code==='CAPACITY').status,'ACTION')
  assert.equal(report.checks.find(c=>c.code==='SCHEDULE').status,'ACTION')
  assert.doesNotMatch(JSON.stringify(report),/student_name|student_id|answer_key|grading_secret/)
})
test('CSV export neutralizes spreadsheet formula injection',()=>{
  const csv=readinessCsv({checks:[{code:'TEST',label:'=HYPERLINK("x")',status:'REVIEW',count:1,detail:'@malicious'}],external:[]})
  assert.match(csv,/"'=HYPERLINK/)
  assert.match(csv,/"'@malicious"/)
})
test('teaching projection limits to authorized offering IDs and strips answer/mark fields',()=>{
  const out=projectTeachingQueue([{offering_id:1,course_code:'CS101',course_name:'Algorithms',section_code:'A'}],[{id:8,offering_id:1,type:'QUIZ',title:'Practice',is_practice:'Y',answer_key:'SECRET',marks:99},{id:9,offering_id:2,type:'QUIZ',title:'Foreign quiz'}])
  assert.equal(out.length,1)
  assert.doesNotMatch(JSON.stringify(out),/SECRET|marks|answer_key/)
  assert.equal(out[0].route,'/offerings/1?tab=quizzes')
})
test('graded quiz points to grading route, assignment links to class, no secret fields included',()=>{
  const scope=[{offering_id:2,course_code:'CS102',section_code:'B'}]
  const q=projectActivityRows('QUIZ',2,[{quiz_id:11,quiz_title:'Midterm',is_practice:'N',close_at:'2026-11-30T10:00:00',answer_key:'HIDDEN'}])
  const a=projectActivityRows('ASSIGNMENT',2,[{assignment_id:12,assignment_title:'Lab 2',due_date:'2026-11-30T10:00:00'}])
  const result=projectTeachingQueue(scope,[...q,...a],Date.parse('2026-11-24T09:00:00Z'))
  assert.equal(result[0].timing,'COMING_SOON')
  assert.equal(result.find(x=>x.type==='QUIZ').route,'/instructor/quizzes/11/grading')
  assert.equal(result.find(x=>x.type==='ASSIGNMENT').route,'/offerings/2?tab=assignments&review_assignment=12')
  assert.doesNotMatch(JSON.stringify(result),/HIDDEN|answer_key/)
})
test('untrusted oversized rows and unrecognized activity types are rejected',()=>{
  assert.throws(()=>projectTeachingQueue(Array(MAX_QUEUE_OFFERINGS+1).fill({}),[]))
  assert.throws(()=>projectActivityRows('QUIZ',2,Array(151).fill({})))
  assert.throws(()=>projectActivityRows('MARK',2,[]))
  assert.equal(projectTeachingQueue([{offering_id:1}],[{id:1,offering_id:1,type:'GRADE',title:'secret'}]).length,0)
})
test('new pages have explicit role guards, no academic write routes, and real API wiring',()=>{
  const routes=src('./src/router/index.js')
  const sidebar=src('./src/components/AppShell.vue')
  const admin=src('./src/views/admin/AdminReadinessView.vue')
  const queue=src('./src/views/instructor/TeachingQueueView.vue')
  assert.match(routes,/admin\/readiness[^\n]+roles: \['ADMIN'\]/)
  assert.match(routes,/instructor\/teaching-queue[^\n]+roles: \['INSTRUCTOR'\]/)
  assert.match(sidebar,/College readiness/)
  assert.match(sidebar,/Teaching queue/)
  assert.match(admin,/api\.adminManagement\.operations\(\)/)
  assert.match(admin,/api\.adminManagement\.semesterPlanner\(\)/)
  assert.match(queue,/api\.academics\.instructorOfferings\(\)/)
  assert.match(queue,/api\.quizzes\.listOffering/)
  assert.match(queue,/api\.assignments\.listOffering/)
  assert.doesNotMatch(admin+queue,/api\.academics\.recordMark|releaseGrading\(/)
})
test('frontend queue makes at most four workers and blocks stale account response',()=>{
  const queue=src('./src/views/instructor/TeachingQueueView.vue')
  assert.match(queue,/Math\.min\(4,selectedClasses\.length\)/)
  assert.match(queue,/auth\.state\.user\?\.username!==account/)
  assert.match(queue,/Promise\.allSettled/)
})
