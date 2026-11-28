import {test} from 'node:test'
import assert from 'node:assert/strict'
import fs from 'node:fs'
import {editCodeWithKey} from './src/utils/editorIndent.js'
import {colorizeCode,colorizeWebCode} from './src/utils/codeColorizer.js'
import {validateWebFiles,assembleWebFiles} from './src/utils/studioWorkspace.js'
const ui=fs.readFileSync(new URL('./src/views/WebStudioView.vue',import.meta.url),'utf8')
const editor=fs.readFileSync(new URL('./src/components/StudioProjectEditor.vue',import.meta.url),'utf8')
test('Python Enter automatically indents a block without replacing other source',()=>{
 const s='def square(n):'
 const r=editCodeWithKey(s,'Enter',s.length,s.length,'python',{indentSize:4})
 assert.equal(r.text,'def square(n):\n    ')
 assert.deepEqual([r.start,r.end],[r.text.length,r.text.length])
})
test('auto pairs, skips existing closer and wraps selection',()=>{
 const r=editCodeWithKey('print','(',5,5,'python')
 assert.equal(r.text,'print()');assert.equal(r.start,6)
 const skip=editCodeWithKey('print()' ,')',6,6,'python')
 assert.equal(skip.text,'print()');assert.equal(skip.start,7)
 const wrap=editCodeWithKey('word','"',0,4,'python')
 assert.equal(wrap.text,'"word"');assert.deepEqual([wrap.start,wrap.end],[1,5])
})
test('Tab, Shift+Tab, Backspace and closing-brace indentation work',()=>{
 const p=editCodeWithKey('a\nb','Tab',0,3,'python',{indentSize:4})
 assert.equal(p.text,'    a\n    b')
 const out=editCodeWithKey(p.text,'Tab',0,p.text.length,'python',{indentSize:4,shiftKey:true})
 assert.equal(out.text,'a\nb')
 const back=editCodeWithKey('    value','Backspace',4,4,'python',{indentSize:4})
 assert.equal(back.text,'value')
 const brace=editCodeWithKey('    ','}',4,4,'javascript',{indentSize:4})
 assert.equal(brace.text,'}')
})
test('Ctrl+/ toggles line comments and Alt+Shift+Down duplicates source',()=>{
 const a=editCodeWithKey('print(1)\nprint(2)','/',0,8,'python',{ctrlKey:true})
 assert.equal(a.text,'# print(1)\nprint(2)')
 const b=editCodeWithKey(a.text,'/',0,10,'python',{ctrlKey:true})
 assert.equal(b.text,'print(1)\nprint(2)')
 const c=editCodeWithKey('print(1)','ArrowDown',0,0,'python',{altKey:true,shiftKey:true})
 assert.equal(c.text,'print(1)\nprint(1)')
})
test('HTML closes simple tags, JSON and JSX tokens preserve literal text',()=>{
 const html=editCodeWithKey('<section','>',8,8,'html')
 assert.equal(html.text,'<section></section>');assert.equal(html.start,9)
 for(const [code,language] of [
  ['<h1>Hello</h1>','html'],['const Component = () => <h1>Hi</h1>;','jsx'],
  ['type Props={n:number};const App=()=> <p>Hi</p>','tsx'],
  ['{"name":"EduSphere","enabled":true}','json'],
  ['<script lang="ts">const count: number=1;</script>','vue']]){
  const tokens=colorizeWebCode(code,language)
  assert.equal(tokens.map(x=>x.text).join(''),code,language)
 }
 const code='def hello():\n    print("Hi") # comment'
 assert.equal(colorizeCode(code,'python').map(x=>x.text).join(''),code)
})
test('frontend source catalog remains editing-only for compiled frameworks',()=>{
 for(const id of ['html','css','javascript','typescript','jsx','tsx','vue','svelte','astro','scss','json'])assert.match(ui,new RegExp("id:'"+id+"'"))
 assert.match(ui,/compiler not installed/)
 assert.match(ui,/sandbox="allow-scripts"/)
 assert.doesNotMatch(ui,/allow-same-origin/)
 assert.match(editor,/Ctrl\+F/)
})
test('validates named frontend files with tight limits and no traversal',()=>{
 const files={'index.html':'<h1>Ok</h1>','App.vue':'<template>Hello</template>','app.component.ts':'const a = 1','main.tsx':'<p>Hi</p>'}
 assert.equal(validateWebFiles(files),true)
 assert.deepEqual(assembleWebFiles(files).uncompiled,['app.component.ts','App.vue','main.tsx'])
 for(const name of ['../evil.js','bad\\name.ts','a..ts','bad file.css'])assert.throws(()=>validateWebFiles({'index.html':'a',[name]:'b'}))
 assert.throws(()=>validateWebFiles({'index.html':'ok',...Object.fromEntries(Array.from({length:12},(_,i)=>[`f${i}.js`,'a']))}))
})
