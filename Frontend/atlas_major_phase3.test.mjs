import test from 'node:test'
import assert from 'node:assert/strict'
import { readFileSync } from 'node:fs'
import {normalizeSchedule, dueSoon,reminderCandidates,reminderKey} from './src/utils/deadlineReminders.js'
import {buildIcs} from './src/utils/studioExtras.js'
const src = file=>readFileSync(new URL(file,import.meta.url),'utf8')
const now=new Date('2026-11-07T12:00:00+05:30')
const events=[
  {id:'ASSIGNMENT:2',kind:'ASSIGNMENT',title:'Write code',at:'2026-11-08T10:00:00+05:30',offering_id:3,course_code:'CS101'},
  {id:'QUIZ_CLOSE:4',kind:'QUIZ_CLOSE',title:'Practice quiz',at:'2026-11-07T21:00:00+05:30',offering_id:3,course_code:'CS101'},
]
test('deadline calendar keeps authorized event data and sorts using ISO offsets',()=>{
  const out=normalizeSchedule(events,now)
  assert.deepEqual(out.map(e=>e.id),['QUIZ_CLOSE:4','ASSIGNMENT:2'])
  assert.match(out[0].to,/^\/offerings\/3\?tab=quizzes$/)
  assert.equal(out[1].course,'CS101')
})
test('date parsing rejects invalid and unknown events and invalid course ids',()=>{
  const bad=normalizeSchedule([
    {...events[0],kind:'HIDDEN_ANSWER'},
    {...events[0],at:'invalid'},
    {...events[0],offering_id:'abc'},
    {...events[0],offering_id:0},
    ...events,
  ],now)
  assert.equal(bad.length,2)
})
test('reminders only select due in next 24 hours and ignore all-day entries',()=>{
  const list=normalizeSchedule(events,now)
  assert.deepEqual(dueSoon(list,now).map(x=>x.id),['QUIZ_CLOSE:4','ASSIGNMENT:2'])
  const first=reminderCandidates(list,new Set([reminderKey(list[0])]),now)
  assert.deepEqual(first.map(x=>x.id),['ASSIGNMENT:2'])
  assert.equal(dueSoon([...list,{...list[0],all_day:true}],now).length,2)
})
test('calendar UID follows activity, not its array position',()=>{
  const list=normalizeSchedule(events,now)
  const a=buildIcs(list),b=buildIcs(list.toReversed())
  const uids=ics=>ics.split('\r\n').filter(s=>s.startsWith('UID:')).sort()
  assert.deepEqual(uids(a),uids(b))
  assert.match(a,/BEGIN:VCALENDAR/)
  assert.match(a,/END:VCALENDAR/)
})
test('course analytics/integrity API is authenticated and does not expose student answer keys',()=>{
  const api=src('./src/services/api.js')
  const routes=src('../Backend/insights/urls.py')
  const views=src('../Backend/insights/views.py')
  assert.match(api,/insights:\s*\{/)
  assert.match(views,/LMSJWTAuthentication/)
  assert.match(views,/permission_classes = \[IsAcademicPrincipal\]/)
  assert.match(views,/no-store/)
  assert.match(routes,/offerings\/<int:offering_id>\/integrity/)
  assert.doesNotMatch(views,/answer_key|correct_option|coding_config/i)
})
test('instructor-only UI includes manual review caveats and navigation',()=>{
  const ui=src('./src/components/workspace/WorkspaceInsightsTab.vue')
  const workspace=src('./src/views/OfferingWorkspaceView.vue')
  assert.match(workspace,/isInstructor\.value \|\| isAdmin\.value/)
  assert.match(workspace,/\['insights','Insights & integrity'/)
  assert.match(ui,/not proof of misconduct/)
  assert.match(ui,/Promise\.allSettled/)
  assert.doesNotMatch(ui,/v-html|answer_key/)
})
test('deadline radar uses one scoped schedule API and does not trust client course ids',()=>{
  const radar=src('./src/components/StudioDeadlineRadar.vue')
  assert.match(radar,/api\.insights\.schedule\(\)/)
  assert.match(radar,/Notification\.requestPermission\(\)/)
  assert.match(radar,/clearInterval\(timer\)/)
  assert.doesNotMatch(radar,/api\.assignments\.listOffering|api\.quizzes\.listOffering/)
})

test('date-only exam export preserves institutional calendar day and next-day end',()=>{
  const event={id:'EXAM:8',kind:'EXAM',name:'Final exam',at:'2026-11-13T00:00:00+05:30',course:'CS101',all_day:true}
  const calendar=buildIcs([event])
  assert.match(calendar,/DTSTART;VALUE=DATE:20261113/)
  assert.match(calendar,/DTEND;VALUE=DATE:20261114/)
})
test('Migration 12 explicitly permits instructor coding config edits after live privilege gap',()=>{
  const sql=src('../Database/install.sql').split('-- BEGIN INSTALL SECTION: 12_database_stored_assignments.sql\n')[1].split('-- END INSTALL SECTION: 12_database_stored_assignments.sql')[0]
  assert.match(sql,/GRANT UPDATE \(CODING_CONFIG\) ON ASSIGNMENT TO EDUSPHERE_APP/)
  assert.doesNotMatch(sql,/CREATE TABLE/i)
})
