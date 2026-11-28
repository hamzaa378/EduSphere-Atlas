import test from 'node:test'
import assert from 'node:assert/strict'
import {stripTrailingWhitespace} from './src/utils/sourceCleanup.js'
test('cleans trailing spaces and normalizes line endings, preserving indent',()=>{
  assert.equal(stripTrailingWhitespace('  if (x) { \r\n    run();\t\r\n  }\r\n'),'  if (x) {\n    run();\n  }\n')
})
test('does not change non-whitespace syntax and is bounded',()=>{
  assert.equal(stripTrailingWhitespace('print("hello")\n'), 'print("hello")\n')
  assert.throws(()=>stripTrailingWhitespace('x'.repeat(40001)),/size/)
  assert.throws(()=>stripTrailingWhitespace(null),/size/)
})
