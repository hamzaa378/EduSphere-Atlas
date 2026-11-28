import test from 'node:test'
import assert from 'node:assert/strict'
import fs from 'node:fs'
import { pageAuthorizedResults } from './src/utils/phase29SearchPaging.js'
import { searchAuthorized } from './src/utils/phase24Search.js'
import { summarizeStudentQuizActivity } from './src/utils/phase30QuizSummary.js'

test('search renders a bounded page even with a huge result array', () => {
 const rows=Array.from({length:10000},(_,i)=>({kind:'Course',title:`Course ${i}`,detail:'section',to:'/offerings/1',hidden_mark:99}))
 const safe=searchAuthorized(rows,'Course',{limit:10000})
 assert.equal(safe.length,500)
 assert.equal(safe[0].hidden_mark,undefined)
 const page=pageAuthorizedResults(safe,50,25)
 assert.equal(page.items.length,25)
 assert.equal(page.page,20)
})
test('prepublication checklist copies aggregate counts not sensitive student data', () => {
 const source=fs.readFileSync(new URL('./src/views/instructor/QuestionBankView.vue',import.meta.url),'utf8')
 assert.match(source,/copyPublicationSummary/)
 assert.match(source,/questions:|Questions:/)
 assert.match(source,/Advisory only; no grade changes/)
 assert.match(source,/assessmentAudit=null;publicationChecked=\[\]/)
})
test('student activity summary ignores raw mark amounts', () => {
 const result=summarizeStudentQuizActivity([{marks_visible:false,marks_obtained:500,answer_review_visible:false}],[])
 assert.deepEqual(result,{submitted:1,marksVisible:0,reviewAvailable:0,appealsOpen:0})
})
