import { test } from 'node:test'
import assert from 'node:assert/strict'
import fs from 'node:fs'
import path from 'node:path'
import { importStudyTasks,exportStudyTasks,normalizeTask } from './src/utils/studyPlanner.js'
import { buildIcs,workloadByDay } from './src/utils/studioExtras.js'
import { futureActivities,dueLabel } from './src/utils/deadlineRadar.js'
const root='src'
const read=(p)=>fs.readFileSync(path.join(root,p),'utf8')
test('planner export/import roundtrip preserves valid tasks',()=>{
 const a=[{id:'x',title:'Practice arrays',date:'2026-11-10',done:false},{id:'y',title:'Read notes',date:'',done:true}]
 const r=importStudyTasks(exportStudyTasks(a))
 assert.equal(r.added,2);assert.deepEqual(r.tasks,a)
})
test('planner import merges without repeating existing tasks',()=>{
 const a=[{id:'x',title:'Work',date:'',done:false}]
 const raw=JSON.stringify({format:'edusphere-study-tasks-v1',tasks:[{id:'x',title:'Duplicate'}, {id:'y',title:'New'}]})
 const r=importStudyTasks(raw,a);assert.equal(r.added,1);assert.equal(r.tasks.length,2)
})
test('planner import rejects other formats and excessive task count',()=>{
 assert.throws(()=>importStudyTasks('not json'),/valid JSON/)
 assert.throws(()=>importStudyTasks(JSON.stringify({tasks:[]})),/backup/)
 assert.throws(()=>importStudyTasks(JSON.stringify({format:'edusphere-study-tasks-v1',tasks:Array(101).fill({title:'test'})})),/maximum/)
})
test('planner sanitizes text and malformed dates',()=>{
 assert.deepEqual(normalizeTask({id:'b',title:'  Do study   ',date:'wrong',done:'yes'},'b'),{id:'b',title:'Do study',date:'',done:false})
 assert.equal(normalizeTask({title:''},'x'),null)
})
test('iCalendar export escapes user-controlled event fields',()=>{
 const s=buildIcs([{kind:'Quiz',name:'Intro; revise, now\nnext line',at:'2026-11-10T12:30:00Z',course:'ABC\\12'}])
 assert.match(s,/BEGIN:VCALENDAR/);assert.match(s,/BEGIN:VEVENT/);assert.match(s,/Intro\\; revise\\, now\\nnext line/);assert.match(s,/ABC\\\\12/);assert.match(s,/END:VCALENDAR/)
})
test('seven-day workload uses only supplied schedule dates',()=>{
 const r=workloadByDay([{at:'2026-11-10T12:00:00Z'},{at:'2026-11-10T14:00:00Z'}],new Date(2026,10,10))
 assert.equal(r.length,7)
 assert.equal(r[0].count,2)
 assert.equal(r[1].count,0)
})
test('deadlines produce navigable offering/quiz links',()=>{
 const r=futureActivities([{assignment_id:4,assignment_title:'Study',offering_id:7,due_date:'2026-11-10T12:00:00Z'}],[{quiz_id:9,quiz_title:'Practice',close_at:'2026-11-11T12:00:00Z'}],[],new Date('2026-11-01'))
 assert.equal(r.length,2);assert.equal(r[0].to,'/offerings/7');assert.equal(r[1].to,'/student/quizzes/9')
})
test('new pages expose functional commands and notes',()=>{
 assert.match(read('components/AppShell.vue'),/toggleTheme/);assert.match(read('components/AppShell.vue'),/toggleDensity/)
 assert.match(read('components/AppShell.vue'),/StudioCommandPalette/)
 assert.match(read('components/StudioFocusTimer.vue'),/clearInterval/)
 assert.match(read('views/OfferingWorkspaceView.vue'),/StudioCourseNotes/)
 assert.match(read('components/StudioStudyPlanner.vue'),/importTasks/)
 assert.match(read('components/StudioDeadlineRadar.vue'),/exportCalendar/)
})
test('quiz flags are local and clear on submission',()=>{
 const quiz=read('views/student/QuizAttemptView.vue')
 assert.match(quiz,/sessionStorage.setItem\(flagKey\.value/)
 assert.match(quiz,/sessionStorage.removeItem\(flagKey\.value\)/)
 assert.match(quiz,/focusMode/)
})
