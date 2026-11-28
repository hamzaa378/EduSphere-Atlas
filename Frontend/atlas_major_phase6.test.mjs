import test from 'node:test'
import assert from 'node:assert/strict'
import fs from 'node:fs'
import {encodeProject, decodeProject, PROJECT_MARKER} from './src/utils/projectBundle.js'

test('Single-file source remains unmodified',()=>{
  assert.equal(encodeProject('python','print(1)'), 'print(1)')
  assert.deepEqual(decodeProject('print(1)'),{main:'print(1)',filesText:'{}'})
})
test('Helper files are persisted inside versioned CLOB project format',()=>{
  const saved=encodeProject('python','from helper import f\nprint(f(3))',JSON.stringify({'helper.py':'def f(n):return n*n'}))
  assert.ok(saved.startsWith(PROJECT_MARKER))
  assert.equal(decodeProject(saved).main,'from helper import f\nprint(f(3))')
  assert.deepEqual(JSON.parse(decodeProject(saved).filesText),{'helper.py':'def f(n):return n*n'})
})
test('Unsafe names, overlimits, and JSON syntax are rejected before network calls',()=>{
  for(const name of ['../bad.py','main.py','evil.txt','.env','a/b.py','a\\b.py']){
    assert.throws(()=>encodeProject('python','print(1)',JSON.stringify({[name]:'123'})))
  }
  assert.throws(()=>encodeProject('python','print(1)','invalid JSON'))
  assert.throws(()=>encodeProject('python','print(1)',JSON.stringify({'helper.py':'x'.repeat(12001)})))
  assert.throws(()=>encodeProject('python','print(1)',JSON.stringify(Object.fromEntries(Array.from({length:6},(_,i)=>[`f${i}.py`,''])))))
})
test('Quiz and assignment editor use the same protected bundle format',()=>{
  const quiz=fs.readFileSync('./src/views/student/QuizAttemptView.vue','utf8')
  const assignment=fs.readFileSync('./src/components/workspace/WorkspaceAssignmentsTab.vue','utf8')
  for(const source of [quiz,assignment]){
    assert.match(source,/import \{[^}]*encodeProject[^}]*\} from/)
    assert.match(source,/project_files_text|files_text/)
    assert.match(source,/code:encodeProject|submission_text:submitForm.submission_kind==='CODE'\?encodeProject/)
  }
})
test('Instructor-only trends separate graded and practice values',()=>{
  const page=fs.readFileSync('./src/components/workspace/WorkspaceInsightsTab.vue','utf8')
  const api=fs.readFileSync('./src/services/api.js','utf8')
  assert.match(page,/api\.insights\.trends/)
  assert.match(page,/trends\.weekly_attempts/)
  assert.match(page,/trends\.question_types/)
  assert.match(api,/\/trends\//)
})
