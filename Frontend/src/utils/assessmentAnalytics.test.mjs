import test from 'node:test'
import assert from 'node:assert/strict'
import { analyticsRows,analyticsCsv } from './assessmentAnalytics.js'
import { sortByComputedKey } from './tableSort.js'
const report={offering_id:1,window_days:84,truncated:{quizzes:true},note:'Read-only',quizzes:[{quiz_id:1,title:'=formula',kind:'GRADED',mean_percent:0,scored:3,bands:[3,0,0,0],suppressed:false},{quiz_id:2,title:'Practice',kind:'PRACTICE',mean_percent:99,full_credit_percent:99,bands:[0,0,0,1],suppressed:true}]}
test('analytics scope filters practice and graded separately',()=>{assert.equal(analyticsRows(report,'quizzes','PRACTICE').length,1);assert.equal(analyticsRows(report,'quizzes','ALL').length,2)})
test('analytics CSV includes report bounds, formula safety and recorded zero',()=>{const csv=analyticsCsv(report,'quizzes',analyticsRows(report,'quizzes','GRADED'));assert.match(csv,/"'=formula"/);assert.match(csv,/"Truncated","true"/);assert.match(csv,/"0","3 \/ 0 \/ 0 \/ 0"/);assert.doesNotMatch(csv,/Practice/)})
test('CSV does not disclose suppressed score statistics even if payload contains values',()=>{const csv=analyticsCsv(report,'quizzes',analyticsRows(report,'quizzes','PRACTICE'));assert.doesNotMatch(csv,/99|0 \/ 0 \/ 0 \/ 1/)})
test('unknown report section is rejected',()=>{assert.throws(()=>analyticsCsv(report,'__proto__',[]))})
test('sort computes one key per row and preserves original order for ties',()=>{const input=[{v:3,id:1},{v:1,id:2},{v:3,id:3}];let calls=0;assert.deepEqual(sortByComputedKey(input,r=>{calls++;return r.v}).map(r=>r.id),[2,1,3]);assert.equal(calls,3);assert.deepEqual(input.map(r=>r.id),[1,2,3])})
test('descending key sort stable and nonmutating',()=>{assert.deepEqual(sortByComputedKey([1,2,3,4],x=>x%2,'desc'),[1,3,2,4])})
