import test from 'node:test'
import assert from 'node:assert/strict'
import {readFileSync} from 'node:fs'
import {parseCompilerDiagnostics, outputsMatch} from './src/utils/compilerDiagnostics.js'
const read = path => readFileSync(new URL(path, import.meta.url), 'utf8')
test('Compiler diagnostics parses GCC, Go and Clang locations',()=>{
 const d=parseCompilerDiagnostics('main.cpp:12:5: error: invalid conversion\n./main.go:8:12: undefined: thing\nmain.c:2: warning: unused')
 assert.equal(d.length,3);assert.deepEqual([d[0].file,d[0].line,d[0].column],['main.cpp',12,5]);assert.equal(d[1].file,'main.go');assert.equal(d[2].severity,'warning')
})
test('Compiler diagnostics parses TypeScript, Java and Python',()=>{
 const d=parseCompilerDiagnostics('main.ts(5,8): error TS2322: bad type\nMain.java:4: error: missing symbol\nFile "main.py", line 9, in <module>')
 assert.equal(d.length,3);assert.equal(d[0].file,'main.ts');assert.equal(d[0].line,5);assert.equal(d[1].file,'Main.java');assert.equal(d[2].severity,'traceback')
})
test('Compiler diagnostics bounds output and cannot be used for script injection',()=>{
 const d=parseCompilerDiagnostics('main.py:4: error: <img src=x onerror=alert(1)>\n'.repeat(100),12)
 assert.equal(d.length,12);assert.equal(d[0].line,4);assert.ok(!('html' in d[0]));assert.ok(d[0].message.includes('<img'))
})
test('Local output comparison preserves meaningful whitespace',()=>{
 assert.equal(outputsMatch('42\r\n','42\n'),true)
 assert.equal(outputsMatch('42  ','42'),false)
 assert.equal(outputsMatch('a\n\nb','a\nb'),false)
})
test('All three coding interfaces use shared diagnostics editor',()=>{
 for (const name of ['src/views/WebStudioView.vue','src/views/student/QuizAttemptView.vue','src/components/workspace/WorkspaceAssignmentsTab.vue']) {
  assert.match(read(name), /:diagnostics=/)
 }
 assert.match(read('src/components/StudioProjectEditor.vue'),/jumpToDiagnostic/)
})
test('Scratch testing cannot access submitted/hidden test cases',()=>{
 const s=read('src/views/WebStudioView.vue')
 assert.match(s, /api\.studio\.run/);assert.match(s, /testCases\.value\.length<3/)
 assert.doesNotMatch(s,/api\.quizzes\.runCoding|api\.assignments\.submit/)
})
