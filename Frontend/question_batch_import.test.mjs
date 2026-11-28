import test from 'node:test'
import assert from 'node:assert/strict'
import {parseQuestionImport, parseQuotedCsv, exampleQuestionImport,exampleQuestionCsv} from './src/utils/questionBatchImport.js'

test('Quoted CSV handles commas, double quotes and newlines',()=>{
  const r=parseQuotedCsv('name,answer\r\n"A, B","a ""quote"""\r\n')
  assert.deepEqual(r,[['name','answer'],['A, B','a "quote"']])
})
test('CSV creates a single correct choice',()=>{
  const data=parseQuestionImport('batch.csv','question_text,topic,option_a,option_b,option_c,option_d,correct_option\n"One, two?",Algebra,1,2,3,4,B')
  assert.equal(data.questions[0].options[1].correct,true)
  assert.equal(data.questions[0].question_text,'One, two?')
})
test('Reject malformed CSV headers, insufficient rows and invalid answers',()=>{
  assert.throws(()=>parseQuestionImport('x.csv','a,b\nc,d'),/headers/)
  assert.throws(()=>parseQuestionImport('x.csv','question_text,topic,option_a,option_b,option_c,option_d,correct_option\na,b,c,d,e,f,Z'),/correct_option/)
  assert.throws(()=>parseQuestionImport('x.json','[]'),/1–50/)
})
test('JSON example includes coding configuration',()=>{
  const batch=parseQuestionImport('sample.json',exampleQuestionImport())
  assert.equal(batch.questions.length,2)
  assert.equal(batch.questions[1].question_type,'CODING')
})
test('Reject oversized and unclosed quoted inputs',()=>{
  assert.throws(()=>parseQuestionImport('x.json',' '.repeat(250001)),/250 KB/)
  assert.throws(()=>parseQuotedCsv('name\n"unfinished'),/unclosed/)
})

test('downloadable CSV template round-trips through import parser',()=>{
  const batch=parseQuestionImport('template.csv',exampleQuestionCsv())
  assert.equal(batch.questions.length,2)
  assert.equal(batch.questions[0].question_type,'MCQ_SINGLE')
  assert.equal(batch.questions[0].options[1].correct,true)
  assert.equal(batch.questions[1].options[2].correct,true)
})
