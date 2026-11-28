import { test } from 'node:test'
import assert from 'node:assert/strict'
import fs from 'node:fs'
import { exploreModules, moduleState, moduleProgress, nextLesson, learningSyllabusCsv } from './src/utils/learningExplorer.js'
import { appealStates, appealCounts, filterAppeals, exportAppealsCsv } from './src/utils/gradeAppealQueue.js'
import { filterNotifications, notificationKinds } from './src/utils/notificationFilters.js'
const read = p => fs.readFileSync(new URL(p,import.meta.url),'utf8')
const modules=[
  {module_id:1,title:'Foundation',status:'PUBLISHED',locked:false,description:'Basics',outcome_label:'Analyse syntax',lessons:[{lesson_id:11,title:'Introduction',body:'First exercises',completed:true},{lesson_id:12,title:'Types',body:'variables and types',completed:false}]},
  {module_id:2,title:'Advanced',status:'PUBLISHED',locked:true,description:'Protected',outcome_label:'Reason about systems',lessons:[{lesson_id:21,title:'No access',body:'Secret hidden text',completed:false}]},
  {module_id:3,title:'Instructor draft',status:'DRAFT',locked:false,lessons:[]}
]
test('course explorer filters progress and exact learning state without changing source',()=>{
  assert.equal(moduleState(modules[0]),'in-progress')
  assert.equal(moduleProgress(modules[0]).percent,50)
  assert.equal(moduleState(modules[1]),'locked')
  assert.deepEqual(exploreModules(modules,{filter:'locked'}).map(m=>m.module_id),[2])
  assert.deepEqual(exploreModules(modules,{filter:'draft',instructor:true}).map(m=>m.module_id),[3])
  assert.deepEqual(exploreModules(modules,{query:'variables'}).map(m=>m.module_id),[1])
  assert.deepEqual(exploreModules(modules,{query:'secret'}),[])
})
test('next-lesson recommendation excludes locked and unfinished drafts',()=>{
  assert.deepEqual(nextLesson(modules),{moduleId:1,moduleTitle:'Foundation',lessonId:12,lessonTitle:'Types'})
  assert.equal(nextLesson(modules.map(m=>({...m,lessons:m.lessons.map(l=>({...l,completed:true}))}))),null)
})
test('CSV export does not expose locked lesson bodies or unpublished student drafts',()=>{
  const csv=learningSyllabusCsv(modules)
  assert.match(csv,/Introduction/)
  assert.doesNotMatch(csv,/No access|Secret hidden text|Instructor draft/)
  assert.match(learningSyllabusCsv(modules,{instructor:true}),/Instructor draft/)
})
test('CSV cells neutralize spreadsheet formulas and embedded quotes',()=>{
  const csv=learningSyllabusCsv([{module_id:5,title:'=HYPERLINK("evil")',status:'PUBLISHED',lessons:[{lesson_id:1,title:'+1+2',completed:false}]}])
  assert.match(csv,/"'=HYPERLINK\(""evil""\)"/)
  assert.match(csv,/"'\+1\+2"/)
})
const appeals=[{appeal_id:1,student_name:'Ada',admission_no:'S-1',attempt_no:1,reason:'Wrong calculation',appeal_status:'OPEN'},
               {appeal_id:2,student_name:'Ben',admission_no:'S-2',attempt_no:2,reason:'=HYPERLINK("evil")',appeal_status:'REJECTED'}]
test('appeal triage filters authorized records without modifying them',()=>{
  assert.equal(appealCounts(appeals).ALL,2)
  assert.equal(appealCounts(appeals).OPEN,1)
  assert.equal(appealStates.length,6)
  assert.deepEqual(filterAppeals(appeals,{state:'OPEN',query:'ada'}).map(a=>a.appeal_id),[1])
  assert.deepEqual(filterAppeals(appeals,{state:'BOGUS'}),appeals)
})
test('private grade appeal CSV neutralizes spreadsheet injection',()=>{
  const csv=exportAppealsCsv(appeals)
  assert.match(csv,/"'=HYPERLINK\(""evil""\)"/)
  assert.equal((csv.match(/\r\n/g)||[]).length,3)
})
test('inbox local filters are bounded to already loaded account-scoped API response',()=>{
  const messages=[{notice_type:'MODULE',title:'New lesson',body:'Released',is_read:'N'},
                  {notice_type:'APPEAL',title:'Grade review',body:'Resolved',is_read:'Y'}]
  assert.deepEqual(notificationKinds(messages),['APPEAL','MODULE'])
  assert.deepEqual(filterNotifications(messages,{kind:'MODULE',unreadOnly:true}),[messages[0]])
  assert.equal(filterNotifications(messages,{query:'resolved'}).length,1)
})
test('new workflows are wired to existing authenticated routes, not browser-only mock state',()=>{
  const path=read('./src/components/workspace/WorkspaceLearningPathTab.vue')
  assert.match(path,/api\.learning\.path/)
  assert.match(path,/report\.privacy_suppressed/)
  assert.match(path,/Export syllabus CSV/)
  assert.match(path,/Bulk add lessons/)
  assert.match(path,/Preview and validate/)
  assert.match(read('./src/services/api.js'),/bulkLessons:/)
  assert.match(read('./src/views/instructor/QuizGradingView.vue'),/api\.gradeAppeals\.forQuiz/)
  assert.match(read('./src/views/instructor/QuizGradingView.vue'),/Export visible appeals CSV/)
  assert.match(read('./src/views/NotificationInboxView.vue'),/Filters search all your private messages in Oracle/)
})
