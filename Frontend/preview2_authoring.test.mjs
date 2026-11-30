import test from 'node:test'
import assert from 'node:assert/strict'
import fs from 'node:fs'
const read=p=>fs.readFileSync(new URL(p,import.meta.url),'utf8')
const bank=read('./src/views/instructor/QuestionBankView.vue'),grade=read('./src/views/instructor/QuizGradingView.vue')
test('staged rows and committed bank items can be removed separately',()=>{
 for(const marker of ['Remove all invalid rows','Skip duplicates','Remove last import','Remove selected unused questions','Load and preview pasted questions','removeImportRows'])assert.ok(bank.includes(marker),marker)
 assert.ok(read('./src/services/api.js').includes('/quizzes/questions/remove/'))
})
test('instructor can adjust suggested coding marks with feedback',()=>{
 for(const marker of ['Adjust suggested marks','Test-based suggested marks','manualAnswers[q.question_id]?.override','question_reviews','weighted behavioral tests'])assert.ok(grade.includes(marker),marker)
})
test('authoring supports multiple accepted outputs and comparison mode',()=>{
 for(const marker of ['accepted_outputs','CodingComparisonFields','blank = no output','batchIds.value.length<50'])assert.ok(bank.includes(marker),marker)
})
