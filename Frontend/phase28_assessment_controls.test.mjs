import test from 'node:test'
import assert from 'node:assert/strict'
import {readFileSync} from 'node:fs'

const read = name => readFileSync(new URL(`./src/views/${name}`, import.meta.url),'utf8')
test('grade publication requires a separate explicit confirmation',()=>{
  const source=read('instructor/QuizGradingView.vue')
  assert.match(source, /:open="releaseConfirm"/)
  assert.match(source, /@confirm="release"/)
  assert.match(source, /@cancel="releaseConfirm=false"/)
  assert.match(source, /releaseEligible/)
  assert.doesNotMatch(source, /@click="release"/)
})
test('instructor release guard checks status and marks without automatic grade writes',()=>{
  const helper=readFileSync(new URL('./src/utils/phase28Assessment.js', import.meta.url),'utf8')
  assert.match(helper,/grading_status !== 'REVIEWED'/)
  assert.match(helper,/Number\.isFinite/)
  assert.doesNotMatch(helper,/fetch\(|request\(|localStorage/)
})
test('student filters only already-authorized attempt data',()=>{
  const source=read('student/StudentQuizAttemptsView.vue')
  assert.match(source,/v-for="attempt in visibleAttempts"/)
  assert.match(source,/filterStudentAttempts\(attempts\.value/)
  assert.match(source,/attempt\.marks_visible \?/)
  assert.doesNotMatch(source,/v-for="attempt in attempts"/)
})
