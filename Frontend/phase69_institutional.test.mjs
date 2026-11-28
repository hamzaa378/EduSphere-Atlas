import test from 'node:test'
import assert from 'node:assert/strict'
import {readFileSync} from 'node:fs'
const view=readFileSync(new URL('./src/components/university/InstitutionalPolicies.vue',import.meta.url),'utf8')
const api=readFileSync(new URL('./src/services/university.js',import.meta.url),'utf8')
const center=readFileSync(new URL('./src/views/UniversityCenterView.vue',import.meta.url),'utf8')
const services=readFileSync(new URL('./src/components/university/StudentServices.vue',import.meta.url),'utf8')
test('institutional screens use explicit capability, revision and confirmation',()=>{assert.match(view,/institutionalCapability/);assert.match(view,/expected_revision:policy.value.revision/);assert.match(view,/expected_revision:extension.value.revision/);assert.match(view,/window.confirm/);assert.match(view,/v-if="enabled"/)})
test('admin-only mutation controls and separate student policy calculation',()=>{assert.match(view,/v-if="admin&&studentId===null"/);assert.match(center,/tab==='institutional'&&admin/);assert.match(services,/configured-/);assert.match(api,/my-configured-progress/);assert.match(api,/configured-progress/);assert.match(view,/Not an official GPA or degree clearance/)})
test('private stale response rejection and disabled controls',()=>{assert.match(view,/epoch===getAuthEpoch\(\)/);assert.match(view,/onBeforeUnmount/);assert.match(view,/generation\+\+/);assert.match(view,/:disabled="busy/);assert.match(view,/progress.value=null/)})
