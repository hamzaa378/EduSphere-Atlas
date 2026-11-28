import test from 'node:test'
import assert from 'node:assert/strict'
import {readFileSync} from 'node:fs'
import {fileURLToPath} from 'node:url'
import path from 'node:path'
import {RUNTIME_LIBRARY_GUIDE,TEACHING_PROBES,libraryProbe} from './src/utils/languageLibraries.js'
const root=path.dirname(fileURLToPath(import.meta.url))
const studio=readFileSync(path.join(root,'src/views/WebStudioView.vue'),'utf8')
const view=readFileSync(path.join(root,'../Backend/quiz/views.py'),'utf8')
const judge=readFileSync(path.join(root,'../Backend/quiz/coding_judge.py'),'utf8')
test('all ten languages have fixed standard and optional library checks',()=>{
  const expected=['python','c','cpp','java','go','javascript','typescript','ruby','php','perl']
  assert.deepEqual(Object.keys(RUNTIME_LIBRARY_GUIDE).sort(),expected.sort())
  for(const language of expected){
    assert.ok(libraryProbe(language,'standard').length>15)
    assert.ok(libraryProbe(language,'teaching-libraries').length>15)
    assert.ok(Object.hasOwn(TEACHING_PROBES,language))
  }
})
test('only Python can choose the data science profile',()=>{
  assert.match(libraryProbe('python','data-science'),/sklearn/)
  assert.throws(()=>libraryProbe('cpp','data-science'),/Python-only/)
  assert.throws(()=>libraryProbe('python','not-a-profile'),/Unsupported/)
})
test('student only selects fixed runtime profile, server chooses an image',()=>{
  assert.match(studio,/runtime_profile:runtimeProfile.value/)
  assert.match(studio,/checkInstalledLibraries/)
  assert.match(studio,/Teaching libraries \(optional\)/)
  assert.match(view,/runtime_profile=profile/)
  assert.match(view,/throttle_classes = \[PrincipalJudgeThrottle\]/)
  assert.match(judge,/select_scratch_runtime\(language, settings, runtime_profile\)/)
  assert.doesNotMatch(studio,/docker\s+run|pip\s+install|npm\s+install\s+--/)
})
