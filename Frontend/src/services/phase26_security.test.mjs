import test from 'node:test'
import assert from 'node:assert/strict'
import { readFileSync } from 'node:fs'
import { trustedApiUrl } from './trustedApiPath.js'

const base = 'http://127.0.0.1:8002/api'

test('Authenticated API URLs stay under configured API root', () => {
  assert.equal(trustedApiUrl(base, '/quizzes/1/content/'), `${base}/quizzes/1/content/`)
  assert.equal(trustedApiUrl(base + '/', '/marks/my/?page=2'), `${base}/marks/my/?page=2`)
})

test('Absolute or scheme-relative URLs cannot receive bearer tokens', () => {
  for (const value of ['https://evil.example/steal', 'http://evil.example/', '//evil.example/', 'http:evil', 'evil']) {
    assert.throws(() => trustedApiUrl(base, value), TypeError, value)
  }
})

test('Backslash and path traversal attempts are rejected before fetch', () => {
  for (const path of ['\\\\evil.example/', '/\\evil.example/', '/../secret', '/%2e%2e/secret', '/./other', '/a/../secret', '/a/%2e./secret', '/a\\b', '/a\nhello']) {
    assert.throws(() => trustedApiUrl(base, path), TypeError, path)
  }
})

test('Authenticated request client protects account changes and caches', () => {
  const src = readFileSync(new URL('./http.js', import.meta.url), 'utf8')
  assert.match(src, /const url = trustedApiUrl\(API_BASE, path\)/)
  assert.ok((src.match(/const url = trustedApiUrl\(API_BASE, path\)/g) || []).length >= 3, 'normal and binary API paths must both be validated')
  assert.match(src, /cache: 'no-store'/)
  assert.match(src, /requestEpoch !== authEpoch/g)
  assert.match(src, /refresh !== getRefreshToken\(\)/)
  assert.doesNotMatch(src, /path\.startsWith\('http'\)/)
})
