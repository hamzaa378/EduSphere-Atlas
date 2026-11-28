import test from 'node:test';import assert from 'node:assert/strict';import fs from 'node:fs';
const read=p=>fs.readFileSync(new URL(p,import.meta.url),'utf8');
test('attendance and snapshots use revision confirmation and auth epoch',()=>{const s=read('./src/components/university/FinalWorkflows.vue');assert.match(s,/expected_revision/);assert.match(s,/confirm\(/);assert.match(s,/getAuthEpoch/);assert.match(s,/o.suppressed/)});
test('PDF uses private binary download and bounded file upload',()=>{const s=read('./src/components/university/ResearchAttachment.vue');assert.match(s,/FormData/);assert.match(s,/2097152/);assert.match(s,/URL.revokeObjectURL/);assert.match(s,/getAuthEpoch/);assert.match(s,/unscanned/)});
test('revocation gated on new capability',()=>{const s=read('./src/components/university/InstitutionalPolicies.vue');assert.match(s,/finalEnabled&&extension.grant_state/);assert.match(s,/u.revokeExtension/);assert.match(s,/expected_revision/)});
