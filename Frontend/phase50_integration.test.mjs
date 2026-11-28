import test from 'node:test'
import assert from 'node:assert/strict'
import {buildInstitutionReadiness} from './src/utils/phase35Readiness.js'
import {filterAcademicRecords,academicRecordCsv,recordCsvCell} from './src/utils/phase50Record.js'
import {readFileSync} from 'node:fs'
const ops=(n=56,stage='26',status='PASS')=>({checks:[{name:'Visible application table inventory',value:n,status},{name:'Visible invalid objects',value:0,status:'PASS'}],schema_visibility:{visible_stage:stage,visible_table_count:n,status}})
const schema=o=>buildInstitutionReadiness(o,null).checks[0]
test('actual Phase48 inventory response passes',()=>assert.equal(schema(ops()).status,'PASS'))
test('known extension inventories pass only with consistent metadata',()=>{for(const [n,s] of [[57,'27'],[61,'28 or 29'],[62,'30']])assert.equal(schema(ops(n,s)).status,'PASS')})
test('review status not overridden by count',()=>assert.equal(schema(ops(56,'26','REVIEW')).status,'REVIEW'))
test('mismatched inventory fails',()=>assert.equal(schema(ops(56,'30')).status,'REVIEW'))
test('new endpoint without visibility fails closed',()=>{const o=ops();delete o.schema_visibility;assert.equal(schema(o).status,'REVIEW')})
test('null blank boolean invalid counts remain unknown',()=>{for(const v of [null,'',false,undefined]){const o=ops();o.checks[1].value=v;assert.equal(buildInstitutionReadiness(o,null).checks[1].status,'UNKNOWN')}})
test('unknown capacity never counted as zero',()=>{const s={read_only:true,offerings:[{offering_status:'OPEN',capacity:null,enrolled_count:2,instructor_ids:[1]}],findings:[]};assert.equal(buildInstitutionReadiness(ops(),s).checks.find(c=>c.code==='CAPACITY').status,'UNKNOWN')})
const rows=[{semester_id:1,semester_name:'Fall',course_code:'CS101',course_name:'Databases',grade_code:'A',hidden_answer:'SECRET'},{semester_id:2,semester_name:'Spring',course_code:'CS102',course_name:'Networks',grade_code:'B'}]
test('filters term and query',()=>assert.deepEqual(filterAcademicRecords(rows,{semester:2,query:' networks '}),[rows[1]]))
test('empty filter returns all',()=>assert.equal(filterAcademicRecords(rows).length,2))
test('missing data is empty',()=>assert.deepEqual(filterAcademicRecords(null),[]))
test('CSV includes explicit disclaimer and excludes hidden fields',()=>{const csv=academicRecordCsv(rows);assert.match(csv,/not an official transcript/);assert.match(csv,/CS101/);assert.doesNotMatch(csv,/SECRET|hidden_answer/);assert.ok(csv.startsWith('\uFEFF'))})
test('formula and control characters neutralized',()=>{for(const v of ['=1+1','  @bad','\t+cmd','\ufeff-2','\r\n=SUM(A1)'])assert.match(recordCsvCell(v),/^"'/);assert.equal(recordCsvCell('a"b'),'"a""b"')})
test('CSV bounds enforced',()=>assert.throws(()=>academicRecordCsv(Array(1001).fill({}))))
test('export guarded by auth epoch and uses filtered data',()=>{const s=readFileSync(new URL('./src/components/university/StudentServices.vue',import.meta.url),'utf8');assert.match(s,/recordEpoch!==getAuthEpoch\(\)/);assert.match(s,/academicRecordCsv\(shown.value\)/);assert.doesNotMatch(s,/localStorage/)})
test('partial review never reports automated pass',()=>{assert.equal(buildInstitutionReadiness(null,{read_only:true,offerings:[],findings:[]}).status,'REVIEW_REQUIRED');assert.equal(buildInstitutionReadiness(ops(),null).status,'REVIEW_REQUIRED')})
test('readiness page keeps independent outcomes and blocks stale account export',()=>{const s=readFileSync(new URL('./src/views/admin/AdminReadinessView.vue',import.meta.url),'utf8');assert.match(s,/Promise\.allSettled/);assert.match(s,/reportEpoch!==getAuthEpoch\(\)/);assert.match(s,/onBeforeUnmount/);assert.match(s,/Missing checks remain unknown/)})
test('invalid object review cannot be suppressed by zero count',()=>{const o=ops();o.checks[1].status='REVIEW';assert.equal(buildInstitutionReadiness(o,null).checks[1].status,'REVIEW')})
