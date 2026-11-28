import test from 'node:test'
import assert from 'node:assert/strict'
import {readFileSync} from 'node:fs'
import {taskTiming,taskRows,progressLabel} from './src/utils/phase55Tasks.js'
import {normalizeSchedule} from './src/utils/deadlineReminders.js'
const now=Date.parse('2026-11-27T10:00:00Z')
const a={kind:'ASSIGNMENT',name:'Database project',course:'CS',at:'2026-11-27T09:00:00Z',progress:'NO_SUBMISSION_RECORDED'}
const q={kind:'QUIZ_CLOSE',name:'Quiz',course:'CS',at:'2026-11-27T11:00:00Z',progress:'SUBMISSION_RECORDED'}
const e={kind:'EXAM',name:'Exam',course:'MA',at:'2026-11-27T00:00:00+05:30',all_day:true,progress:'SCHEDULE_ONLY'}
test('timed activity buckets distinguish past and next 24 hours',()=>{assert.equal(taskTiming(a,now),'PAST');assert.equal(taskTiming(q,now),'TODAY');assert.equal(taskTiming({...q,at:'2026-12-01T00:00:00Z'},now),'UPCOMING')})
test('date only exam uses institutional day',()=>{assert.equal(taskTiming(e,now,'Asia/Kolkata'),'TODAY');assert.equal(taskTiming(e,Date.parse('2026-11-27T19:00:00Z'),'Asia/Kolkata'),'PAST')})
test('unknown date or zone is not a deadline',()=>{assert.equal(taskTiming({...e,at:'bad'},now),'UNKNOWN');assert.equal(taskTiming(e,now,'invalid-zone'),'UNKNOWN')})
test('filter by event kind, evidence and timing',()=>{assert.equal(taskRows([a,q,e],{kind:'QUIZ',progress:'SUBMISSION_RECORDED',timing:'TODAY',now}).length,1);assert.equal(taskRows([a,q,e],{kind:'EXAM',progress:'SUBMISSION_RECORDED',now}).length,0)})
test('search filters by activity or course',()=>{assert.equal(taskRows([a,q,e],{search:'database',now}).length,1);assert.equal(taskRows([a,q,e],{search:'cs',now}).length,2)})
test('schedule preserves safe evidence fields and unknown fallback',()=>{const base={kind:'ASSIGNMENT',id:'ASSIGNMENT:1',title:'Title',at:q.at,offering_id:4,progress:'SUBMISSION_RECORDED',is_practice:true};const [x]=normalizeSchedule([base],new Date(now));assert.equal(x.progress,'SUBMISSION_RECORDED');assert.equal(x.is_practice,true);assert.equal(normalizeSchedule([{...base,progress:'BAD'}],new Date(now))[0].progress,'UNKNOWN');assert.match(progressLabel.SUBMISSION_RECORDED,/recorded/i)})
test('dashboard uses one existing schedule request and guards account epoch',()=>{const s=readFileSync(new URL('./src/components/StudioDeadlineRadar.vue',import.meta.url),'utf8');assert.equal((s.match(/api\.insights\.schedule\(\)/g)||[]).length,1);assert.match(s,/epoch!==getAuthEpoch\(\)/);assert.match(s,/showAll/);assert.match(s,/progressLabel/);assert.doesNotMatch(s,/v-html/)})
test('teaching queue uses selected classes and abandons stale workers',()=>{const s=readFileSync(new URL('./src/views/instructor/TeachingQueueView.vue',import.meta.url),'utf8');assert.match(s,/Math\.min\(4,selectedClasses\.length\)/);assert.match(s,/watch\(term,load\)/);assert.match(s,/epoch!==getAuthEpoch\(\)/);assert.match(s,/onUnmounted/);assert.match(s,/timing\.value/)})
