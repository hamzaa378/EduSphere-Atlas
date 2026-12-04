import {test} from 'node:test'
import assert from 'node:assert/strict'
import fs from 'node:fs'
const read=p=>fs.readFileSync(new URL(p,import.meta.url),'utf8')
const library=read('./src/components/workspace/VersionedResourceLibrary.vue')
const path=read('./src/components/workspace/WorkspaceLearningPathTab.vue')
const api=read('./src/services/api.js')
test('versioned resource upload uses authenticated multipart API and current version snapshot',()=>{assert.match(library,/new FormData/);assert.match(library,/expected_version:r.current_version,expected_status:r.status/);assert.match(api,/createResource:.*method:'POST',body:form/);assert.match(api,/resourceDownload:.*requestBlob/)})
test('resource response is guarded by course and auth epoch',()=>{assert.match(library,/c.id===props.offeringId&&c.epoch===getAuthEpoch\(\)&&c.generation===generation/);assert.match(library,/onBeforeUnmount\(\(\)=>\{disposed=true;generation\+\+\}/);assert.match(library,/items.value=\[\];modules.value=\[\];hist.value=null/)})
test('resource history and mutations are displayed only to course authors',()=>{assert.match(library,/<template v-if="canCreate"><button[^>]+@click="history\(r\)"/);assert.match(library,/v-if="enabled&&canCreate"/);assert.match(library,/v-if="next"/)})
test('blueprint export uses authorized server endpoint, import guards stale file reads',()=>{assert.match(path,/api.learning.exportTemplate\(c.offering\);if\(!sameScope\(c\)\)return/);assert.match(path,/g!==blueprintGeneration/);assert.match(path,/blueprintGeneration\+\+;blueprintDraft.value=null/)})
test('copy preview belongs to selected source and bulk import requires exact preview snapshot',()=>{assert.match(path,/copyPreview.value.source!==Number\(copySource.value\)/);assert.match(path,/JSON.stringify\(lessons\)!==bulkPreview.value.snapshot/)})
test('new learner preview does not request real student identity; syllabus hides locked lesson titles',()=>{assert.match(path,/api.learning.learnerPreview\(c.offering\)/);assert.match(path,/<ol v-if="instructor\|\|!m.locked">/);assert.match(api,/learnerPreview: id => request\(`\/learning\/offerings/);assert.doesNotMatch(library,/v-html=/)})
