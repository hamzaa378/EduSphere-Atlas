import test from 'node:test';import assert from 'node:assert/strict';import fs from 'node:fs';
const read=p=>fs.readFileSync(new URL(p,import.meta.url),'utf8');
test('grade governance uses explicit approval and state revision',()=>{const s=read('./src/components/university/GradeGovernance.vue');assert.match(s,/expected_revision/);assert.match(s,/expected_percent/);assert.match(s,/getAuthEpoch/)});
test('official groups have separate consent and explicit irreversible submission warning',()=>{const s=read('./src/components/workspace/OfficialGroups.vue');assert.match(s,/consentOfficialGroup/);assert.match(s,/proposeOfficialGroup/);assert.match(s,/confirm\(/);assert.match(s,/getAuthEpoch/)});
test('student certification uses private API and explicit issuance/revocation',()=>{const s=read('./src/services/university.js');assert.match(s,/certification\/mine/);assert.match(s,/issueCertificate/);assert.match(s,/revokeCertificate/)});
