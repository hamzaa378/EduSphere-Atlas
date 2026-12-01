import test from 'node:test'
import assert from 'node:assert/strict'
import {programmingRows, programmingCsv, programmingColumns,outcomePercent} from './programmingAnalytics.js'
import {assessmentFollowupRows, analyticsCsv} from './assessmentAnalytics.js'
const report={offering_id:2,window_days:84,note:'Recorded outcomes',truncated:{languages:true},languages:[{language:'=X',kind:'PRACTICE',versions:3,graded:3,compile_error:0,unclassified:0,compile_error_percent:0,suppressed:false},{language:'java',kind:'GRADED',versions:4,graded:123,compile_error:456,unclassified:789,compile_error_percent:99,suppressed:true}]}
test('programming report scope and dimensions are explicit',()=>{assert.equal(programmingRows(report,'languages','PRACTICE').length,1);assert.equal(programmingColumns('weekly')[0][0],'week');assert.throws(()=>programmingRows(report,'__proto__','ALL'))})
test('CSV contains formula-safe language, scope, bounds and actual zero',()=>{const csv=programmingCsv(report,'languages','PRACTICE');assert.match(csv,/"'=X"/);assert.match(csv,/"Truncated","true"/);assert.match(csv,/"3","3","0","0","0","false"/);assert.doesNotMatch(csv,/java/)})
test('CSV excludes all suppressed outcome fields',()=>{const csv=programmingCsv(report,'languages','GRADED');assert.doesNotMatch(csv,/123|456|789|99/);assert.match(csv,/"java","GRADED","4","","","","","true"/)})
test('percentage display distinguishes missing and zero',()=>{assert.equal(outcomePercent(0),'0.0%');for(const n of [null,undefined,NaN,Infinity,-1,101,'0'])assert.equal(outcomePercent(n),'—')})
test('follow-up assignment filter uses enrollment and missing submission counts',()=>{assert.deepEqual(assessmentFollowupRows([{enrolled:4,no_submission:1},{enrolled:0,no_submission:0},{enrolled:3,no_submission:0}],'assignments','MISSING_SUBMISSION'),[{enrolled:4,no_submission:1}])})
test('follow-up quiz filter uses attempts without scores',()=>{assert.deepEqual(assessmentFollowupRows([{awaiting_score:1},{awaiting_score:0}],'quizzes','MISSING_SCORE'),[{awaiting_score:1}])})
test('question filter excludes suppressed, missing and invalid means but includes zero',()=>{const rows=[{mean_percent:0},{mean_percent:49.9},{mean_percent:50},{mean_percent:10,suppressed:true},{mean_percent:null},{mean_percent:-1},{mean_percent:NaN}];assert.deepEqual(assessmentFollowupRows(rows,'questions','LOW_OBSERVED_SCORE'),rows.slice(0,2))})
test('assessment CSV includes applied follow-up filter and scope',()=>{assert.match(analyticsCsv(report,'questions',[],{kind:'GRADED',followup:'LOW_OBSERVED_SCORE'}),/"Scope","GRADED","Follow-up filter","LOW_OBSERVED_SCORE"/)})

test('private practice history remains on demand and uses scoped cancellation',async()=>{
  const {readFileSync}=await import('node:fs')
  const s=readFileSync(new URL('../components/StudioTopicTrajectory.vue',import.meta.url),'utf8')
  assert.match(s,/api\.insights\.privatePracticeHistory\(c\.offering,controller\.signal\)/)
  assert.match(s,/watch\(\(\)=>\[selected\.value,auth\.state\.user\],\(\)=>\{clearHistory\(\);load\(\)\}/)
  assert.match(s,/epoch===getAuthEpoch\(\)/);assert.match(s,/onBeforeUnmount\(\(\)=>\{clearHistory\(\);clearTopic\(\)\}\)/)
  assert.match(s,/@click="loadHistory"/)
})
test('programming report is an explicit staff load, not an initial overview request',async()=>{
  const {readFileSync}=await import('node:fs')
  const panel=readFileSync(new URL('../components/workspace/ProgrammingAnalyticsPanel.vue',import.meta.url),'utf8')
  const parent=readFileSync(new URL('../components/workspace/WorkspaceInsightsTab.vue',import.meta.url),'utf8')
  assert.match(panel,/api\.insights\.programmingReport\(offering,request\.signal\)/)
  assert.match(panel,/if\(busy\.value\|\|!\['ADMIN','INSTRUCTOR'\]/)
  assert.match(panel,/onBeforeUnmount\(reset\)/)
  assert.doesNotMatch(parent,/panel\(api\.insights\.programmingReport/)
})
