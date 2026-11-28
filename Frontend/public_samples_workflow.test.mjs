import { readFileSync } from 'node:fs'
import assert from 'node:assert/strict'
import { fileURLToPath } from 'node:url'
import { dirname, join } from 'node:path'
const here=dirname(fileURLToPath(import.meta.url))
const component=readFileSync(join(here,'src/components/workspace/WorkspaceAssignmentsTab.vue'),'utf8')
const api=readFileSync(join(here,'src/services/api.js'),'utf8')
assert.match(api,/publicSamples:.*public-samples\//)
for(const token of ['Public sample test cases','Expected output','Run my code on sample','My code output','Run saved code on sample','My submitted code output']){
  assert.ok(component.includes(token),`Missing workflow element: ${token}`)
}
assert.match(component,/samplePasses\(result,expected\)/)
assert.match(component,/sample\.expected_output/)
assert.match(component,/input:sample\.input/)
assert.match(component,/code:submission\.submission_text/)
assert.match(component,/Running an example does not submit/)
assert.match(component,/Hidden grading tests are never shown/)
console.log('PASS public sample display and current/saved-code execution wiring')
