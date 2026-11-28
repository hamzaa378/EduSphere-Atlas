import {test} from 'node:test'
import assert from 'node:assert/strict'
import fs from 'node:fs'
import {createWebStarter} from './src/utils/frontendStarters.js'
import {createSourceZip} from './src/utils/zipStore.js'
const ui=fs.readFileSync(new URL('./src/views/WebStudioView.vue',import.meta.url),'utf8')
const editor=fs.readFileSync(new URL('./src/components/StudioProjectEditor.vue',import.meta.url),'utf8')

test('studio light mode covers explorer, preview, editor and source colors',()=>{
 for(const name of ['ideTheme','changeTheme','ide-theme-light','ide-theme-toggle','ide-theme-light .ide-explorer','ide-theme-light .ide-result-panel','ide-theme-light .studio-web-highlight','ide-theme-light .ide-program-editor :deep(.atlas-editor-highlight)']) assert.ok(ui.includes(name),name)
 assert.match(ui,/Toggle light or dark studio theme/)
 assert.match(ui,/:studio-theme="ideTheme"/)
 assert.match(editor,/studioTheme:\{type:String,default:''\}/)
})
test('contrast state is defined independent of hover for active, focus and disabled controls',()=>{
 for(const name of ['.ide-btn:disabled','.ide-file.is-selected','.ide-program-editor :deep(.atlas-editor .btn)',':focus-visible','.ide-theme-light .ide-btn:disabled'])assert.ok(ui.includes(name),name)
})
test('framework templates provide actual local source entrypoints and non-placeholder dependencies',()=>{
 const ids=['typescript-web','react-js','react-ts','jquery','bootstrap','vue','svelte']
 for(const id of ids){
  const starter=createWebStarter(id)
  const pkg=JSON.parse(starter.files['package.json'])
  assert.equal(pkg.private,true)
  assert.ok(pkg.scripts.dev)
  assert.ok(pkg.scripts.build)
  assert.equal(JSON.stringify(pkg).includes('PIN_VERSION'),false,id)
  assert.match(starter.files['index.html'],/type="module"/)
  assert.equal(starter.preview,false)
 }
 assert.match(createWebStarter('jquery').files['app.js'],/import \$ from 'jquery'/)
 assert.match(createWebStarter('bootstrap').files['main.js'],/bootstrap\/dist\/css/)
 assert.ok(createWebStarter('vue').files['vite.config.js'].includes('plugin-vue'))
 assert.ok(createWebStarter('svelte').files['vite.config.js'].includes('plugin-svelte'))
})
test('ZIP source export has valid local and central directory signatures',()=>{
 const zip=createSourceZip({'index.html':'<h1>Hello</h1>','main.js':'console.log(1)','README.md':'Docs'})
 const view=new DataView(zip.buffer)
 assert.equal(view.getUint32(0,true),0x04034b50)
 assert.equal(view.getUint32(zip.length-22,true),0x06054b50)
 assert.equal(view.getUint16(zip.length-12,true),3)
 assert.ok(zip.length>100)
 assert.throws(()=>createSourceZip({'../bad.js':'x'}))
 assert.throws(()=>createSourceZip({'file.js':'x'.repeat(50001)}))
})
test('export has ZIP and editable JSON without changing existing import format',()=>{
 assert.match(ui,/createSourceZip/)
 assert.match(ui,/Export editable project JSON/)
 assert.match(ui,/format:'EDUSPHERE_WEB_STUDIO_V1'/)
 assert.match(ui,/application\/zip/)
 assert.match(ui,/framework-specific CLI/)
})
