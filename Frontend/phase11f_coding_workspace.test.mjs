import test from 'node:test'
import assert from 'node:assert/strict'
import {readFileSync} from 'node:fs'
const assignment=readFileSync('src/components/workspace/WorkspaceAssignmentsTab.vue','utf8')
const studio=readFileSync('src/views/WebStudioView.vue','utf8')
const catalog=JSON.parse(readFileSync('../Backend/quiz/judge/languages.json','utf8'))
const api=readFileSync('src/services/api.js','utf8')
const services=readFileSync('../Backend/assignments/services.py','utf8')
const must=['python','c','cpp','javascript','typescript','java','go','ruby','php','perl']
test('all ten existing Docker languages appear in new assignment defaults, without modifying current assignments',()=>{
 const match=assignment.match(/const sampleConfig=\{languages:\[([^\]]+)\],tests:/)
 assert.ok(match)
 const defaults=[...match[1].matchAll(/'([^']+)'/g)].map(x=>x[1])
 assert.deepEqual(new Set(defaults),new Set(must))
 assert.deepEqual(new Set(catalog.map(x=>x.code)),new Set(must))
 assert.match(assignment,/enabledLanguages\.value\.includes\(x\.code\)/)
 assert.match(assignment,/api\.assignments\.languagesForAssignment/)
 assert.match(services,/if language not in config\['languages'\]/)
})
test('coding assignment question occupies left pane and source editor occupies right pane',()=>{
 const start=assignment.indexOf('class="coding-assignment-workspace')
 const left=assignment.indexOf('class="coding-question-pane',start)
 const question=assignment.indexOf('selectedAssignment.assignment_description',left)
 const samples=assignment.indexOf('selectedPublicSamples',question)
 const right=assignment.indexOf('class="coding-editor-pane',samples)
 const editor=assignment.indexOf('<StudioProjectEditor',right)
 assert.ok(start>=0&&left>start&&question>left&&samples>question&&right>samples&&editor>right)
 assert.match(assignment,/\.coding-assignment-workspace\{display:grid;grid-template-columns:/)
 assert.match(assignment,/@media\(max-width:1020px\)/)
})
test('instructor may modify coding allowed languages through existing authorized route, with server lock',()=>{
 assert.match(assignment, /v-if="isInstructor&&managingCodingAssignment"/)
 assert.match(assignment, /saveCodingConfig\(managingCodingAssignment\.value\.assignment_id,config\)/)
 assert.match(api,/saveCodingConfig:.*method: 'PUT'/)
 assert.match(services, /if assignment_has_submissions\(assignment_id\):/)
 assert.match(services,/instructor_owns_offering\(instructor_id/)
})
test('selected Perl compiler and other sidebar languages remain native buttons with readable status',()=>{
 assert.match(studio,/id:'perl',name:'Perl'/)
 assert.match(studio, /@click="selectCompilerLanguage\(item\.id\)"/)
 assert.match(studio, /:aria-pressed="language===item\.id"/)
 assert.match(studio,/Selected compiler:/)
 assert.match(studio,/\.ide-theme-light \.ide-explorer/)
})
