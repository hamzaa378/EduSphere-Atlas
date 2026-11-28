import test from 'node:test'
import assert from 'node:assert/strict'
import { groupVersions, latestRows, comparablePair, summarizeText } from './phase52Review.js'
const rows=[{student_id:1,assignment_id:5,submission_id:10,submission_version:1},{student_id:1,assignment_id:5,submission_id:11,submission_version:2},{student_id:2,assignment_id:5,submission_id:12,submission_version:1},{student_id:1,assignment_id:6,submission_id:13,submission_version:4}]
test('versions stay within assignment and student',()=>assert.deepEqual(groupVersions(rows,5).map(g=>g.versions.map(r=>r.submission_id)),[[11,10],[12]]))
test('latest is one version per student without changing source',()=>{assert.deepEqual(latestRows(rows,5).map(r=>r.submission_id),[11,12]);assert.equal(rows[0].submission_id,10)})
test('pair rejects same ID and other student',()=>{const g=groupVersions(rows,5)[0];assert.equal(comparablePair(g,10,11),true);assert.equal(comparablePair(g,10,10),false);assert.equal(comparablePair(g,10,12),false)})
test('identical stored text',()=>assert.deepEqual(summarizeText('a\nb','a\nb'),{identical:true,prefix:2,suffix:0,oldMiddle:0,newMiddle:0}))
test('changed middle and matching boundaries',()=>assert.deepEqual(summarizeText('a\nb\nc','a\nd\ne\nc'),{identical:false,prefix:1,suffix:1,oldMiddle:1,newMiddle:2}))
test('no binary comparison',()=>assert.equal(summarizeText(null,'x'),null))
test('malformed identifiers excluded',()=>assert.equal(groupVersions([{...rows[0],student_id:null}],5).length,0))
