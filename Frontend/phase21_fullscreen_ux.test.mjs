import test from 'node:test'
import assert from 'node:assert/strict'
import fs from 'node:fs'
import { parse, compileScript, compileTemplate } from '@vue/compiler-sfc'

const source = name => fs.readFileSync(new URL(name, import.meta.url), 'utf8')

test('Web Studio keeps editor and results mounted when changing layouts and supports native fullscreen with fallback', () => {
  const text = source('./src/views/WebStudioView.vue')
  assert.match(text, /useWorkspaceFullscreen\(\)/)
  assert.match(text, /v-show="viewMode!==\'output\'"/)
  assert.match(text, /v-show="viewMode!==\'editor\'"/)
  assert.match(text, /ide-immersive/)
  assert.match(text, /aria-label="Editor split percentage"/)
  assert.match(text, /overflow:auto/)
})

test('Student quiz fullscreen retains save status, time remaining, question navigator and submit', () => {
  const text = source('./src/views/student/QuizAttemptView.vue')
  assert.match(text, /ref="fullscreenTarget" class="quiz-workspace"/)
  assert.match(text, /quiz-status-bar/)
  assert.match(text, /quiz-nav-panel/)
  assert.match(text, /autosav/i)
  assert.match(text, /Submit quiz attempt/)
  assert.match(text, /Fullscreen assessment/)
  assert.match(text, /quiz-immersive .quiz-status-bar\{position:sticky/)
})

test('Shared coding editor can expand in Web Studio, quizzes and assignment submissions', () => {
  const editor = source('./src/components/StudioProjectEditor.vue')
  const quiz = source('./src/views/student/QuizAttemptView.vue')
  const assignment = source('./src/components/workspace/WorkspaceAssignmentsTab.vue')
  assert.match(editor, /atlas-editor--fullscreen/)
  assert.match(editor, /fullscreenStatus/)
  assert.match(editor, /expanded=!expanded/)
  assert.match(quiz, /Quiz timer:.*timeLabel/)
  assert.match(assignment, /fullscreen-status="Coding assignment:/)
})

test('Instructor question authoring includes preview, templates and readiness hints', () => {
  const text = source('./src/views/instructor/QuestionBankView.vue')
  assert.match(text, /const authorTemplates=/)
  assert.match(text, /const composerProblems=computed/)
  assert.match(text, /bank-author-preview/)
  assert.match(text, /aria-label="Question bank sections"/)
  assert.match(text, /id="bank-import"/)
  assert.match(text, /id="bank-library"/)
})

test('All updated Vue SFC scripts and templates compile in isolation', () => {
  const names = [
    './src/views/WebStudioView.vue', './src/views/student/QuizAttemptView.vue',
    './src/components/StudioProjectEditor.vue',
    './src/components/workspace/WorkspaceAssignmentsTab.vue',
    './src/views/instructor/QuestionBankView.vue',
  ]
  for (const name of names) {
    const filename = new URL(name, import.meta.url).pathname
    const { descriptor, errors } = parse(source(name), { filename })
    assert.deepEqual(errors, [], `${name} parse`)
    assert.doesNotThrow(() => compileScript(descriptor, { id: filename }), `${name} script`)
    const template = compileTemplate({ id: filename, source: descriptor.template.content, filename })
    assert.deepEqual(template.errors, [], `${name} template`)
  }
})
