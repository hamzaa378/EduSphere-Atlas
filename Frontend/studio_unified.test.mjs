import {test} from 'node:test'
import assert from 'node:assert/strict'
import fs from 'node:fs'
import {assembleWebFiles,validateWebFiles} from './src/utils/studioWorkspace.js'
import {buildPreviewSource} from './src/utils/webStudio.js'
import {colorizeWebCode} from './src/utils/codeColorizer.js'
import {encodeProject} from './src/utils/projectBundle.js'

const ui=fs.readFileSync(new URL('./src/views/WebStudioView.vue',import.meta.url),'utf8')
const editor=fs.readFileSync(new URL('./src/components/StudioProjectEditor.vue',import.meta.url),'utf8')
const service=fs.readFileSync(new URL('./src/services/api.js',import.meta.url),'utf8')
test('all ten language choices and correct authenticated studio route are present',()=>{
 const all=['python','c','cpp','java','go','javascript','typescript','ruby','php','perl']
 for(const language of all){assert.match(ui,new RegExp(`id:'${language}'`));assert.ok(encodeProject(language,'print test','{}').length)}
 assert.match(service,/\/quizzes\/studio\/run\//)
 assert.match(ui,/api\.studio\.run/)
 assert.match(ui,/sourceByLanguage/)
})
test('single and multi file compiler modes keep the same trusted project format',()=>{
 const code=encodeProject('python','from helper import square\nprint(square(3))',JSON.stringify({'helper.py':'def square(x):return x*x'}))
 assert.ok(code.startsWith('EDUSPHERE_PROJECT_V1\n'))
 assert.throws(()=>encodeProject('cpp','int main(){}',JSON.stringify({'../hack.cpp':'x'})))
 assert.match(editor,/singleFile:Boolean/)
 assert.match(ui,/<option value="single">Single file<\/option>/)
 assert.match(ui,/<option value="multi">Multi-file<\/option>/)
})
test('web multi-file source composition includes HTML CSS JS in deterministic order',()=>{
 const files={'index.html':'<h1>Hello</h1>','extra.html':'<p>There</p>','z.css':'body{color:red}','a.css':'h1{color:blue}','z.js':'console.log(2)','a.js':'console.log(1)'}
 const assembled=assembleWebFiles(files)
 assert.equal(assembled.html,'<h1>Hello</h1>\n<p>There</p>')
 assert.ok(assembled.css.indexOf('blue')<assembled.css.indexOf('red'))
 assert.ok(assembled.js.indexOf('console.log(1)')<assembled.js.indexOf('console.log(2)'))
 assert.deepEqual(assembled.uncompiled,[])
 const preview=buildPreviewSource(assembled,'studiotoken123456')
 assert.match(preview,/connect-src 'none'/)
 assert.match(ui,/sandbox="allow-scripts"/)
 assert.doesNotMatch(ui,/allow-same-origin/)
})
test('web project rejects malicious filenames, excessive sources, duplicate casing',()=>{
 assert.throws(()=>validateWebFiles({'../index.html':'a'}))
 assert.throws(()=>validateWebFiles({'index.html':'ok','INDEX.HTML':'bad'}))
 assert.throws(()=>validateWebFiles({'index.html':'a','bad.txt':'oops'}))
 assert.throws(()=>validateWebFiles({'index.html':'x'.repeat(40001)}))
 assert.throws(()=>validateWebFiles({'index.html':'ok',...Object.fromEntries(Array.from({length:12},(_,i)=>[`f${i}.js`,'a']))}))
})
test('React/TSX sources are edit/export only and never secretly executed in preview',()=>{
 const result=assembleWebFiles({'index.html':'<div id="root"></div>','App.tsx':'export default function App(){return <h1>Hello</h1>}', 'main.ts':'const x:number=1'})
 assert.deepEqual(result.uncompiled,['App.tsx','main.ts'])
 assert.equal(result.js,'')
 assert.match(ui,/source-editable and exportable/)
})
test('web syntax tokenization treats HTML tags and CSS properties as display tokens',()=>{
 assert.ok(colorizeWebCode('<h1>Hello</h1>','html').some(x=>x.kind==='tag'))
 assert.ok(colorizeWebCode('body { color: #fff; }','css').some(x=>x.kind==='property'))
})
