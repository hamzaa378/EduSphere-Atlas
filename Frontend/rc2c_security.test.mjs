import { test } from 'node:test'
import assert from 'node:assert/strict'
import fs from 'node:fs'
const read = p => fs.readFileSync(new URL(p,import.meta.url),'utf8')
test('administrator OTP is submitted but not persisted by the login page',()=>{
 const login=read('./src/views/LoginView.vue'), api=read('./src/services/api.js')
 assert.match(login,/autocomplete="one-time-code"/);assert.match(login,/otp\.value = ''/);assert.match(api,/j\(\{ username, password, otp \}\)/)
 assert.doesNotMatch(login,/localStorage|sessionStorage/)
})
test('session controls use authenticated own-session routes and epoch guards',()=>{
 const p=read('./src/views/ProfileView.vue'),api=read('./src/services/api.js')
 assert.match(api,/\/auth\/sessions\//);assert.match(p,/getAuthEpoch\(\)===owner/);assert.match(p,/g===generation&&getAuthEpoch\(\)===owner/);assert.match(p,/if\(!current\(\)\)return/);assert.match(p,/item\.current/)
 assert.match(p,/auth\.state\.user\?\.role==='ADMIN'/)
})
