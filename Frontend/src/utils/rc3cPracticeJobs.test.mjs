import {test} from 'node:test'
import assert from 'node:assert/strict'
import {readFileSync} from 'node:fs'
const read=p=>readFileSync(new URL(p,import.meta.url),'utf8')
const panel=read('../components/PracticeJobPanel.vue'),studio=read('../views/WebStudioView.vue'),api=read('../services/api.js')
test('practice queue uses authenticated API and never transmits client image or official marks',()=>{
 assert.match(api,/\/quizzes\/studio\/jobs\//);assert.match(studio,/return \{language:language.value,code:singleFile.value\?source.value:encodeProject/);assert.match(studio,/runtimeProfile==='standard'/);assert.doesNotMatch(panel,/localStorage|sessionStorage|v-html/)
})
test('practice submission snapshots reuse one request identifier on retry',()=>{
 assert.match(panel,/if\(!retry\).*pending.value=\{\.\.\.snapshot,request_id:crypto.randomUUID\(\)\}/);assert.match(panel,/api.studio.enqueue\(pending.value\)/);assert.match(panel,/pending.value=null;message.value=/)
})
test('private practice response discarded on account changes and unmount',()=>{
 assert.match(panel,/getAuthEpoch\(\)===ownerEpoch/);assert.match(panel,/ticket===generation&&current\(\)/);assert.match(panel,/watch\(owner,reset/);assert.match(panel,/onUnmounted\(reset\)/);assert.match(panel,/\{\{selected.result.stdout/)
})
test('queued-only cancellation and no automatic polling or retry',()=>{
 assert.match(panel,/job.state==='QUEUED'/);assert.match(panel,/window.confirm\('Cancel this queued practice job/);assert.doesNotMatch(panel,/setInterval|setTimeout/);assert.match(panel,/aria-live="polite"/)
})
