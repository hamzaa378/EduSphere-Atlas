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
  assert.equal(batch.questions.length,10)
  assert.equal(new Set(batch.questions.map(q=>q.question_type)).size,10)
  assert.equal(batch.questions.find(q=>q.question_type==='CODING').coding_config.languages[0],'python')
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

test('flexible headers and two-option / multiple-answer / true-false rows',()=>{
 const {questions}=parseQuestionImport('mixed.csv','correct_option,option_c,question_text,option_a,option_b\nA;C,Three,Pick two,One,Two\nA,,Two choices,One,Two\nFALSE,,Sun rises in west,,')
 assert.equal(questions[0].question_type,'MCQ_MULTI');assert.deepEqual(questions[0].options.map(x=>x.correct),[true,false,true])
 assert.equal(questions[1].options.length,2);assert.equal(questions[2].question_type,'TRUE_FALSE');assert.equal(questions[2].true_false_correct,'NO')
})
test('interactive import preserves valid rows around invalid rows',()=>{
 const {questions}=parseQuestionImport('mixed.csv','question_text,option_a,option_b,correct_option\nValid,one,two,A\nWrong,one,two,Z\nAnother,one,two,B',{allowInvalidRows:true})
 assert.equal(questions.length,3);assert.ok(questions[1].import_row_error);assert.equal(questions[2].options[1].correct,true)
})
