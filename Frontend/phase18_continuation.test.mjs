import {test} from 'node:test'
import assert from 'node:assert/strict'
import fs from 'node:fs'
const read=p=>fs.readFileSync(new URL(p,import.meta.url),'utf8')

test('course builder exposes module copies and draft lesson ordering',()=>{
  const api=read('./src/services/api.js')
  const view=read('./src/components/workspace/WorkspaceLearningPathTab.vue')
  for(const endpoint of ['/clone/','/lesson-order/'])assert.ok(api.includes(endpoint),endpoint)
  assert.ok(view.includes('cloneModule(module)'))
  assert.ok(view.includes('reorderLessons(module.module_id,next)'))
  assert.ok(view.includes("module.status==='DRAFT'"))
})

test('notification inbox loads server-filtered cursor pages',()=>{
  const api=read('./src/services/api.js')
  const inbox=read('./src/views/NotificationInboxView.vue')
  for(const name of ['unread_only','before_id','limit']) assert.ok(api.includes(name),name)
  assert.ok(inbox.includes('loadMore()'))
  assert.ok(inbox.includes('Load older notifications'))
  assert.ok(inbox.includes('watch(onlyUnread, load)'))
})

test('question import previews duplicates and requires confirmation on commit',()=>{
  const bank=read('./src/views/instructor/QuestionBankView.vue')
  assert.ok(bank.includes('importPreview.duplicates.length'))
  assert.ok(bank.includes('acknowledge_duplicates:collisions>0'))
  assert.ok(bank.includes('Download MCQ CSV template'))
})
