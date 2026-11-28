import {test} from 'node:test'
import assert from 'node:assert/strict'
import fs from 'node:fs'
import {encodeWebAssignment,decodeWebAssignment} from './src/utils/webAssignment.js'
import {buildPreviewSource,WEB_STUDIO_CSP} from './src/utils/webStudio.js'
import {encodeProject} from './src/utils/projectBundle.js'
test('versioned web project round trips but rejects malformed source',()=>{
  const a={html:'<h1>hello</h1>',css:'h1 {color:teal}',js:'console.log("hi")'}
  assert.deepEqual(decodeWebAssignment(encodeWebAssignment(a)),a)
  assert.throws(()=>encodeWebAssignment({html:'',css:'',js:''}))
  assert.throws(()=>encodeWebAssignment({...a,extra:'x'}))
  assert.equal(decodeWebAssignment('bad'),null)
  assert.equal(decodeWebAssignment('EDUSPHERE_WEB_PROJECT_V1\n{}'),null)
})
test('a web assignment preview cannot access APIs or parent document',()=>{
 const html=buildPreviewSource({html:'<h1>Hello</h1>',css:'h1{color:teal}',js:'console.log("working")'},'webpreview123456')
 assert.match(WEB_STUDIO_CSP,/connect-src 'none'/)
 assert.match(html,/Content-Security-Policy/)
 const component=fs.readFileSync('src/components/WebAssignmentEditor.vue','utf8')
 assert.match(component,/sandbox="allow-scripts"/)
 assert.doesNotMatch(component,/allow-same-origin/)
})
test('typescript can be uploaded as a safe project; path traversal blocked',()=>{
 assert.equal(typeof encodeProject('typescript','const count: number = 4'), 'string')
 assert.throws(()=>encodeProject('typescript','main.ts',JSON.stringify({'../secret.ts':'x'})))
})
