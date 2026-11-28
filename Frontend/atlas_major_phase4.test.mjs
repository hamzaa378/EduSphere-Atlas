import test from 'node:test'
import assert from 'node:assert/strict'
import { readFileSync } from 'node:fs'
import { generateNumericCases } from './src/utils/codingTestGenerator.js'
import { parseCompilerDiagnostics } from './src/utils/compilerDiagnostics.js'

const read = p=>readFileSync(new URL(p,import.meta.url),'utf8')

test('arithmetic cases are deterministic, bounded and have hidden tests',()=>{
  for(const kind of ['sum','product','maximum']){
    const first=generateNumericCases({kind,seed:123,count:8})
    assert.deepEqual(first,generateNumericCases({kind,seed:123,count:8}))
    assert.equal(first.length,8)
    assert.equal(first[0].hidden,false)
    assert.ok(first.slice(1).every(t=>t.hidden))
    for(const x of first){
      const [a,b]=x.input.trim().split(' ').map(Number)
      const expected=kind==='sum'?a+b:kind==='product'?a*b:Math.max(a,b)
      assert.equal(Number(x.expected_output.trim()),expected)
      assert.ok(Math.abs(a)<=100&&Math.abs(b)<=100)
    }
  }
})
test('invalid input cannot create unbounded test cases',()=>{
  for(const props of [{kind:'code'},{seed:-1},{count:21},{count:0},{count:1.5}])
    assert.throws(()=>generateNumericCases(props))
})
test('compiler messages show positions without HTML rendering',()=>{
  const rows=parseCompilerDiagnostics('main.c:4:8: error: missing ;\nFile "main.py", line 3\nSyntaxError: invalid syntax')
  assert.equal(rows[0].line,4)
  assert.equal(rows[0].column,8)
  assert.equal(rows[1].line,3)
  assert.equal(rows[2].severity,'error')
})
test('feature wiring uses authenticated APIs and keeps answers off student dashboard',()=>{
  assert.match(read('./src/services/api.js'),/practiceRecommendations/)
  assert.match(read('./src/services/api.js'),/cloneCodingQuestion/)
  assert.match(read('./src/views/student/StudentDashboardView.vue'),/StudioPracticeRecommendations/)
  assert.match(read('./src/views/instructor/QuestionBankView.vue'),/generateNumericCases/)
  assert.doesNotMatch(read('./src/components/StudioPracticeRecommendations.vue'),/coding_config|test_cases|correct_option/)
})
