import test from 'node:test'
import assert from 'node:assert/strict'
import { readFileSync } from 'node:fs'
const src=(path)=>readFileSync(new URL(path,import.meta.url),'utf8')
const view=src('./src/components/workspace/WorkspaceAssignmentsTab.vue')
const api=src('./src/services/api.js')
const http=src('./src/services/http.js')
const catalog=JSON.parse(src('../Backend/quiz/judge/languages.json'))

test('assignment submission has text, code and file modes and no required external URL',()=>{
  assert.match(view,/submission_kind:'TEXT'/)
  assert.match(view,/value="FILE"/)
  assert.match(view,/value="CODE_ONLY"/)
  assert.match(view,/new FormData\(\)/)
  assert.doesNotMatch(view,/submitForm\.file_url/)
})
test('coding language list fails closed until assignment permission load finishes',()=>{
  assert.match(view,/codeOnly\.value\?catalog\.filter\(x=>enabledLanguages\.value\.includes\(x\.code\)\):catalog/)
  assert.match(view,/languageLoading\.value=true/)
  assert.match(view,/languageError\.value=e\.message/)
  assert.match(view,/:disabled="submitting\|\|\(codeOnly&&\(languageLoading\|\|!visibleLanguages\.length\)\)"/)
})
test('expanded language catalog is fixed, explicit and contains ten options',()=>{
  assert.deepEqual(catalog.map(l=>l.code),['python','c','cpp','javascript','typescript','java','go','ruby','php','perl'])
})
test('file submission uses FormData without setting a JSON Content-Type',()=>{
  assert.match(api,/payload instanceof FormData \? payload : j\(payload\)/)
  assert.match(http,/!\(options\.body instanceof FormData\)/)
})
test('browser code editor supports quick run and instructor test-case import/export',()=>{
  assert.match(view,/e\.ctrlKey\|\|e\.metaKey/)
  assert.match(view,/function downloadConfig\(/)
  assert.match(view,/async function importConfig\(/)
  assert.match(view,/async function loadInsights\(/)
})
