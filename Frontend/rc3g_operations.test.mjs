import test from 'node:test'
import assert from 'node:assert/strict'
import {readFileSync} from 'node:fs'
const profile=readFileSync(new URL('./src/views/ProfileView.vue',import.meta.url),'utf8')
test('operational metrics stay within admin security diagnostics',()=>{assert.match(profile,/v-if="auth.state.user\?\.role==='ADMIN'" title="Security diagnostics"[\s\S]*v-if="securitySummary\?\.operational_metrics"/);assert.match(profile,/Current process only; resets on restart/);assert.match(profile,/securitySummary\.operational_metrics\.latency_ms/);assert.match(profile,/securitySummary\.oracle_connection_counters/);assert.doesNotMatch(profile,/v-html/);})
test('security data cleared during account change and checked on return',()=>{assert.match(profile,/function clearAccount\(\)\{generation\+\+;user.value=null;securitySummary.value=null/);assert.match(profile,/current=\(\)=>g===generation&&epoch===getAuthEpoch\(\)/);assert.match(profile,/if\(current\(\)\)\{securitySummary.value=value/);})
