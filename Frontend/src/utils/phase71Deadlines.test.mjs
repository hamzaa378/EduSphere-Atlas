import test from 'node:test'
import assert from 'node:assert/strict'
import { normalizeSchedule, reminderKey } from './deadlineReminders.js'
const event={id:'ASSIGNMENT:1',title:'Work',kind:'ASSIGNMENT',offering_id:4,course_code:'CS1',at:'2026-12-20T10:00:00+05:30',class_due_at:'2026-12-01T10:00:00+05:30',individual_extension:true}
test('individual extension remains visible and reminder identity uses effective time',()=>{
 const row=normalizeSchedule([event],new Date('2026-12-15T00:00:00Z'))[0]
 assert.equal(row.at,event.at);assert.equal(row.individual_extension,true);assert.equal(reminderKey(row),`ASSIGNMENT:1:${event.at}`)
})
test('missing or nonboolean extension is not marked',()=>{
 assert.equal(normalizeSchedule([{...event,individual_extension:'true'}],new Date('2026-12-15T00:00:00Z'))[0].individual_extension,false)
})
