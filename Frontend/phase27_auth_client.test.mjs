/** Phase 27 portable auth-client regression. No browser or live server needed. */
import test from 'node:test'
import assert from 'node:assert/strict'
import { readFileSync } from 'node:fs'
import { join } from 'node:path'
const source = name => readFileSync(join(import.meta.dirname, 'src', name), 'utf8')
const http=source('services/http.js')
const api=source('services/api.js')
const store=source('stores/auth.js')
const profile=source('views/ProfileView.vue')

test('refresh access is coupled to a new single-use refresh credential', () => {
  assert.match(http, /if \(!body\?\.access \|\| !body\?\.refresh/)
  assert.match(http, /applyRotatedTokens\(\{ access: body\.access, refresh: body\.refresh \}\)/)
  const rotate=http.slice(http.indexOf('function applyRotatedTokens('),http.indexOf('export function clearTokens()'))
  assert.doesNotMatch(rotate,/authEpoch\s*\+=/)
  assert.match(rotate,/sessionStorage\.setItem\(ACCESS_KEY/)
  assert.match(rotate,/sessionStorage\.setItem\(REFRESH_KEY/)
})

test('downloads are only made by trusted authenticated binary request helper', () => {
  assert.match(api,/requestBlob\(`\/assignments\/\$\{encodeURIComponent\(id\)\}\/review\.csv`\)/)
  assert.match(api,/download: \(assignmentId, submissionId\) => requestBlob/)
  assert.doesNotMatch(api,/\bfetch\(/)
  const body=http.slice(http.indexOf('export async function requestBlob('))
  assert.match(body,/trustedApiUrl\(API_BASE, path\)/)
  assert.match(body,/authEpoch !== epoch/)
  assert.match(body,/Authorization: `Bearer \$\{access\}`/)
  assert.match(body,/response\.blob\(\)/)
})

test('logout always clears local state and remote request uses protected URL', () => {
  assert.match(store,/if \(revoke\) revokeCurrentSessionOnExit\(\)/)
  assert.match(store,/clearTokens\(\)/)
  assert.match(http,/trustedApiUrl\(API_BASE, '\/auth\/logout\/'\)/)
  assert.match(http,/keepalive: true/)
  assert.match(store,/logout\(true, false\)/)
})

test('profile session revocation requires user confirmation', () => {
  assert.match(profile,/window\.confirm\(/)
  assert.match(profile,/await api\.auth\.logoutAll\(\)/)
  assert.match(profile,/auth\.logout\(true,false\)/)
  assert.match(api,/logoutAll: \(\) => request\('\/auth\/logout-all\/'/)
})

test('cross-account downloads keep API path validation and response epoch checks', () => {
  const block=http.slice(http.indexOf('export async function requestBlob('),http.indexOf('/** Best-effort remote logout.'))
  assert.match(block,/trustedApiUrl\(API_BASE, path\)/)
  assert.match(block,/getAccessToken\(\)/)
  assert.match(block,/authEpoch !== epoch/g)
  assert.match(block,/cache: 'no-store'/)
  assert.doesNotMatch(block,/window\.location\.href/)
})
