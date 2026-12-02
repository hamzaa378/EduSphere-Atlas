import test from 'node:test'
import assert from 'node:assert/strict'
import {feedbackChanges,nextCriterionId,rubricScorePreview,reusableRubric} from './src/utils/assignmentReviewBatch.js'
import {matrixCell,matrixPage} from './src/utils/gradebookMatrix.js'
import {readFileSync} from 'node:fs'
const row=(id,feedback,saved_feedback='old',assignment_id=8)=>({submission_id:id,assignment_id,feedback,saved_feedback,practice_marks:9,rubric_scores:{a:2},review_revision:'a'.repeat(64)})
test('batch includes only changed feedback and never marks',()=>assert.deepEqual(feedbackChanges([row(1,'old'),row(2,'new'),row(3,'')],8),[{submission_id:2,feedback:'new',review_revision:'a'.repeat(64)},{submission_id:3,feedback:'',review_revision:'a'.repeat(64)}]))
test('batch rejects duplicate and wrong assignment IDs',()=>{assert.throws(()=>feedbackChanges([row(1,'a'),row(1,'b')],8));assert.throws(()=>feedbackChanges([row(1,'a','old',9)],8))})
test('batch rejects oversized feedback',()=>assert.throws(()=>feedbackChanges([row(1,'x'.repeat(1001))],8)))
test('criterion IDs do not collide after deletion',()=>assert.equal(nextCriterionId([{id:'criterion_1'},{id:'criterion_3'}]),'criterion_2'))
const criteria=[{id:'a',max_points:5},{id:'b',max_points:3}]
test('preview supports zero and exact hundredths',()=>assert.deepEqual(rubricScorePreview(criteria,{a:0,b:'2.35'}),{valid:true,total:2.35}))
test('preview blocks missing, excess and overly precise scores',()=>{for(const s of [{a:'',b:2},{a:6,b:2},{a:1.001,b:0},{a:0}])assert.equal(rubricScorePreview(criteria,s).valid,false)})
test('matrix recorded zero distinct from missing',()=>{const r={components:[{component_id:1,has_mark:true,marks_obtained:'0',max_marks:'10'},{component_id:2,has_mark:false}]};assert.deepEqual(matrixCell(r,1),{label:'0 / 10',state:'recorded'});assert.equal(matrixCell(r,2).state,'missing');assert.equal(matrixCell(r,3).state,'unknown')})
test('matrix invalid marks are unavailable, not fabricated',()=>assert.equal(matrixCell({components:[{component_id:1,has_mark:true,marks_obtained:null,max_marks:10}]},1).state,'unknown'))
test('matrix pages bounded and clamped',()=>{const rows=Array.from({length:26},(_,i)=>i);assert.deepEqual(matrixPage(rows,99),{page:2,pages:2,rows:[25]});assert.equal(matrixPage([],0).page,1)})
test('matrix uses filtered rows and existing private breakdown',()=>{const s=readFileSync(new URL('./src/views/instructor/AcademicSuiteView.vue',import.meta.url),'utf8');assert.match(s,/:rows="visibleGrades"/);assert.match(s,/@inspect="enrollmentFocus=String\(\$event\);showGradeDetail\(\)"/);assert.match(s,/clearGrade\(\)\{matrixOpen.value=false/)})

test('reuse copies only criteria and keeps source independent',()=>{const source={criteria:[{id:'a',name:'A',max_points:10,description:'Quality',extra:'ignored'}],max_points:10};const result=reusableRubric(source,10);assert.deepEqual(result,[{id:'a',name:'A',max_points:10,description:'Quality'}]);result[0].name='Changed';assert.equal(source.criteria[0].name,'A')})
test('reuse refuses mismatched target and invalid duplicate criteria',()=>{const c={id:'a',name:'A',max_points:5};assert.throws(()=>reusableRubric({criteria:[c]},10));assert.throws(()=>reusableRubric({criteria:[c,c]},10))})
