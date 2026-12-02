import test from 'node:test'
import assert from 'node:assert/strict'
import {feedbackChanges,validReviewRevision} from './src/utils/assignmentReviewBatch.js'
import {matrixCell,matrixCoverage} from './src/utils/gradebookMatrix.js'
import {readFileSync} from 'node:fs'
const rev='a'.repeat(64)
const row={assignment_id:8,submission_id:2,feedback:'new',saved_feedback:'old',review_revision:rev,practice_marks:4}
test('changed feedback carries the original review revision only',()=>assert.deepEqual(feedbackChanges([row],8),[{submission_id:2,feedback:'new',review_revision:rev}]))
test('no revision or malformed revision blocks changed feedback',()=>{for(const v of [undefined,null,'',true,'A'.repeat(64),'a'.repeat(63)])assert.throws(()=>feedbackChanges([{...row,review_revision:v}],8));assert.equal(validReviewRevision(rev),true)})
test('unchanged rows do not require a write revision',()=>assert.deepEqual(feedbackChanges([{...row,feedback:'old',review_revision:null}],8),[]))
const cells=[{component_id:1,has_mark:true,marks_obtained:0,max_marks:10},{component_id:2,has_mark:false},{component_id:3,has_mark:true,marks_obtained:11,max_marks:10}]
const components=[1,2,3].map(component_id=>({component_id,component_name:`Assessment ${component_id}`}))
test('coverage separates zero, explicit missing and invalid marks',()=>assert.deepEqual(matrixCoverage([{components:cells}],components).totals,{recorded:1,missing:1,unknown:1}))
test('absent and duplicate cells are unknown, not missing',()=>assert.deepEqual(matrixCoverage([{components:[cells[0],cells[0]]}],components).totals,{recorded:0,missing:0,unknown:3}))
test('duplicate component definitions are ambiguous rather than counted twice',()=>assert.deepEqual(matrixCoverage([{components:cells}],[components[0],components[0]]).totals,{recorded:0,missing:0,unknown:1}))
test('nondecimal numeric values are unavailable',()=>{for(const marks_obtained of [true,[],'0x1','1e0',null,Infinity])assert.equal(matrixCell({components:[{...cells[0],marks_obtained}]},1).state,'unknown')})
test('coverage includes all loaded matching rows rather than visible page',()=>assert.deepEqual(matrixCoverage(Array.from({length:30},()=>({components:cells})),components).totals,{recorded:30,missing:30,unknown:30}))
test('assignment UI wires both revisions, preserves conflicts and guards stale completions',()=>{const s=readFileSync(new URL('./src/components/workspace/WorkspaceAssignmentsTab.vue',import.meta.url),'utf8');assert.match(s,/reviewPractice.value,row.review_revision/);assert.match(s,/expected_revision:row.review_revision/);assert.match(s,/result\.review_revisions\[String\(row.submission_id\)\]/);assert.match(s,/e.status===409/);assert.match(s,/Your edits are retained/);assert.match(s,/if\(current\(\)\)handleReviewFailure\(e\)/);assert.match(s,/Reload current submission reviews/);assert.match(s,/reviewConflict.value\|\|!validReviewRevision/)})
