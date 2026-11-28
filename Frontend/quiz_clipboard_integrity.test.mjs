import test from 'node:test'
import assert from 'node:assert/strict'
import { createQuestionClipboardGuard } from './src/utils/quizClipboard.js'

test('same-question text is permitted within the window', () => {
  let time = 100
  const guard = createQuestionClipboardGuard(() => time)
  assert.equal(guard.copyFromQuestion(12, 'some answer'), true)
  assert.equal(guard.canPasteIntoQuestion(12, 'some answer'), true)
  time += 200
  assert.equal(guard.canPasteIntoQuestion('12', 'some answer'), true)
})
test('other questions and different clipboard contents are rejected', () => {
  const guard = createQuestionClipboardGuard(() => 123)
  guard.copyFromQuestion(12, 'copied')
  assert.equal(guard.canPasteIntoQuestion(13, 'copied'), false)
  assert.equal(guard.canPasteIntoQuestion(12, 'outside text'), false)
})
test('copying empty selections never enables paste', () => {
  const guard = createQuestionClipboardGuard()
  assert.equal(guard.copyFromQuestion(1, ''), false)
  assert.equal(guard.canPasteIntoQuestion(1, ''), false)
})
test('clipboard capability expires and can be cleared', () => {
  let current = 0
  const guard = createQuestionClipboardGuard(() => current)
  guard.copyFromQuestion(1, 'a')
  current = 10 * 60 * 1000 + 1
  assert.equal(guard.canPasteIntoQuestion(1, 'a'), false)
  guard.copyFromQuestion(1, 'b')
  guard.clear()
  assert.equal(guard.canPasteIntoQuestion(1, 'b'), false)
})
test('negative clock changes cannot preserve the copy allowance', () => {
  let current = 1000
  const guard = createQuestionClipboardGuard(() => current)
  guard.copyFromQuestion(1, 'a')
  current = 1
  assert.equal(guard.canPasteIntoQuestion(1, 'a'), false)
})
