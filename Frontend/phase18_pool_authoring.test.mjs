import {test} from 'node:test'
import assert from 'node:assert/strict'
import fs from 'node:fs'
import {cleanPreset} from './src/utils/assessmentPresets.js'
const read=path=>fs.readFileSync(new URL(path,import.meta.url),'utf8')
test('instructor quiz presets preserve variable draw count up to 500',()=>{
 const ok=cleanPreset('quiz',{quiz_title:'Review',question_draw_count:375})
 assert.equal(ok.question_draw_count,375)
 assert.equal(cleanPreset('quiz',{question_draw_count:501}).question_draw_count,null)
})
test('quiz pool manager exposes draw edits and detach through instructor-only controls',()=>{
 const ui=read('./src/components/workspace/WorkspaceQuizzesTab.vue')
 assert.match(ui,/v-if="isInstructor && \(poolState/)
 assert.ok(ui.includes('setPoolDraw(')&&ui.includes('detachPoolQuestion('))
 assert.ok(ui.includes('poolState.has_attempts'))
})
test('one-step authoring sends validated options and coding configuration',()=>{
 const ui=read('./src/views/instructor/QuestionBankView.vue')
 assert.ok(ui.includes('payload.options=options'))
 assert.ok(ui.includes('payload.coding_config='))
 assert.ok(ui.includes('Select at least one programming language'))
})
test('quiz API includes pool reads, writes and deletes',()=>{
 const api=read('./src/services/api.js')
 for(const name of ['pool: (id)','setPoolDraw: (id, count)','detachPoolQuestion: (id,qid)'])assert.ok(api.includes(name))
})
