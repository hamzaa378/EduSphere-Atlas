import test from 'node:test'
import assert from 'node:assert/strict'
import fs from 'node:fs'
import {buildIcs} from './src/utils/studioExtras.js'

const read = (path) => fs.readFileSync(new URL(path, import.meta.url),'utf8')
test('calendar import carries alerts for timed activities',()=>{
  const event={id:'QUIZ_CLOSE:165',kind:'QUIZ_CLOSE',name:'Review, quiz',course:'CS101',at:'2026-11-10T17:00:00+05:30'}
  const out=buildIcs([event],'EduSphere',{reminders:true})
  assert.match(out,/BEGIN:VALARM\r\nACTION:DISPLAY/)
  assert.match(out,/TRIGGER:-PT1440M/)
  assert.match(out,/TRIGGER:-PT60M/)
  assert.match(out,/SUMMARY:QUIZ_CLOSE - Review\\, quiz/)
  assert.equal((out.match(/BEGIN:VALARM/g)||[]).length,2)
  assert.match(out,/UID:edusphere-QUIZ_CLOSE%3A165@local/)
})
test('regular calendar export retains opt-in semantics',()=>{
  const out=buildIcs([{id:'ASSIGNMENT:1',kind:'ASSIGNMENT',name:'A',course:'CS',at:'2026-11-10T17:00:00+05:30'}])
  assert.equal((out.match(/BEGIN:VALARM/g)||[]).length,0)
})
test('assignment reference validator is visible only to instructors and never on student form',()=>{
  const file=read('./src/components/workspace/WorkspaceAssignmentsTab.vue')
  assert.match(file,/v-if="row\.submission_mode==='CODE_ONLY'"[^>]*@click="openReferencePreflight/)
  assert.match(file,/v-if="isInstructor&&referenceAssignment"/)
  assert.match(file,/preflightReference\(/)
})
test('language catalog supports ninth language in instructor and student lists',()=>{
  assert.match(read('./src/views/instructor/QuestionBankView.vue'),/value:'perl'/)
  assert.match(read('./src/components/workspace/WorkspaceAssignmentsTab.vue'),/perl:'my \$n/)
})

test('quiz reference check uses instructor question-bank UI and its own server API',()=>{
  const view=read('./src/views/instructor/QuestionBankView.vue')
  const api=read('./src/services/api.js')
  assert.match(view,/Validate reference against all tests/)
  assert.match(view,/preflightCodingQuestion\(/)
  assert.match(api,/questions\/\$\{encodeURIComponent\(id\)\}\/judge\/preflight\//)
})
