import test from 'node:test'
import assert from 'node:assert/strict'
import {readFileSync} from 'node:fs'
import {EXTRA_WEB_MODES,EXTRA_WEB_SOURCES,renderMarkdownPreview,formatJsonSource} from './src/utils/phase34SourceModes.js'
import {validateWebFiles,assembleWebFiles} from './src/utils/studioWorkspace.js'
import {WEB_PROJECT_PRESETS,createWebStarter} from './src/utils/frontendStarters.js'
import {replaceLiteral,lineOffset} from './src/utils/phase25CodeTools.js'
const view=readFileSync(new URL('./src/views/WebStudioView.vue',import.meta.url),'utf8')
const editor=readFileSync(new URL('./src/components/StudioProjectEditor.vue',import.meta.url),'utf8')

test('ten additional web/source formats are explicitly edit-only except escaped Markdown reading preview',()=>{
 assert.equal(EXTRA_WEB_MODES.length,10)
 assert.equal(EXTRA_WEB_MODES.filter(x=>x.preview).map(x=>x.id).join(','),'markdown')
 for(const item of EXTRA_WEB_MODES){assert.equal(typeof EXTRA_WEB_SOURCES[item.id],'string');assert.match(view,/EXTRA_WEB_MODES/)}
 assert.match(view,/canPreviewWeb\?runPreview\(\):openBuildHelp\(\)/)
})
test('Markdown preview treats scripts, event attributes and malicious links as text',()=>{
 const result=renderMarkdownPreview('# Title\n\n<script>alert(1)</script>\n\n[click](javascript:alert(1))\n\n```html\n<img src=x onerror=alert(9)>\n```')
 assert.doesNotMatch(result,/<script\b|<img\b|href=[\"']?javascript:/i)
 assert.match(result,/&lt;script&gt;/)
 assert.match(result,/javascript:alert/)
 assert.match(result,/<pre><code>/)
 assert.throws(()=>renderMarkdownPreview('x'.repeat(40001)))
})
test('JSON validation formats genuine JSON and rejects invalid source',()=>{
 assert.equal(formatJsonSource('{"a":[1,true]}'),'{'+'\n  "a": [\n    1,\n    true\n  ]\n}\n')
 assert.throws(()=>formatJsonSource('{unsafe}'))
 assert.throws(()=>formatJsonSource('x'.repeat(40001)))
 assert.match(view,/formatCurrentJson/)
})
test('documentation starter is runnable only as plain HTML/CSS/JS and ignores auxiliary reference files',()=>{
 const starter=createWebStarter('docs-static')
 assert.ok(WEB_PROJECT_PRESETS.find(x=>x.id==='docs-static'))
 assert.equal(validateWebFiles(starter.files),true)
 const composed=assembleWebFiles(starter.files)
 assert.deepEqual(composed.uncompiled,[])
 assert.ok(composed.html.includes('EduSphere Web Studio'))
 assert.ok(!composed.html.includes('SELECT 1'))
 assert.ok(!composed.js.includes('status: draft'))
})
test('new source file formats validate as flat names; traversal and oversize still rejected',()=>{
 const files={'index.html':'<h1>ok</h1>','README.md':'# notes','course.yaml':'title: A','schema.sql':'SELECT 1;','query.graphql':'query X { a }','app.rs':'fn main(){}'}
 assert.equal(validateWebFiles(files),true)
 assert.deepEqual(assembleWebFiles(files).uncompiled,['app.rs'])
 assert.throws(()=>validateWebFiles({'index.html':'test','../secret.sql':'SELECT *'}))
 assert.throws(()=>validateWebFiles({'index.html':'test','a.md':'x'.repeat(40001)}))
})
test('Web Studio formerly inert navigation symbols are real buttons with actions',()=>{
 for(const action of ['studioExplorerAction','studioSearchAction','studioSourceAction','copyBrowserOutput','clearBrowserOutput','openBuildHelp','replaceWeb','gotoWebLine']){
  assert.match(view,new RegExp(`(?:@click=|function )[^\\n]{0,150}${action}`),action)
 }
 assert.doesNotMatch(view,/<span title="File explorer">/)
 assert.doesNotMatch(view,/<button v-if="singleFile" class="ide-file is-selected"/)
 assert.match(view,/aria-label="Find in current source"/)
 assert.match(editor,/openFind:showFind/)
})
test('bounded literal replacements and valid goto lines preserve editor isolation',()=>{
 assert.equal(replaceLiteral('one ONE','one','X',{all:true}).text,'X X')
 assert.equal(lineOffset('first\nsecond\nthird',3),13)
 assert.throws(()=>lineOffset('only',2))
 assert.match(view,/confirm\(`Replace \$\{result\.count\}/)
})
test('preview never sends the new source-only languages to authenticated code runner',()=>{
 const runner=view.match(/async function compileAndRun\([\s\S]*?\n}/)?.[0]||''
 assert.match(runner,/api\.studio\.run/)
 assert.match(runner,/language\.value/)
 assert.doesNotMatch(runner,/singleWebType|EXTRA_WEB_MODES/)
 assert.match(view,/sandbox="allow-scripts"/)
 assert.doesNotMatch(view,/allow-same-origin/)
})
