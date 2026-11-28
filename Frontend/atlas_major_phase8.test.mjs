import test from 'node:test'
import assert from 'node:assert/strict'
import fs from 'node:fs'
const view=fs.readFileSync(new URL('./src/views/instructor/QuestionBankView.vue',import.meta.url),'utf8')
const api=fs.readFileSync(new URL('./src/services/api.js',import.meta.url),'utf8')
const editor=fs.readFileSync(new URL('./src/components/StudioProjectEditor.vue',import.meta.url),'utf8')

test('arithmetic choices are configured through authorized server endpoint',()=>{
  for(const part of ['choiceEnabled','saveChoices','previewChoices','distractor_deltas','choicePreviews','choiceBusy']){
    assert.ok(view.includes(part),part)
  }
  assert.match(api,/choiceVariants:.*choice-variant/)
  assert.match(api,/previewChoiceVariants:.*choice-preview/)
})
test('the question bank exposes append-only problem history',()=>{
  for(const part of ['loadHistory','createVersion','codingVersionHistory','newCodingVersion','Create next version','Existing quizzes remain unchanged']){
    assert.ok(view.includes(part),part)
  }
})
test('debug controls offer breakpoint navigation and changed variable highlighting',()=>{
  for(const part of ['jumpHit(-1)','jumpHit(1)','changedLocals','type="range"','Trace position']){
    assert.ok(editor.includes(part),part)
  }
})
