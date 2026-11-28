import {test} from 'node:test'
import assert from 'node:assert/strict'
import {ANGULAR_VERSIONS,createAngularStarter} from './src/utils/angularStarter.js'
import {validateWebFiles} from './src/utils/studioWorkspace.js'
test('Angular versions include supported 20, 21, 22 and historical projects',()=>{
 assert.deepEqual(ANGULAR_VERSIONS.slice(0,3).map(x=>x.value),['22','21','20'])
 assert.ok(ANGULAR_VERSIONS.some(x=>x.value==='1.x'))
 assert.ok(ANGULAR_VERSIONS.some(x=>x.value==='12'))
})
test('standalone starters for Angular 16 onward use bootstrapApplication',()=>{
 for(const v of ['16','17','19','20','21','22']){
  const starter=createAngularStarter(v)
  assert.equal(validateWebFiles(starter.files),true)
  assert.match(starter.files['main.ts'],/bootstrapApplication/)
  assert.ok(!starter.files['app.module.ts'])
  assert.equal(starter.primary,'app.component.ts')
 }
})
test('legacy Angular 2 to 15 use module starter',()=>{
 for(const v of ['2','4','8','12','14','15']){
  const starter=createAngularStarter(v)
  assert.equal(validateWebFiles(starter.files),true)
  assert.match(starter.files['app.module.ts'],/NgModule/)
  assert.match(starter.files['main.ts'],/platformBrowserDynamic/)
 }
})
test('AngularJS is separate and remains source only',()=>{
 const starter=createAngularStarter('1.x')
 assert.equal(validateWebFiles(starter.files),true)
 assert.match(starter.files['app.js'],/angular\.module/)
 assert.throws(()=>createAngularStarter('23'))
 assert.throws(()=>createAngularStarter('__proto__'))
})
