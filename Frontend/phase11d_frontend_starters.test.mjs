import {test} from 'node:test'
import assert from 'node:assert/strict'
import fs from 'node:fs'
import {WEB_PROJECT_PRESETS,createWebStarter} from './src/utils/frontendStarters.js'
import {ANGULAR_VERSIONS} from './src/utils/angularStarter.js'
import {validateWebFiles,assembleWebFiles} from './src/utils/studioWorkspace.js'
const view=fs.readFileSync(new URL('./src/views/WebStudioView.vue',import.meta.url),'utf8')
test('all requested frontend templates are selectable and within source limits',()=>{
  const expected=['vanilla','docs-static','typescript-web','react-js','react-ts','jquery','bootstrap','angular','vue','svelte','astro']
  assert.deepEqual(WEB_PROJECT_PRESETS.map(p=>p.id),expected)
  for(const id of expected){const tpl=createWebStarter(id,'22');assert.equal(validateWebFiles(tpl.files),true,id);assert.ok(tpl.files[tpl.primary]!==undefined,id)}
})
test('React JS/TS templates are edited as JSX/TSX and are not treated as vanilla runnable JS',()=>{
 for(const id of ['react-js','react-ts']){
  const starter=createWebStarter(id)
  assert.equal(starter.preview,false)
  assert.match(starter.files['index.html'],/id="root"/)
  assert.ok(assembleWebFiles(starter.files).uncompiled.length>0)
 }
})
test('Angular 20, 21 and 22 starters remain separate version-aware projects',()=>{
 assert.deepEqual(ANGULAR_VERSIONS.slice(0,3).map(x=>x.value),['22','21','20'])
 for(const version of ['20','21','22']){
  const starter=createWebStarter('angular',version)
  assert.equal(starter.preview,false)
  assert.match(starter.files['app.component.ts'],new RegExp(version))
  assert.ok(Object.hasOwn(starter.files,'app.component.html'))
 }
})
test('legacy AngularJS is separate from Angular, and unknown starters are rejected',()=>{
 const legacy=createWebStarter('angular','1.x')
 assert.ok(legacy.files['app.js'].includes("angular.module"))
 assert.throws(()=>createWebStarter('angular','23'))
 assert.throws(()=>createWebStarter('__proto__'))
})
test('IDE has explorer, toolbar, file tabs, output and safe preview',()=>{
 for(const hint of ['ide-explorer','ide-toolbar','ide-tabbar','ide-result-panel','ide-status','loadWebStarter','studioShortcut','webGutter'])assert.ok(view.includes(hint),hint)
 assert.match(view,/sandbox="allow-scripts"/)
 assert.doesNotMatch(view,/allow-same-origin/)
 assert.match(view,/canPreviewWeb/)
})
