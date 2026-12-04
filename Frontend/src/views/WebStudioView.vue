<script setup>
import {computed,onMounted,onUnmounted,ref,watch,nextTick} from 'vue'
import { snapshotExamples, exampleVerdict, runExampleBatch } from '../utils/studioExampleBatch.js'
import {CONSOLE_PROJECT_FORMAT,MAX_PROJECT_IMPORT_BYTES,exportConsoleProject,importConsoleProject,modularStarter,firstExactDifference} from '../utils/consoleProject.js'
import { getAuthEpoch } from '../services/http.js'
import StudioProjectEditor from '../components/StudioProjectEditor.vue'
import PracticeJobPanel from '../components/PracticeJobPanel.vue'
import { useWorkspaceFullscreen } from '../utils/workspaceFullscreen.js'
import {api} from '../services/api.js'
import {auth} from '../stores/auth.js'
import {draftKey,readDraft,saveDraft,deleteDraft} from '../utils/draftVault.js'
import {encodeProject} from '../utils/projectBundle.js'
import {createSourceZip} from '../utils/zipStore.js'
import {compilerSourceZip} from '../utils/compilerExport.js'
import {RUNTIME_LIBRARY_GUIDE, libraryProbe} from '../utils/languageLibraries.js'
import {colorizeWebCode} from '../utils/codeColorizer.js'
import {parseCompilerDiagnostics} from '../utils/compilerDiagnostics.js'
import {editCodeWithKey} from '../utils/editorIndent.js'
import {stripTrailingWhitespace} from '../utils/sourceCleanup.js'
import {codingStarter,starterKinds} from '../utils/phase24CodingStarters.js'
import {ANGULAR_VERSIONS} from '../utils/angularStarter.js'
import {WEB_PROJECT_PRESETS,createWebStarter} from '../utils/frontendStarters.js'
import {buildPreviewSource,buildExportHtml} from '../utils/webStudio.js'
import {EXTRA_WEB_MODES,EXTRA_WEB_SOURCES,renderMarkdownPreview,MARKDOWN_PREVIEW_CSS,formatJsonSource} from '../utils/phase34SourceModes.js'
import {replaceLiteral,lineOffset} from '../utils/phase25CodeTools.js'
import {assembleWebFiles,validateWebFiles} from '../utils/studioWorkspace.js'
import {changeWebFile,searchWebProject,replaceWebProject,validateLocalSuite,exportLocalSuite,importLocalSuite,studioRequestGate} from '../utils/studioProjectTools.js'

// Web Studio is a scratch workspace: nothing is saved to Oracle or submitted.
// Console languages run via the existing authenticated, throttled Docker judge.
// Web previews are isolated in opaque-origin, network-disabled iframes.
const {fullscreenTarget,fullscreenActive,toggleFullscreen}=useWorkspaceFullscreen()
const viewMode=ref('split') // split / editor / output; hide panels without destroying their state
const editorShare=ref(58) // editor percentage when split
const viewColumns=computed(()=>({ '--ide-editor-share':`${editorShare.value}fr`, '--ide-output-share':`${100-editorShare.value}fr` }))
const kind=ref('console')
const fileMode=ref('single')
const language=ref('python')
const languages=[
 {id:'python',name:'Python 3'}, {id:'c',name:'C (C11)'}, {id:'cpp',name:'C++ (C++17)'},
 {id:'java',name:'Java 17'}, {id:'go',name:'Go'}, {id:'javascript',name:'JavaScript / Node.js'},
 {id:'typescript',name:'TypeScript / Node.js'}, {id:'ruby',name:'Ruby'}, {id:'php',name:'PHP'}, {id:'perl',name:'Perl'},
]
const selectedCompilerLabel=computed(()=>languages.find(item=>item.id===language.value)?.name||'Unknown language')
function selectCompilerLanguage(id){
 if(!languages.some(item=>item.id===id))return
 kind.value='console'
 language.value=id
 result.value=null;problem.value='';trace.value=null
}
const templates={
 python:'print("Hello from Python")\n',
 c:'#include <stdio.h>\nint main(void) { puts("Hello from C"); return 0; }\n',
 cpp:'#include <iostream>\nint main() { std::cout << "Hello from C++\\n"; }\n',
 java:'public class Main { public static void main(String[] args) { System.out.println("Hello from Java"); } }\n',
 go:'package main\nimport "fmt"\nfunc main() { fmt.Println("Hello from Go") }\n',
 javascript:'console.log("Hello from Node.js")\n',
 typescript:'const message: string = "Hello from TypeScript";\nconsole.log(message);\n',
 ruby:'puts "Hello from Ruby"\n',
 php:'<?php echo "Hello from PHP\\n";\n',
 perl:'print "Hello from Perl\\n";\n',
}
const sourceByLanguage=ref({...templates})
const helpersByLanguage=ref(Object.fromEntries(languages.map(item=>[item.id,'{}'])))
const source=computed({get:()=>sourceByLanguage.value[language.value]||'',set:v=>sourceByLanguage.value={...sourceByLanguage.value,[language.value]:v}})
const helperFiles=computed({get:()=>helpersByLanguage.value[language.value]||'{}',set:v=>helpersByLanguage.value={...helpersByLanguage.value,[language.value]:v}})
const stdin=ref('')
const runtimeProfile=ref('standard')
const ownerEpoch=getAuthEpoch()
let runGeneration=0
const requestCurrent=()=>studioRequestGate(getAuthEpoch,()=>runGeneration)
const runContext=(operation)=>({language:language.value,profile:runtimeProfile.value,operation})
function cleanActiveSource(){
 try{
  const before=kind.value==='console'?source.value:webDraft.value
  const after=stripTrailingWhitespace(before)
  if(before===after){draftMessage.value='Current file has no trailing whitespace to remove.';return}
  if(!window.confirm('Remove trailing whitespace from the current source file? This is not a full language formatter.'))return
  if(kind.value==='console')source.value=after
  else webDraft.value=after
  draftMessage.value='Trailing whitespace removed from current file. The existing draft will be updated.'
 }catch(error){draftMessage.value=error?.message||'Source cleanup failed.'}
}
const starterChoice=ref('input')
const starterSupported=computed(()=>!!codingStarter(language.value,starterChoice.value))
function loadCodingStarter(){const code=codingStarter(language.value,starterChoice.value);if(!code)return; if(source.value.trim() && !window.confirm('Replace the current scratch source with a starter example? Saved drafts and official submissions are unaffected.'))return; source.value=code;stdin.value=starterChoice.value==='input'?'5\n':'';result.value=null;problem.value='';trace.value=null;draftMessage.value='Starter loaded into local scratch workspace only.'}
const currentLibraries=computed(()=>RUNTIME_LIBRARY_GUIDE[language.value]||{standard:[]})
watch(language,()=>{if(language.value!=='python' && runtimeProfile.value==='data-science')runtimeProfile.value='standard'})
const libraryBusy=ref(false)
async function checkInstalledLibraries(){
 if(busy.value||libraryBusy.value||testBusy.value||kind.value!=='console'||getAuthEpoch()!==ownerEpoch)return
 libraryBusy.value=true;problem.value='';result.value=null;trace.value=null;viewingHistoricalOutput.value=false
 const current=requestCurrent(),context=runContext('libraries')
 try{
  // Execute a fixed, tested module probe in the same sandbox as the editor.
  // The student's source remains untouched. Any missing dependency is reported.
  const probe=libraryProbe(language.value,runtimeProfile.value)
  const response=await api.studio.run({language:language.value,code:probe,input:'',runtime_profile:runtimeProfile.value})
  if(!current())return
  result.value=response;recordRun(response,false,context)
  draftMessage.value='Dependency check completed. Your editor source was not changed.'
 }catch(error){if(current()){problem.value=error?.message||'Library probe failed.';recordRun({status:'unavailable',stderr:problem.value},false,context)}}
 finally{libraryBusy.value=false}
}

const busy=ref(false)
const result=ref(null)
const projectEditor=ref(null)
const compilerMessages=computed(()=>parseCompilerDiagnostics(result.value?.stderr||problem.value))
const testCases=ref([{input:'',expected:'',comparison:'exact'}])
const testBusy=ref(false),stopExamples=ref(false),exampleRunMessage=ref('')
const testResults=ref([])
const suiteJson=ref(''),suiteOpen=ref(false),suiteError=ref('')
const suiteSummary=computed(()=>({passed:testResults.value.filter(r=>r.verdict==='pass').length,completed:testResults.value.length,total:testCases.value.length}))
function exportSuiteToEditor(){try{suiteJson.value=exportLocalSuite(testCases.value);suiteOpen.value=true;suiteError.value=''}catch(e){suiteError.value=e.message}}
function downloadSuite(){try{downloadFile(exportLocalSuite(testCases.value),'edusphere-local-examples.json','application/json;charset=utf-8');suiteError.value=''}catch(e){suiteError.value=e.message}}
function applySuite(){
 if(testBusy.value)return
 try{const candidate=importLocalSuite(suiteJson.value);if(!window.confirm('Replace local examples with the imported suite?'))return;testCases.value=candidate;suiteError.value='';draftMessage.value='Local example suite imported. Run it again to refresh results.'}catch(e){suiteError.value=e.message}
}
function moveTestCase(index,delta){const to=index+delta;if(testBusy.value||to<0||to>=testCases.value.length)return;const cases=[...testCases.value];[cases[index],cases[to]]=[cases[to],cases[index]];testCases.value=cases}

function addTestCase(){if(testCases.value.length<3)testCases.value=[...testCases.value,{input:'',expected:'',comparison:'exact'}]}
function removeTestCase(index){if(testCases.value.length>1)testCases.value=testCases.value.filter((_,i)=>i!==index)}
let examplesGeneration=0
async function runLocalTests(onlyIndex=null){
 if(busy.value||testBusy.value||libraryBusy.value||kind.value!=='console'||getAuthEpoch()!==ownerEpoch)return
 testBusy.value=true;stopExamples.value=false;exampleRunMessage.value='';testResults.value=[];problem.value=''
 const ticket=++examplesGeneration,epoch=getAuthEpoch(),runLanguage=language.value,profile=runtimeProfile.value
 const current=()=>ticket===examplesGeneration&&epoch===getAuthEpoch()
 try{
   const code=singleFile.value?source.value:encodeProject(runLanguage,source.value,helperFiles.value)
   const examples=snapshotExamples(testCases.value)
   const outcome=await runExampleBatch(examples,{current,shouldStop:()=>stopExamples.value,onlyIndex,
    execute:test=>api.studio.run({language:runLanguage,code,input:test.input,runtime_profile:profile}),
    onResult:(response,test,i)=>{
     const status=response?.status||'unavailable'
     const verdict=exampleVerdict(response,test)
     const stdout=String(response?.stdout??''),stderr=String(response?.stderr??'')
     testResults.value=[...testResults.value,{index:i+1,verdict,status,comparison:test.comparison,expected:test.expected_output,stdout:stdout.slice(0,4096),stderr:stderr.slice(0,4096),truncated:stdout.length>4096||stderr.length>4096,difference:verdict==='mismatch'&&test.comparison==='exact'?firstExactDifference(stdout,test.expected_output):null}]
     recordRun(response,false,{language:runLanguage,profile,operation:`example ${i+1}`})
    }})
   if(current()){
    if(outcome.reason==='stopped')exampleRunMessage.value='Stopped after the current example; remaining examples were not run.'
    else if(outcome.reason==='unavailable')exampleRunMessage.value='Judge unavailable; no further examples were dispatched.'
    else if(onlyIndex!==null)exampleRunMessage.value=`Ran example ${onlyIndex+1} only. Results show this run, not the full suite.`
   }
 }catch(e){if(current()){problem.value=e.message||'Local tests failed.';exampleRunMessage.value='Example run interrupted; remaining examples were not run.'}}
 finally{testBusy.value=false;stopExamples.value=false}
}
watch([sourceByLanguage,helpersByLanguage,language,fileMode,runtimeProfile,kind,testCases],()=>{examplesGeneration++;testResults.value=[];exampleRunMessage.value=''},{deep:true,flush:'sync'})
onUnmounted(()=>{examplesGeneration++;runGeneration++})
const problem=ref('')
const trace=ref(null)
// Phase 12: bounded, in-memory execution history. Never stores student source or API tokens.
const runHistory=ref([])
const viewingHistoricalOutput=ref(false)
function recordRun(response, isDebug=false,context=runContext(isDebug?'debug':'run')){
  const entry={id:`${Date.now()}-${Math.random().toString(16).slice(2)}`,time:Date.now(),...context,
    status:String(response?.status||'unavailable').slice(0,40),
    stdout:String(response?.stdout||'').slice(0,8000),stderr:String(response?.stderr||'').slice(0,8000),
    exit_code:response?.exit_code??null,execution_time_ms:response?.execution_time_ms??null,debug:isDebug}
  runHistory.value=[entry,...runHistory.value].slice(0,12)
}
function showHistoricalOutput(entry){
  result.value={...entry};problem.value='';trace.value=null;viewingHistoricalOutput.value=true
}
async function copyRunOutput(){
  try{
    if(!result.value&&!problem.value)return
    await navigator.clipboard.writeText(`Status: ${result.value?.status||'unavailable'}\nSTDOUT:\n${result.value?.stdout||''}\nSTDERR:\n${result.value?.stderr||problem.value||''}`)
    draftMessage.value='Compiler output copied to clipboard.'
  }catch{draftMessage.value='Clipboard unavailable. You can select and copy output directly.'}
}
const singleFile=computed(()=>fileMode.value==='single')
function capturePracticeJob(){
 if(runtimeProfile.value!=='standard'||kind.value!=='console')throw new Error('Queue supports standard console runs only.')
 return {language:language.value,code:singleFile.value?source.value:encodeProject(language.value,source.value,helperFiles.value),input:stdin.value}
}
watch([sourceByLanguage,helpersByLanguage,language,kind,fileMode,runtimeProfile,stdin],()=>{runGeneration++;result.value=null;problem.value='';trace.value=null;viewingHistoricalOutput.value=false},{deep:true,flush:'sync'})
async function compileAndRun(debug=false,breakpoints={}){
 if(busy.value||libraryBusy.value||testBusy.value||kind.value!=='console'||getAuthEpoch()!==ownerEpoch)return
 busy.value=true;result.value=null;problem.value='';trace.value=null;viewingHistoricalOutput.value=false
 const current=requestCurrent(),context=runContext(debug?'debug':'run')
 try{
  const code=singleFile.value?source.value:encodeProject(language.value,source.value,helperFiles.value)
  const response=await api.studio.run({language:language.value,code,input:stdin.value,debug,breakpoints:debug?breakpoints:{},runtime_profile:runtimeProfile.value})
  if(!current())return
  result.value=response
  recordRun(response,debug,context)
  if(debug)trace.value=response
 }catch(error){if(current()){problem.value=error?.message||'The compiler could not be reached.';recordRun({status:'unavailable',stderr:problem.value},debug,context)}}
 finally{busy.value=false}
}

const webSingleModes=[
 {id:'html',name:'HTML',ext:'html',preview:true},
 {id:'css',name:'CSS',ext:'css',preview:true},
 {id:'javascript',name:'Browser JavaScript',ext:'js',preview:true},
 {id:'typescript',name:'Browser TypeScript',ext:'ts',preview:false},
 {id:'jsx',name:'React JSX',ext:'jsx',preview:false},
 {id:'tsx',name:'React TSX',ext:'tsx',preview:false},
 {id:'vue',name:'Vue component',ext:'vue',preview:false},
 {id:'svelte',name:'Svelte component',ext:'svelte',preview:false},
 {id:'astro',name:'Astro component',ext:'astro',preview:false},
 {id:'scss',name:'SCSS',ext:'scss',preview:false},
 {id:'json',name:'JSON',ext:'json',preview:false},
 {id:'jquery',name:'jQuery (source)',ext:'js',preview:false},
 {id:'bootstrap',name:'Bootstrap (source)',ext:'html',preview:false},
 {id:'angular',name:'Angular component (TS)',ext:'ts',preview:false},
 {id:'angularjs',name:'AngularJS 1.x (source)',ext:'js',preview:false},
 ...EXTRA_WEB_MODES,
]
const chosenPreset=ref('vanilla')
const angularVersion=ref('22')
const currentPreset=ref('vanilla')
const explorerVisible=ref(true)
const ideTheme=ref('dark')
function changeTheme(){ideTheme.value=ideTheme.value==='dark'?'light':'dark'}

function studioShortcut(event){
 if(!(event.ctrlKey||event.metaKey)||event.altKey)return
 const key=event.key.toLowerCase()
 if(key==='s'){event.preventDefault();event.stopPropagation();exportFile()}
 if(key==='b'){event.preventDefault();event.stopPropagation();explorerVisible.value=!explorerVisible.value}
 if(key==='f'&&event.shiftKey){event.preventDefault();event.stopPropagation();void toggleFullscreen()}
}
const buildCommand=computed(()=>{
 if(kind.value!=='web'||singleFile.value||canPreviewWeb.value)return ''
 const id=currentPreset.value
 if(['react-js','react-ts','vue','svelte','typescript-web','jquery','bootstrap'].includes(id))return 'npm install\nnpm run dev'
 if(id==='astro')return 'npm install\nnpm run dev  # after placing the page under src/pages'
 return ''
})
const webNote=ref('Only HTML/CSS/browser JavaScript and escaped Markdown reading previews run locally. A framework compiler not installed in Studio requires a separate toolchain. The ten console languages use the existing Docker judge.')
const singleWebType=ref('html')
const singleWebSources=ref({
  html:'<style>body{font-family:system-ui;padding:24px}button{background:#116b68;color:white;border:0;padding:10px 16px;border-radius:7px}</style>\n<h1>Hello, EduSphere!</h1>\n<button id="action">Click me</button>\n<p id="answer"></p>',
 css:'body { font-family: system-ui; padding: 24px; background: #eef7f5; }\nh1 { color: #176b65; }',
 javascript:'document.getElementById("action").addEventListener("click", () => {\n  document.getElementById("answer").textContent = "JavaScript works!";\n  console.log("Clicked");\n});',
 typescript:'const greeting: string = "Hello from TypeScript";\nconsole.log(greeting);',
 jsx:'export default function App() {\n  return <h1>Hello from React JSX</h1>;\n}',
 tsx:'type Props = { name: string };\nexport default function App({ name }: Props) {\n  return <h1>Hello, {name}</h1>;\n}',
 vue:'<script setup lang="ts">\nconst message: string = "Hello from Vue"\n<\/script>\n<template>\n  <h1>{{ message }}</h1>\n</template>',
 svelte:'<script lang="ts">\n  let count = 0;\n<\/script>\n<button on:click={() => count++}>Clicks: {count}</button>',
 astro:'---\nconst title = "Hello from Astro";\n---\n<h1>{title}</h1>',
 scss:'$primary: #176b65;\nh1 { color: $primary; }',
 json:'{\n  "title": "My web project",\n  "version": 1\n}',
 jquery:'// Requires jQuery installed with a trusted build pipeline.\n$("#button").on("click", () => console.log("jQuery works"));',
 bootstrap:'<!-- Build this with locally bundled Bootstrap CSS and JS. -->\n<main class="container mt-4"><h1>Bootstrap starter</h1></main>',
 angular:'import { Component } from "@angular/core";\n@Component({ selector: "app-root", standalone: true, template: "<h1>Hello Angular</h1>" })\nexport class AppComponent {}',
 angularjs:'// AngularJS 1.x is end of life. Requires local AngularJS runtime.\nangular.module("app", []).controller("Home", function ($scope) { $scope.title = "Hello"; });',
 ...EXTRA_WEB_SOURCES,
})
const webSingle=computed({
 get:()=>singleWebSources.value[singleWebType.value]||'',
 set:value=>singleWebSources.value={...singleWebSources.value,[singleWebType.value]:value},
})
const selectedWebMode=computed(()=>webSingleModes.find(x=>x.id===singleWebType.value)||webSingleModes[0])
const canPreviewWeb=computed(()=>{if(singleFile.value)return selectedWebMode.value.preview;try{validateWebFiles(webFiles.value);return ['vanilla','docs-static'].includes(currentPreset.value)||(currentPreset.value==='custom'&&!assembleWebFiles(webFiles.value).uncompiled.length)}catch{return false}})
const auxiliaryFileActive=computed(()=>kind.value==='web'&&!singleFile.value&&/\.(?:md|yaml|yml|xml|sql|graphql|gql|toml)$/.test(activeWeb.value))

const webFiles=ref({
 'index.html':'<h1>Welcome to EduSphere</h1>\n<button id="hello">Click me</button>\n<p id="answer"></p>',
 'style.css':'body { font-family: system-ui; padding: 24px; }\nh1 { color: #176b65; }',
 'script.js':'document.getElementById("hello").addEventListener("click", () => {\n  document.getElementById("answer").textContent = "JavaScript is working!";\n  console.log("Button clicked");\n});',
})
const activeWeb=ref('index.html')
function loadWebStarter(){
 if(!window.confirm('Replace the current web-project files with the selected starter? Export your work first if needed.'))return
 try{
  const starter=createWebStarter(chosenPreset.value,angularVersion.value)
  validateWebFiles(starter.files)
  webFiles.value={...starter.files}
  activeWeb.value=starter.primary
  currentPreset.value=chosenPreset.value
  kind.value='web'
  fileMode.value='multi'
  preview.value='';logs.value=[];webError.value='';previewWarning.value=''
  webNote.value=starter.note
 }catch(error){webError.value=error?.message||'Could not create project.'}
}
const webIndentSize=ref(2)
const webLines=computed(()=>Math.min(1000,webDraft.value.split('\n').length))
const webGutter=ref(null)
const webInput=ref(null),webCaret=ref(0),webFindOpen=ref(false),webFindQuery=ref(''),webFindInput=ref(null),webImportInput=ref(null)
const webReplaceOpen=ref(false),webReplaceText=ref(''),webCaseSensitive=ref(false),webGotoOpen=ref(false),webGotoLine=ref(1)
const webPosition=computed(()=>{const prefix=webDraft.value.slice(0,webCaret.value),lines=prefix.split('\n');return {line:lines.length,column:lines.at(-1).length+1}})
const webMatches=computed(()=>{const q=webCaseSensitive.value?webFindQuery.value:webFindQuery.value.toLowerCase(),text=webCaseSensitive.value?webDraft.value:webDraft.value.toLowerCase();if(!q)return 0;let n=0,pos=0;while((pos=text.indexOf(q,pos))>=0&&n<500){n++;pos+=q.length}return n})
function webCursor(event){webCaret.value=event.target.selectionStart||0}
async function openWebFind(){
 const input=webInput.value
 if(input&&input.selectionEnd>input.selectionStart&&input.selectionEnd-input.selectionStart<=80)webFindQuery.value=webDraft.value.slice(input.selectionStart,input.selectionEnd)
 webFindOpen.value=true;await nextTick();webFindInput.value?.focus();webFindInput.value?.select()
}
function findWeb(reverse=false){
 const needle=webCaseSensitive.value?webFindQuery.value:webFindQuery.value.toLowerCase(),value=webCaseSensitive.value?webDraft.value:webDraft.value.toLowerCase(),input=webInput.value
 if(!needle||!input)return
 let at=reverse?value.lastIndexOf(needle,Math.max(0,input.selectionStart-1)):value.indexOf(needle,input.selectionEnd)
 if(at<0)at=reverse?value.lastIndexOf(needle):value.indexOf(needle)
 if(at<0)return
 input.focus();input.setSelectionRange(at,at+needle.length);webCursor({target:input});syncHighlight({target:input})
}
async function replaceWeb(all=false){
 if(!webFindQuery.value)return
 try{
  const input=webInput.value
  const result=replaceLiteral(webDraft.value,webFindQuery.value,webReplaceText.value,{all,caseSensitive:webCaseSensitive.value,start:input?.selectionStart||0,end:input?.selectionEnd||0})
  if(!result.count){webError.value='No matching text was found in this file.';return}
  if(all&&!window.confirm(`Replace ${result.count} match(es) in this scratch file?`))return
  webDraft.value=result.text;webError.value='';draftMessage.value=`Replaced ${result.count} occurrence(s) in the current scratch file.`
  await nextTick();input?.focus();input?.setSelectionRange(result.caret,result.caret);webCaret.value=result.caret
 }catch(error){webError.value=error.message||'Replace failed.'}
}
async function gotoWebLine(){
 try{
  const line=Number(webGotoLine.value),offset=lineOffset(webDraft.value,line),input=webInput.value
  if(!input)return
  viewMode.value='editor';webGotoOpen.value=false
  await nextTick();input.focus();input.setSelectionRange(offset,offset);webCaret.value=offset
  input.scrollTop=Math.max(0,(line-4)*21);syncHighlight({target:input});webError.value=''
 }catch(error){webError.value=error.message||'Invalid line number.'}
}
function formatCurrentJson(){
 if(kind.value!=='web'||!singleFile.value||singleWebType.value!=='json')return
 try{const formatted=formatJsonSource(webDraft.value);if(webDraft.value!==formatted&&window.confirm('Pretty-print the current JSON scratch file?'))webDraft.value=formatted;webError.value='';draftMessage.value='JSON syntax validated.'}
 catch(error){webError.value='Invalid JSON: '+error.message}
}
function openBuildHelp(){
 viewMode.value='output';previewWarning.value=singleFile.value?`${selectedWebMode.value.name} is source editing/export only. Use a trusted local toolchain. No code is executed in the LMS preview.`:'This project needs a separate trusted framework build. Download its ZIP and follow the guide below.'
 draftMessage.value='Build and source guidance opened in the output panel.'
}
async function studioSearchAction(){
 viewMode.value='editor';await nextTick()
 if(kind.value==='web')await openWebFind();else await projectEditor.value?.openFind?.()
}
async function studioSourceAction(){
 viewMode.value='editor';await nextTick()
 if(kind.value==='web')webInput.value?.focus();else projectEditor.value?.focusSource?.()
}
function studioExplorerAction(){explorerVisible.value=true;viewMode.value='split';draftMessage.value='File explorer shown.'}
async function copyBrowserOutput(){
 if(!logs.value.length){draftMessage.value='No browser messages to copy. Run the preview first.';return}
 try{await navigator.clipboard.writeText(logs.value.join('\n'));draftMessage.value='Browser console messages copied.'}
 catch{draftMessage.value='Clipboard unavailable; select the messages to copy manually.'}
}
function clearBrowserOutput(){logs.value=[];draftMessage.value='Browser console cleared; the preview remains loaded.'}

const newWebName=ref('')
const projectFind=ref(''),projectReplace=ref(''),projectMatchCase=ref(false),projectToolsMessage=ref('')
const projectSearch=computed(()=>{
 if(kind.value!=='web'||singleFile.value||!projectFind.value)return {matches:[],error:''}
 try{return {matches:searchWebProject(webFiles.value,projectFind.value,{caseSensitive:projectMatchCase.value}),error:''}}catch(e){return {matches:[],error:e.message}}
})
function changeActiveWebFile(copy=false){
 try{const name=newWebName.value.trim(),candidate=changeWebFile(webFiles.value,activeWeb.value,name,{copy});if(!copy&&!window.confirm('Rename this file? References inside source files will not be rewritten.'))return;webFiles.value=candidate;activeWeb.value=name;newWebName.value='';webError.value='';projectToolsMessage.value=copy?'File duplicated.':'File renamed; review references to the original name.'}catch(e){webError.value=e.message}
}
async function openProjectMatch(match){
 if(!Object.hasOwn(webFiles.value,match.file))return
 activeWeb.value=match.file;viewMode.value='editor';await nextTick();const input=webInput.value
 if(input){input.focus();input.setSelectionRange(match.start,match.end);webCaret.value=match.start;input.scrollTop=Math.max(0,(match.line-4)*21);syncHighlight({target:input})}
}
function applyProjectReplacement(){
 try{const plan=replaceWebProject(webFiles.value,projectFind.value,projectReplace.value,{caseSensitive:projectMatchCase.value});if(!plan.count)return;if(!window.confirm(`Replace ${plan.count} matches across ${plan.fileCount} files? This changes scratch source only.`))return;webFiles.value=plan.files;projectToolsMessage.value=`Replaced ${plan.count} matches across ${plan.fileCount} files.`;webError.value=''}catch(e){webError.value=e.message}
}

const webError=ref('')
const webTokens=computed(()=>colorizeWebCode(webDraft.value,webFileLanguage.value))
const webFileLanguage=computed(()=>{
 if(singleFile.value)return singleWebType.value
 const name=activeWeb.value
 if(/\.(css|scss)$/.test(name))return name.endsWith('.scss')?'scss':'css'
 if(/\.json$/.test(name))return 'json'
 if(/\.md$/.test(name))return 'markdown'
 if(/\.ya?ml$/.test(name))return 'yaml'
 if(/\.xml$/.test(name))return 'xml'
 if(/\.sql$/.test(name))return 'sql'
 if(/\.(?:graphql|gql)$/.test(name))return 'graphql'
 if(/\.rs$/.test(name))return 'rust'
 if(/\.kt$/.test(name))return 'kotlin'
 if(/\.sh$/.test(name))return 'shell'
 if(/\.toml$/.test(name))return 'toml'
 if(/\.py$/.test(name))return 'python-source'
 if(/\.(ts|tsx)$/.test(name))return name.endsWith('.tsx')?'tsx':'typescript'
 if(/\.(js|jsx)$/.test(name))return name.endsWith('.jsx')?'jsx':'javascript'
 if(/\.(vue|svelte|astro)$/.test(name))return name.split('.').at(-1)
 return 'html'
})
const webDraft=computed({
 get:()=>singleFile.value?webSingle.value:(webFiles.value[activeWeb.value]||''),
 set:v=>{if(singleFile.value)webSingle.value=v;else webFiles.value={...webFiles.value,[activeWeb.value]:v}},
})
const webNames=computed(()=>Object.keys(webFiles.value).sort((a,b)=>a==='index.html'?-1:b==='index.html'?1:a.localeCompare(b)))
const nameRule=/^[A-Za-z_][A-Za-z0-9_.-]{0,48}\.(?:html|css|scss|js|ts|jsx|tsx|vue|svelte|astro|json|svg|md|yaml|yml|xml|sql|graphql|gql|rs|kt|sh|toml|py)$/
function addWebFile(){
 webError.value='';const name=newWebName.value.trim()
 if(!nameRule.test(name)||name.includes('..')||webNames.value.some(x=>x.toLowerCase()===name.toLowerCase())){webError.value='Use a unique flat web filename with a supported extension (no paths or double dots).';return}
 if(webNames.value.length>=12){webError.value='Maximum twelve web-project files.';return}
 webFiles.value={...webFiles.value,[name]:''};activeWeb.value=name;newWebName.value=''
}
function removeWebFile(){
 if(activeWeb.value==='index.html')return
 if(!window.confirm(`Remove ${activeWeb.value} from the scratch project? Export it first if needed.`))return
 const next={...webFiles.value};delete next[activeWeb.value];webFiles.value=next;activeWeb.value='index.html'
}
const preview=ref('')
const frame=ref(null)
const previewToken=ref('')
const logs=ref([])
const previewWarning=ref('')
let webGeneration=0
watch([webFiles,singleWebSources,singleWebType,kind,fileMode,currentPreset],()=>{webGeneration++;preview.value='';previewToken.value='';logs.value=[];previewWarning.value=''},{deep:true,flush:'sync'})
function makeWebContent(){
 if(singleFile.value){
  if(singleWebType.value==='html')return {html:webSingle.value,css:'',js:''}
  if(singleWebType.value==='css')return {html:'<h1>CSS preview</h1><p>Inspect your styling in the preview.</p>',css:webSingle.value,js:''}
  if(singleWebType.value==='javascript')return {html:'<h1>JavaScript preview</h1><button id="action">Click me</button><p id="answer"></p>',css:'',js:webSingle.value}
  if(singleWebType.value==='markdown')return {html:renderMarkdownPreview(webSingle.value),css:MARKDOWN_PREVIEW_CSS,js:''}
  throw new Error('This source can be edited and exported, but needs a dedicated frontend compiler before it can run in the browser preview.')
 }
 return assembleWebFiles(webFiles.value)
}
function runPreview(){
 if(!canPreviewWeb.value){webError.value='This framework/source language needs a dedicated compiler; this preview only runs HTML, CSS and browser JavaScript.';preview.value='';return}
 webError.value=''
 previewWarning.value=''
 try{
  const unsupported=singleFile.value?[]:makeWebContent().uncompiled
  previewWarning.value=unsupported.length?`Not executed in browser preview: ${unsupported.join(', ')}. JSX/TSX and browser TypeScript require a React/browser compiler. Use the TypeScript console runner for Node.js code.`:''
  const token=(typeof crypto!=='undefined'&&crypto.randomUUID)?crypto.randomUUID():`${Date.now()}${Math.floor(Math.random()*100000)}`
  logs.value=[];previewToken.value=token;preview.value=buildPreviewSource(makeWebContent(),token)
  if(!previewWarning.value)logs.value=['Preview built. Test your page in the frame.']
 }catch(e){webError.value=e.message||'Web preview failed.'}
}
function onMessage(event){
 if(event.source!==frame.value?.contentWindow)return
 const item=event.data
 if(!item||item.edusphereWebStudio!==previewToken.value||!['log','warn','error'].includes(item.kind)||typeof item.message!=='string')return
 if(logs.value.length<100)logs.value.push(`${item.kind}: ${item.message.slice(0,1000)}`)
}
function downloadFile(content,name,mime='text/plain;charset=utf-8'){
 const url=URL.createObjectURL(new Blob([content],{type:mime}))
 const link=document.createElement('a');link.href=url;link.download=name;link.click()
 setTimeout(()=>URL.revokeObjectURL(url),500)
}
function exportProjectJson(){
 try{
  validateWebFiles(webFiles.value)
  downloadFile(JSON.stringify({format:'EDUSPHERE_WEB_STUDIO_V1',files:webFiles.value},null,2),'edusphere-web-project.json','application/json;charset=utf-8')
 }catch(error){webError.value=error?.message||'Project export failed.'}
}
function exportFile(){
 try{
  if(kind.value==='web'){
   if(!singleFile.value){
    validateWebFiles(webFiles.value)
    const readme=`# EduSphere exported frontend project\n\nTemplate: ${currentPreset.value}\n\n`+
     (canPreviewWeb.value?'This project uses standard HTML, CSS and browser JavaScript.\n':
     'This project requires a trusted local framework build. It does not execute in the EduSphere iframe.\n')+
     (buildCommand.value?'\nLocal build steps (install Node.js first):\n'+buildCommand.value+'\n':'\nCheck framework-specific CLI/scaffolding requirements before running.\n')+
     '\nReview all source and dependencies before running anything locally. No .env secrets are exported.\n'
    const readmeName=Object.keys(webFiles.value).some(name=>name.toLowerCase()==='readme.md')?null:'README.md'
    downloadFile(createSourceZip({...webFiles.value,...(readmeName?{[readmeName]:readme}:{})}),'edusphere-web-project.zip','application/zip')
   }else{
    const payload=singleWebType.value==='html'?buildExportHtml(makeWebContent()):webSingle.value
    downloadFile(payload,`web-studio.${selectedWebMode.value.ext}`)
   }
   return
  }
  if(!singleFile.value){
   downloadFile(compilerSourceZip(language.value,source.value,helperFiles.value),`${language.value}-source-project.zip`,'application/zip')
   return
  }
  const extension={python:'py',c:'c',cpp:'cpp',java:'java',go:'go',javascript:'js',typescript:'ts',ruby:'rb',php:'php',perl:'pl'}[language.value]||'txt'
  downloadFile(source.value,`${language.value}.${extension}`)
 }catch(error){if(kind.value==='web')webError.value=error?.message||'Export failed.';else problem.value=error?.message||'Export failed.'}
}
async function importWeb(event){
 const file=event.target.files?.[0]
 if(!file)return
 if(getAuthEpoch()!==ownerEpoch){event.target.value='';return}
 webError.value=''
 webGeneration++
 const current=studioRequestGate(getAuthEpoch,()=>webGeneration)
 try{
  if(file.size>(singleFile.value?130000:800000))throw new Error('Import exceeds the selected workspace size limit.')
  const text=await file.text()
  if(!current()||kind.value!=='web')return
  if(!window.confirm('Replace current scratch source with this import? Export existing work first if needed.'))return
  if(singleFile.value){
   if(text.length>40000)throw new Error('Single-file source exceeds 40,000 characters.')
   const extension=file.name.toLowerCase().split('.').at(-1)
   const mode=webSingleModes.find(item=>item.ext===({yml:'yaml',gql:'graphql'}[extension]||extension))
   if(!mode)throw new Error('Unsupported source extension.')
   singleWebType.value=mode.id
   singleWebSources.value={...singleWebSources.value,[mode.id]:text}
  }else{
   const document=JSON.parse(text)
   if(document?.format!=='EDUSPHERE_WEB_STUDIO_V1')throw new Error('Not an EduSphere web-project export.')
   validateWebFiles(document.files)
   webFiles.value={...document.files};activeWeb.value='index.html';currentPreset.value='custom';webNote.value='Imported source-only project. Only runnable HTML/CSS/JS can preview.'
  }
  preview.value='';logs.value=[]
 }catch(error){if(current())webError.value=error?.message||'Project import failed.'}
 finally{event.target.value=''}
}
function webKey(event){
 if((event.ctrlKey||event.metaKey)&&event.key.toLowerCase()==='f'){
  event.preventDefault();openWebFind();return
 }
 if((event.ctrlKey||event.metaKey)&&event.key.toLowerCase()==='s'){
  event.preventDefault();exportFile();return
 }
 if((event.ctrlKey||event.metaKey)&&event.key.toLowerCase()==='h'){event.preventDefault();webReplaceOpen.value=true;openWebFind();return}
 if((event.ctrlKey||event.metaKey)&&event.key.toLowerCase()==='g'){event.preventDefault();webGotoOpen.value=true;webGotoLine.value=webPosition.value.line;return}
 if(event.key==='Escape'&&webFindOpen.value){webFindOpen.value=false;webInput.value?.focus();return}
 if((event.ctrlKey||event.metaKey)&&event.key==='Enter'){event.preventDefault();canPreviewWeb.value?runPreview():openBuildHelp();return}
 if(event.isComposing||((event.ctrlKey||event.metaKey)&&!['[',']','/'].includes(event.key))||
    (event.altKey&&!(event.shiftKey&&event.key==='ArrowDown')))return
 const input=event.target
 const change=editCodeWithKey(webDraft.value,event.key,input.selectionStart,input.selectionEnd,webFileLanguage.value,{
   indentSize:webIndentSize.value,shiftKey:event.shiftKey,ctrlKey:event.ctrlKey,metaKey:event.metaKey,altKey:event.altKey,
 })
 if(!change)return
 event.preventDefault()
 webDraft.value=change.text
 requestAnimationFrame(()=>{
  if(!input.isConnected)return
  input.setSelectionRange(change.start,change.end)
  webCursor({target:input});syncHighlight({target:input})
 })
}
// Phase 12 scratch drafts: entirely local, deliberately not uploaded to Oracle.
const deviceDrafts=ref(false)
const draftMessage=ref('')
const savedStudioDraft=ref(null)
const studioDraftKey=computed(()=>draftKey({username:auth.state.user?.username,role:auth.state.user?.role,kind:'studio'}))
let studioSaveTimer=null,studioPending=null
const initialStudioKey=studioDraftKey.value
const studioOwnerCurrent=()=>!!initialStudioKey&&studioDraftKey.value===initialStudioKey&&getAuthEpoch()===ownerEpoch

const consoleTransferOpen=ref(false),consoleTransferText=ref(''),consoleTransferError=ref('')
let consoleReadGeneration=0
function invalidateConsoleRead(){consoleReadGeneration++}
const consoleTransferAllowed=()=>studioOwnerCurrent()&&kind.value==='console'&&!busy.value&&!libraryBusy.value&&!testBusy.value
function currentConsoleProject(){
 return {format:CONSOLE_PROJECT_FORMAT,language:language.value,fileMode:fileMode.value,main:source.value,files:singleFile.value?{}:JSON.parse(helperFiles.value),stdin:stdin.value,runtimeProfile:runtimeProfile.value,cases:testCases.value}
}
function downloadConsoleProject(){
 if(!consoleTransferAllowed())return
 try{downloadFile(exportConsoleProject(currentConsoleProject()),`edusphere-${language.value}-project.json`,'application/json;charset=utf-8');consoleTransferError.value=''}catch(e){consoleTransferError.value=e.message}
}
function copyConsoleProjectToEditor(){
 if(!consoleTransferAllowed())return
 try{consoleReadGeneration++;consoleTransferText.value=exportConsoleProject(currentConsoleProject());consoleTransferError.value=''}catch(e){consoleTransferError.value=e.message}
}
async function readConsoleProjectFile(event){
 const file=event.target.files?.[0];event.target.value=''
 if(!file||!consoleTransferAllowed())return
 const ticket=++consoleReadGeneration,epoch=getAuthEpoch()
 try{
  if(file.size>MAX_PROJECT_IMPORT_BYTES)throw Error('Console project exceeds import limit.')
  const text=await file.text()
  if(ticket!==consoleReadGeneration||epoch!==getAuthEpoch()||!consoleTransferAllowed())return
  importConsoleProject(text) // validate before offering to apply
  consoleTransferText.value=text;consoleTransferError.value=''
 }catch(e){if(ticket===consoleReadGeneration&&epoch===getAuthEpoch()&&consoleTransferAllowed())consoleTransferError.value=e.message}
}
function applyConsoleProject(candidate){
 if(!consoleTransferAllowed())return
 if(savedStudioDraft.value){consoleTransferError.value='Restore or discard the protected browser draft first.';return}
 if(!window.confirm(`Replace ${candidate.language} scratch source and helper files, runtime, input and local examples? Other language source and web projects remain unchanged.`))return
 // Candidate is fully validated before any editor state changes.
 language.value=candidate.language;fileMode.value=candidate.fileMode
 sourceByLanguage.value={...sourceByLanguage.value,[candidate.language]:candidate.main}
 helpersByLanguage.value={...helpersByLanguage.value,[candidate.language]:JSON.stringify(candidate.files,null,2)}
 stdin.value=candidate.stdin;runtimeProfile.value=candidate.runtimeProfile;testCases.value=candidate.cases
 result.value=null;trace.value=null;problem.value='';testResults.value=[];exampleRunMessage.value=''
 consoleTransferError.value='';draftMessage.value='Console scratch project loaded. Nothing was executed or submitted.'
}
function applyConsoleJson(){
 if(!consoleTransferAllowed())return
 try{applyConsoleProject(importConsoleProject(consoleTransferText.value))}catch(e){consoleTransferError.value=e.message}
}
function loadModularStarter(){
 if(!consoleTransferAllowed())return
 try{applyConsoleProject(modularStarter(language.value))}catch(e){consoleTransferError.value=e.message}
}
watch([studioDraftKey,kind],()=>{consoleReadGeneration++;consoleTransferText.value='';consoleTransferError.value='';consoleTransferOpen.value=false},{flush:'sync'})
onUnmounted(()=>{consoleReadGeneration++})

function cancelStudioSave(){if(studioSaveTimer)clearTimeout(studioSaveTimer);studioSaveTimer=null;studioPending=null}
watch(studioDraftKey,()=>{cancelStudioSave();savedStudioDraft.value=null;runHistory.value=[];runGeneration++;examplesGeneration++;webGeneration++;result.value=null;testResults.value=[];trace.value=null;preview.value='';previewToken.value='';logs.value=[]},{flush:'sync'})
function snapshotStudio(){
 if(!studioOwnerCurrent())return null
 return {key:initialStudioKey,label:'EduSphere Code Studio',device:deviceDrafts.value,data:{
  kind:kind.value,fileMode:fileMode.value,language:language.value,
  sourceByLanguage:{...sourceByLanguage.value},helpersByLanguage:{...helpersByLanguage.value},
  stdin:stdin.value,runtimeProfile:runtimeProfile.value,testCases:validateLocalSuite(testCases.value),
  singleWebType:singleWebType.value,singleWebSources:{...singleWebSources.value},
  webFiles:{...webFiles.value},activeWeb:activeWeb.value,
  currentPreset:currentPreset.value,chosenPreset:chosenPreset.value,angularVersion:angularVersion.value,
 }}
}
function persistStudio(snapshot,device=snapshot?.device){
 if(!snapshot||!studioOwnerCurrent()||savedStudioDraft.value)return
 const result=saveDraft(snapshot.key,snapshot.data,{device,label:snapshot.label})
 draftMessage.value=result.ok?(result.mode==='device'?'Saved on this device':'Saved in this tab'):`Draft save failed: ${result.reason}`
 if(result.ok)savedStudioDraft.value=null
}
function queueStudioDraft(){
 if(savedStudioDraft.value){draftMessage.value='Saved scratch project protected. Restore or discard it before autosaving.';return}
 let next
 try{next=snapshotStudio()}catch(e){cancelStudioSave();draftMessage.value=`Draft save paused: ${e.message}`;return}
 if(!next)return
 studioPending=next
 draftMessage.value='Saving scratch work…'
 if(studioSaveTimer)clearTimeout(studioSaveTimer)
 studioSaveTimer=setTimeout(()=>{studioSaveTimer=null;const pending=studioPending;studioPending=null;persistStudio(pending)},700)
}
function flushStudioDraft(){
 if(studioSaveTimer)clearTimeout(studioSaveTimer)
 studioSaveTimer=null
 if(studioPending){const pending=studioPending;studioPending=null;persistStudio(pending)}
}
function saveStudioNow(){
 if(savedStudioDraft.value){draftMessage.value='Restore or discard the saved copy before saving new work.';return}
 cancelStudioSave();try{persistStudio(snapshotStudio())}catch(e){draftMessage.value=`Draft save failed: ${e.message}`}
}
function restoreStudioDraft(){
 const entry=savedStudioDraft.value
 if(!entry||!studioOwnerCurrent())return
 const d=entry.data
 if(!d||!['console','web'].includes(d.kind)||!['single','multi'].includes(d.fileMode)||
    !languages.some(item=>item.id===d.language)||
    !webSingleModes.some(item=>item.id===d.singleWebType)){
  draftMessage.value='Saved project cannot be restored: invalid mode.';return
 }
 try{
  const programSources={...templates}
  for(const item of languages){
   const text=d.sourceByLanguage?.[item.id]
   if(typeof text==='string'&&text.length<=40000)programSources[item.id]=text
  }
  const programHelpers=Object.fromEntries(languages.map(item=>[item.id,'{}']))
  for(const item of languages){
   const text=d.helpersByLanguage?.[item.id]
   if(typeof text==='string'&&text.length<40000){encodeProject(item.id,programSources[item.id],text);programHelpers[item.id]=text}
  }
  validateWebFiles(d.webFiles)
  const recoveredCases=d.testCases===undefined?[{input:'',expected:'',comparison:'exact'}]:validateLocalSuite(d.testCases)
  if(!window.confirm('Restore the saved scratch project and replace current editor content?'))return
  cancelStudioSave()
  const webSingles={...singleWebSources.value}
  for(const item of webSingleModes){
   const text=d.singleWebSources?.[item.id]
   if(typeof text==='string'&&text.length<=40000)webSingles[item.id]=text
  }
  kind.value=d.kind;fileMode.value=d.fileMode;language.value=d.language
  sourceByLanguage.value=programSources;helpersByLanguage.value=programHelpers
  stdin.value=typeof d.stdin==='string'?d.stdin.slice(0,4096):''
  runtimeProfile.value=['standard','teaching-libraries',...(d.language==='python'?['data-science']:[])].includes(d.runtimeProfile)?d.runtimeProfile:'standard'
  singleWebType.value=d.singleWebType;singleWebSources.value=webSingles
  webFiles.value={...d.webFiles}
  activeWeb.value=Object.hasOwn(d.webFiles,d.activeWeb)?d.activeWeb:Object.keys(d.webFiles)[0]
  currentPreset.value=WEB_PROJECT_PRESETS.some(p=>p.id===d.currentPreset)?d.currentPreset:'custom'
  chosenPreset.value=WEB_PROJECT_PRESETS.some(p=>p.id===d.chosenPreset)?d.chosenPreset:'vanilla'
  angularVersion.value=ANGULAR_VERSIONS.some(v=>v.value===d.angularVersion)?d.angularVersion:'22'
  testCases.value=recoveredCases
  deviceDrafts.value=entry.mode==='device'
  savedStudioDraft.value=null
  preview.value='';result.value=null;logs.value=[];trace.value=null
  draftMessage.value='Scratch project restored. Run again to see fresh results.'
 }catch(error){draftMessage.value=`Cannot restore this draft: ${error.message}`}
}
function discardStudioDraft(){
 if(!studioOwnerCurrent()||!window.confirm('Delete the saved browser copy? Current editor source stays unchanged.'))return
 cancelStudioSave();deleteDraft(studioDraftKey.value)
 savedStudioDraft.value=null
 draftMessage.value='Browser copy deleted; current editor source is unchanged.'
}
watch([kind,fileMode,language,sourceByLanguage,helpersByLanguage,stdin,runtimeProfile,singleWebType,singleWebSources,webFiles,activeWeb,currentPreset,chosenPreset,angularVersion,testCases],queueStudioDraft,{deep:true})
watch(deviceDrafts,()=>{if(!savedStudioDraft.value)saveStudioNow()})
const webHighlight=ref(null)
function syncHighlight(event){if(webHighlight.value){webHighlight.value.scrollTop=event.target.scrollTop;webHighlight.value.scrollLeft=event.target.scrollLeft}if(webGutter.value)webGutter.value.scrollTop=event.target.scrollTop}
onMounted(()=>{
 try{if(window.localStorage.getItem('edusphere-studio-theme')==='light')ideTheme.value='light'}catch{}
 window.addEventListener('message',onMessage)
 savedStudioDraft.value=studioOwnerCurrent()?readDraft(initialStudioKey):null
 if(savedStudioDraft.value)draftMessage.value='Saved scratch project found. Restore or discard it before autosave can replace it.'
 window.addEventListener('pagehide',flushStudioDraft)
})
watch(ideTheme,mode=>{try{window.localStorage.setItem('edusphere-studio-theme',mode)}catch{}})
onUnmounted(()=>{webGeneration++;window.removeEventListener('message',onMessage);window.removeEventListener('pagehide',flushStudioDraft);flushStudioDraft()})
</script>
<template>
  <section ref="fullscreenTarget" class="ide-shell" :class="{'ide-theme-light':ideTheme==='light','ide-immersive':fullscreenActive}" aria-label="EduSphere integrated development environment" @keydown.capture="studioShortcut">
    <header class="ide-toolbar">
      <div class="ide-brand"><span class="ide-brand-logo">◈</span><strong>EduSphere Studio</strong><span class="ide-version">Preview 7C · Studio workspace</span></div>
      <label class="ide-pick">Workspace
        <select v-model="kind" aria-label="Workspace type"><option value="console">Single / multi-file compiler</option><option value="web">Frontend technology</option></select>
      </label>
      <label class="ide-pick">Layout
        <select v-model="fileMode" aria-label="Single or multi-file"><option value="single">Single file</option><option value="multi">Multi-file</option></select>
      </label>
      <label v-if="kind==='console'" class="ide-pick">Language
        <select v-model="language" aria-label="Compiler language"><option v-for="item in languages" :key="item.id" :value="item.id">{{item.name}}</option></select>
      </label>
      <template v-else>
        <label v-if="singleFile" class="ide-pick">Source type
          <select v-model="singleWebType" aria-label="Frontend source type"><option v-for="m in webSingleModes" :key="m.id" :value="m.id">{{m.name}}</option></select>
        </label>
        <template v-else>
          <label class="ide-pick">Project starter
            <select v-model="chosenPreset" aria-label="Frontend project starter"><option v-for="p in WEB_PROJECT_PRESETS" :key="p.id" :value="p.id">{{p.label}}</option></select>
          </label>
          <label v-if="chosenPreset==='angular'" class="ide-pick">Angular version
            <select v-model="angularVersion" aria-label="Angular version"><option v-for="v in ANGULAR_VERSIONS" :key="v.value" :value="v.value">{{v.label}} · {{v.support}}</option></select>
          </label>
          <button type="button" class="ide-btn" @click="loadWebStarter">Load starter</button>
        </template>
      </template>
      <label v-if="kind==='console'" class="ide-pick">Runtime
        <select v-model="runtimeProfile" aria-label="Runtime dependency profile"><option value="standard">Standard (base)</option><option value="teaching-libraries">Teaching libraries (optional)</option><option v-if="language==='python'" value="data-science">Python data science (optional)</option></select>
      </label>
      <span class="ide-toolbar-grow"></span>
      <label class="ide-pick">View
        <select v-model="viewMode" aria-label="Studio panel layout"><option value="split">Editor + output</option><option value="editor">Editor only</option><option value="output">Output / preview only</option></select>
      </label>
      <label v-if="viewMode==='split'" class="ide-pick">Editor width
        <input type="range" v-model.number="editorShare" min="40" max="70" step="5" aria-label="Editor split percentage" :aria-valuetext="`${editorShare}% editor width`" />
      </label>
      <button type="button" class="ide-btn" :aria-pressed="fullscreenActive" @click="toggleFullscreen">{{fullscreenActive?'Exit fullscreen':'⛶ Fullscreen'}}</button>
      <button type="button" class="ide-btn" @click="saveStudioNow" title="Save scratch source in this browser">Save draft</button>
      <button v-if="savedStudioDraft" type="button" class="ide-btn ide-accent" @click="restoreStudioDraft">Restore draft</button>
      <button v-if="savedStudioDraft" type="button" class="ide-btn" @click="discardStudioDraft">Discard saved copy</button>
      <label class="ide-draft-persist"><input v-model="deviceDrafts" type="checkbox"/> Keep on device</label>
      <button type="button" class="ide-btn ide-theme-toggle" :aria-pressed="ideTheme==='light'" aria-label="Toggle light or dark studio theme" @click="changeTheme">{{ideTheme==='dark'?'☀ Light mode':'☾ Dark mode'}}</button>
      <button type="button" class="ide-btn" title="Remove trailing spaces and tabs from current file (not a full formatter)" @click="cleanActiveSource">Clean whitespace</button>
      <button type="button" class="ide-btn" :aria-pressed="explorerVisible" @click="explorerVisible=!explorerVisible">{{explorerVisible?'Hide':'Show'}} files</button>
      <button type="button" class="ide-btn ide-accent" @click="exportFile">{{!singleFile?'Download project ZIP':'Download code'}}</button>
    </header>
    <div v-if="draftMessage" class="ide-draft-banner" role="status" aria-live="polite">{{draftMessage}} <small>Browser drafts are not Oracle submissions. Avoid keeping them on shared devices.</small></div>
    <div class="ide-content" :class="`ide-layout-${viewMode}`" :style="viewColumns">
      <aside v-if="explorerVisible && viewMode!=='output'" class="ide-explorer" aria-label="Project explorer">
        <div class="ide-activity-strip" aria-label="Studio navigation"><button type="button" title="Open file explorer" aria-label="Open file explorer" @click="studioExplorerAction">▤</button><button type="button" title="Find in current source" aria-label="Find in current source" @click="studioSearchAction">⌕</button><button type="button" title="Focus source editor" aria-label="Focus source editor" @click="studioSourceAction">&lt;/&gt;</button></div>
        <div class="ide-explorer-body">
          <div class="ide-side-heading">EXPLORER <span aria-hidden="true">FILES</span></div>
          <div class="ide-side-heading ide-folder">▾ {{kind==='console' ? language.toUpperCase()+' PROJECT' : 'WEB PROJECT'}}</div>
          <template v-if="kind==='web'">
            <span v-if="singleFile" class="ide-file is-selected" aria-current="true">▤ main.{{selectedWebMode.ext}}</span>
            <template v-else>
              <button v-for="name in webNames" :key="name" type="button" class="ide-file" :class="{'is-selected':activeWeb===name}" @click="activeWeb=name">{{name.endsWith('.ts')||name.endsWith('.tsx')?'TS':name.endsWith('.css')?'#':name.endsWith('.json')?'{}':'▤'}} {{name}}</button>
              <div class="ide-add-file"><input v-model="newWebName" placeholder="new-file.ts" aria-label="New web file name" maxlength="45" @keydown.enter.prevent="addWebFile"/><button type="button" title="Add file" @click="addWebFile" :disabled="webNames.length>=12">+</button></div>
              <button type="button" class="ide-link" :disabled="activeWeb==='index.html'" @click="removeWebFile">Remove active file</button>
              <button type="button" class="ide-link" :disabled="!newWebName.trim()||activeWeb==='index.html'" @click="changeActiveWebFile(false)">Rename using name above</button>
              <button type="button" class="ide-link" :disabled="!newWebName.trim()||webNames.length>=12" @click="changeActiveWebFile(true)">Duplicate using name above</button>
            </template>
            <div class="ide-explorer-help">{{webNote}}</div>
          </template>
          <template v-else>
            <div class="ide-side-note">Use the editor's file tabs and + File button to add up to five helper files.</div>
            <div class="ide-side-heading">LANGUAGES</div>
            <button v-for="item in languages" :key="item.id" class="ide-file" :class="{'is-selected':language===item.id}" type="button" :aria-pressed="language===item.id" :title="`Select ${item.name} compiler`" @click="selectCompilerLanguage(item.id)">⌘ {{item.name}}</button>
            <div class="ide-side-note" role="status">Selected compiler: <strong>{{selectedCompilerLabel}}</strong>. Open main source, then choose Compile &amp; Run. The ten runnable languages use the configured Docker judge; additional Web Studio formats are source-only.</div>
          </template>
        </div>
      </aside>
      <main class="ide-work-area" v-show="viewMode!=='output'">
        <div class="ide-tabbar"><span class="ide-tab-active">{{kind==='console' ? language.toUpperCase()+' · CODE EDITOR' : singleFile?'main.'+selectedWebMode.ext:activeWeb}}</span><span class="ide-tab-hint">{{singleFile?'Single file':'Project files'}} · Local scratch workspace</span></div>
        <template v-if="kind==='console'">
          <div class="p24-ide-starters"><label>Scratch example<select v-model="starterChoice" class="select" aria-label="Coding starter example"><option v-for="item in starterKinds" :key="item.value" :value="item.value">{{item.label}}</option></select></label><button class="ide-btn" type="button" :disabled="!starterSupported" @click="loadCodingStarter">Load example</button><span class="ide-output-info">Replaces current scratch source only after confirmation. Never submits work or runs hidden tests.</span></div><div class="ide-program-editor"><StudioProjectEditor fullscreen-status="Scratch workspace · not submitted to Oracle" ref="projectEditor" :diagnostics="compilerMessages" v-model="source" v-model:files-text="helperFiles" :language="language" :single-file="singleFile" :studio-theme="ideTheme" :trace="trace" :busy="busy" :debug-busy="busy" @run="compileAndRun(false)" @debug="bp=>compileAndRun(true,bp)" /></div>
          <details class="ide-local-tests" :open="consoleTransferOpen" @toggle="consoleTransferOpen=$event.target.open" aria-label="Portable console project">
            <summary>Portable console project · source, runtime and examples</summary>
            <p class="ide-output-info">Load a multi-file function example with three test cases, or exchange a scratch project as JSON. Imports are validated and never executed automatically. Only the active language and layout are exported.</p>
            <div class="ide-source-buttons"><button type="button" class="ide-btn" :disabled="busy||libraryBusy||testBusy||!!savedStudioDraft" @click="loadModularStarter">Load modular starter</button><button type="button" class="ide-btn" :disabled="busy||libraryBusy||testBusy" @click="downloadConsoleProject">Download console project</button><button type="button" class="ide-btn" :disabled="busy||libraryBusy||testBusy" @click="copyConsoleProjectToEditor">Copy project to JSON editor</button></div>
            <label>Open project JSON <input type="file" accept=".json,application/json" :disabled="busy||libraryBusy||testBusy" @change="readConsoleProjectFile"/></label>
            <textarea v-model="consoleTransferText" :disabled="busy||libraryBusy||testBusy" rows="5" :maxlength="MAX_PROJECT_IMPORT_BYTES" @input="invalidateConsoleRead" aria-label="Console project JSON" spellcheck="false"/>
            <button type="button" class="ide-btn" :disabled="busy||libraryBusy||testBusy||!!savedStudioDraft||!consoleTransferText.trim()" @click="applyConsoleJson">Apply project JSON</button>
            <p v-if="consoleTransferError" class="ide-error" role="alert">{{consoleTransferError}}</p>
          </details>
          <div class="ide-library-panel" aria-label="Available language libraries">
            <span><strong>Package profile:</strong> {{runtimeProfile}} · {{currentLibraries.standard.join(', ')}}</span>
            <span v-if="language==='python'&&runtimeProfile==='data-science'">Optional: {{currentLibraries.optional.join(', ')}}. Requires a separately built, operator-enabled image.</span>
            <span v-if="runtimeProfile==='teaching-libraries'">Optional teaching image: SQLite for C/C++, Gson for Java, lodash for Node/TypeScript, JSON for Ruby/Perl, and PHP extensions. Go uses its standard library.</span>
            <button class="ide-btn" type="button" :disabled="busy||libraryBusy||testBusy" @click="checkInstalledLibraries">{{libraryBusy?'Checking…':'Check libraries in sandbox'}}</button>
          </div>
          <div class="ide-input-bar"><label for="studio-stdin">STDIN · CUSTOM INPUT</label><textarea id="studio-stdin" v-model="stdin" rows="3" maxlength="4096" placeholder="Optional input, one line per value..." spellcheck="false" /></div>
          <PracticeJobPanel v-if="['STUDENT','INSTRUCTOR'].includes(auth.state.user?.role)" :key="getAuthEpoch()" :capture="capturePracticeJob" :can-submit="runtimeProfile==='standard'&&!busy&&!libraryBusy&&!testBusy&&!!source.trim()" />
          <details class="ide-local-tests" aria-label="Local sample test bench">
            <summary>Local test bench · compare your code output (not official grading)</summary>
            <p class="ide-output-info">Run up to three of your own examples, in order, using the same isolated compiler. These are not instructor hidden tests and do not submit an assessment.</p>
            <div v-for="(item,i) in testCases" :key="i" class="ide-test-case">
              <strong>Test {{i+1}}</strong>
              <label>Input <textarea v-model="item.input" :disabled="testBusy" rows="2" maxlength="4096" spellcheck="false" :aria-label="`Sample input ${i+1}`" /></label>
              <label>Expected output <textarea v-model="item.expected" :disabled="testBusy" rows="2" maxlength="4096" spellcheck="false" :aria-label="`Expected output ${i+1}`" /></label>
              <label>Comparison <select v-model="item.comparison" :disabled="testBusy"><option value="exact">Exact text</option><option value="tokens">Whitespace-insensitive</option><option value="unordered_tokens">Unordered tokens</option><option value="numeric">Numeric (default tolerance)</option></select></label>
              <div class="ide-source-buttons"><button class="ide-btn" type="button" :disabled="i===0||testBusy" @click="moveTestCase(i,-1)">Move up</button><button class="ide-btn" type="button" :disabled="i===testCases.length-1||testBusy" @click="moveTestCase(i,1)">Move down</button><button class="ide-btn" type="button" :disabled="testCases.length===1||testBusy" @click="removeTestCase(i)">Remove</button><button class="ide-btn" type="button" :disabled="busy||libraryBusy||testBusy||!source.trim()" @click="runLocalTests(i)">Run this case</button></div>
            </div>
            <div class="ide-source-buttons"><button type="button" class="ide-btn" :disabled="testCases.length>=3||testBusy" @click="addTestCase">Add case</button><button type="button" class="ide-btn ide-accent" :disabled="busy||libraryBusy||testBusy||!source.trim()" @click="runLocalTests()">{{testBusy?'Testing…':'Run local examples'}}</button><button v-if="testBusy" type="button" class="ide-btn" :disabled="stopExamples" @click="stopExamples=true">{{stopExamples?'Stopping after current…':'Stop after current'}}</button></div>
            <div class="ide-source-buttons"><button type="button" class="ide-btn" :disabled="testBusy" @click="suiteOpen=!suiteOpen">Suite JSON</button><button type="button" class="ide-btn" :disabled="testBusy" @click="downloadSuite">Download suite</button></div>
            <div v-if="suiteOpen" class="ide-project-tools"><p>Local examples are included in the browser draft. Paste a previously exported suite to import it. Never paste instructor hidden tests.</p><textarea v-model="suiteJson" :disabled="testBusy" rows="5" maxlength="160000" aria-label="Local example suite JSON" spellcheck="false"/><div class="ide-source-buttons"><button type="button" class="ide-btn" :disabled="testBusy" @click="exportSuiteToEditor">Copy current suite into editor</button><button type="button" class="ide-btn" :disabled="testBusy" @click="applySuite">Apply JSON suite</button></div></div>
            <p v-if="suiteError" class="ide-error" role="alert">{{suiteError}}</p>
            <p v-if="exampleRunMessage" class="ide-output-info" role="status">{{exampleRunMessage}}</p>
            <p v-if="testResults.length" class="ide-output-info" role="status">{{suiteSummary.passed}} matched · {{suiteSummary.completed}} of {{suiteSummary.total}} completed</p>
            <div v-for="item in testResults" :key="item.index" class="ide-test-result" :class="`is-${item.verdict}`" role="status"><strong>Test {{item.index}}: {{item.verdict==='pass'?'Matches expected output':item.verdict==='mismatch'?'Output differs':'Execution failed'}}</strong><span> · {{item.status}}</span><p>Comparison: {{item.comparison}}</p><div class="ide-output-label">EXPECTED OUTPUT</div><pre>{{item.expected||'(empty)'}}</pre><div class="ide-output-label">ACTUAL OUTPUT</div><pre>{{item.stdout||'(no output)'}}</pre><p v-if="item.difference">First exact mismatch: line {{item.difference.line}}, column {{item.difference.column}} (UTF-16 position).</p><p v-if="item.truncated">Displayed output shortened to 4096 characters; comparison uses the full returned output.</p><pre v-if="item.stderr">{{item.stderr}}</pre></div>
          </details>
        </template>
        <template v-else>
          <div class="ide-web-actions">
            <span class="ide-info">{{canPreviewWeb?(singleFile&&singleWebType==='markdown'?'Safe Markdown reading preview':'HTML/CSS/JS browser preview available'):'Source-only editing · no compiler or unsafe code execution'}}</span>
            <label>Indent <select v-model.number="webIndentSize" aria-label="Web editor indent spaces"><option :value="2">2 spaces</option><option :value="4">4 spaces</option></select></label>
            <button type="button" class="ide-btn" @click="openWebFind">Find</button>
            <button type="button" class="ide-btn ide-accent" :title="canPreviewWeb?'Run isolated browser preview':'Open build and source guidance'" @click="canPreviewWeb?runPreview():openBuildHelp()">{{canPreviewWeb?'Run preview':'How to build / run'}}</button><button v-if="singleFile&&singleWebType==='json'" type="button" class="ide-btn" @click="formatCurrentJson">Validate / format JSON</button><button type="button" class="ide-btn" @click="studioSourceAction">Focus editor</button>
          </div>
          <details v-if="!singleFile" class="ide-project-tools"><summary>Find and replace across web project files</summary><label>Find <input v-model="projectFind" maxlength="100" placeholder="Literal search" /></label><label><input v-model="projectMatchCase" type="checkbox"/> Match case</label><label>Replace with <input v-model="projectReplace" maxlength="1000" /></label><button type="button" class="ide-btn" :disabled="!projectSearch.matches.length" @click="applyProjectReplacement">Replace all in project</button><p v-if="projectSearch.error" class="ide-error" role="alert">{{projectSearch.error}}</p><p v-else>{{projectSearch.matches.length}} matches</p><div class="ide-project-matches"><button v-for="m in projectSearch.matches" :key="`${m.file}:${m.start}`" class="ide-btn" type="button" @click="openProjectMatch(m)">{{m.file}}:{{m.line}}:{{m.column}}</button></div><p v-if="projectToolsMessage" role="status">{{projectToolsMessage}}</p></details>
          <p v-if="auxiliaryFileActive" class="ide-sidecar-note" role="status">{{activeWeb}} is a reference/source file. Website preview displays index.html and does not execute this file.</p>
          <div class="ide-findbar"><button class="ide-btn" type="button" @click="webReplaceOpen=!webReplaceOpen;openWebFind()">Replace</button><button class="ide-btn" type="button" @click="webGotoOpen=!webGotoOpen;webGotoLine=webPosition.line">Go to line</button><template v-if="webFindOpen"><input ref="webFindInput" v-model="webFindQuery" aria-label="Find in web source" placeholder="Find in file" maxlength="100" @keydown.enter.prevent="findWeb($event.shiftKey)" @keydown.esc.prevent="webFindOpen=false;webInput?.focus()"/><label><input type="checkbox" v-model="webCaseSensitive"/> Match case</label><span>{{webMatches}} found</span><button class="ide-btn" type="button" :disabled="!webFindQuery||!webMatches" @click="findWeb(true)">↑ Previous</button><button class="ide-btn" type="button" :disabled="!webFindQuery||!webMatches" @click="findWeb(false)">↓ Next</button><button class="ide-btn" type="button" @click="webFindOpen=false;webReplaceOpen=false">×</button></template><template v-if="webFindOpen&&webReplaceOpen"><input v-model="webReplaceText" aria-label="Replace text" maxlength="1000" placeholder="Replace with"/><button type="button" class="ide-btn" :disabled="!webFindQuery||!webMatches" @click="replaceWeb(false)">Replace next</button><button type="button" class="ide-btn" :disabled="!webFindQuery||!webMatches" @click="replaceWeb(true)">Replace all</button></template><template v-if="webGotoOpen"><label>Line <input v-model.number="webGotoLine" type="number" min="1" :max="webDraft.split('\n').length" aria-label="Go to source line" style="width:78px" @keydown.enter.prevent="gotoWebLine"/></label><button class="ide-btn" type="button" @click="gotoWebLine">Go</button></template></div>
          <div class="ide-source-wrap"><div ref="webGutter" class="ide-line-gutter" aria-hidden="true"><span v-for="n in webLines" :key="n">{{n}}</span></div><div class="ide-text-layer"><pre ref="webHighlight" aria-hidden="true" class="studio-web-highlight"><span v-for="(token,i) in webTokens" :key="i" :class="`studio-${token.kind}`">{{token.text}}</span><span>
</span></pre><textarea ref="webInput" id="studio-web-source" v-model="webDraft" class="studio-web-source" :aria-label="`Source: ${singleFile?'main.'+selectedWebMode.ext:activeWeb}`" spellcheck="false" maxlength="40000" @keydown="webKey" @scroll="syncHighlight" @click="webCursor" @keyup="webCursor" @input="webCursor"></textarea></div></div>
          <div class="ide-shortcuts">Ctrl+Shift+F: fullscreen · Enter: indent · Tab/Shift+Tab: indent/outdent · Ctrl+/: comment · Alt+Shift+↓: duplicate · Ctrl+F: find · Ctrl+H: replace · Ctrl+G: line · Ctrl+S: export · Ctrl+B: explorer · Ctrl+Enter: preview</div>
          <div v-if="webError" class="ide-error" role="alert">{{webError}}</div>
          <div class="ide-source-buttons"><button class="ide-btn" type="button" @click="webImportInput?.click()">Import {{singleFile?'file':'project JSON'}}</button><input ref="webImportInput" type="file" :accept="singleFile?'.html,.css,.js,.ts,.jsx,.tsx,.vue,.svelte,.astro,.scss,.json,.md,.yaml,.yml,.xml,.sql,.graphql,.gql,.rs,.kt,.sh,.toml,.py':'.json'" style="display:none" @change="importWeb"/><button class="ide-btn" type="button" @click="exportFile">{{singleFile?'Export source':'Download project ZIP'}}</button><button v-if="!singleFile" class="ide-btn" type="button" @click="exportProjectJson">Export editable project JSON</button></div>
        </template>
      </main>
      <section class="ide-result-panel" v-show="viewMode!=='editor'" aria-label="Compiler and browser output">
        <div class="ide-result-heading">{{kind==='console'?'TERMINAL · OUTPUT':'BROWSER · PREVIEW'}} <span class="ide-output-dot">●</span></div>
        <template v-if="kind==='console'">
          <div class="ide-output-info">Authenticated, throttled Docker sandbox. No network access or persistent files. Dependencies cannot be installed by student source.</div>
          <p v-if="problem" class="ide-error" role="alert">{{problem}}</p>
          <p v-if="busy" class="ide-output-info">Compiling and running...</p>
          <div class="ide-output-toolbar"><button type="button" class="ide-btn" :disabled="!result&&!problem" @click="copyRunOutput">Copy output</button><button type="button" class="ide-btn" :disabled="!runHistory.length" @click="runHistory=[]">Clear history</button></div>
          <p v-if="viewingHistoricalOutput" class="ide-output-info">Viewing saved output from this tab. Run your code again for fresh results.</p>
          <template v-if="result">
            <div class="ide-run-status">Status: {{result.status}}<span v-if="result.execution_time_ms!=null"> · {{result.execution_time_ms}} ms</span><span v-if="result.exit_code!==null&&result.exit_code!==undefined"> · exit {{result.exit_code}}</span></div>
            <div class="ide-output-label">STDOUT</div><pre class="ide-terminal">{{result.stdout||'(no output)'}}</pre>
            <div class="ide-output-label">STDERR / COMPILER DIAGNOSTICS</div><pre class="ide-terminal ide-stderr">{{result.stderr||'(none)'}}</pre>
            <div v-if="compilerMessages.length&&!viewingHistoricalOutput" class="ide-compiler-problems"><strong>Compiler problems ({{compilerMessages.length}})</strong><button type="button" v-for="(item,i) in compilerMessages" :key="i" class="ide-problem-link" :disabled="!item.line" @click="projectEditor?.jumpToDiagnostic(item)">{{item.file||'Source'}}<template v-if="item.line">:{{item.line}}</template> · {{item.message}}</button></div>
            <img v-if="result.plot_png_b64" :src="`data:image/png;base64,${result.plot_png_b64}`" class="ide-plot" alt="Python plot returned by the data-science judge" />
          </template>
          <div v-else-if="!busy" class="ide-output-info">Press Compile &amp; Run, or Ctrl+Enter, to execute the current project. Python NumPy/pandas require the optional data-science image.</div>
          <details v-if="runHistory.length" class="ide-run-history"><summary>Recent runs ({{runHistory.length}})</summary><p>Output summaries only, kept in memory for this tab; source code is not recorded here.</p><button type="button" v-for="entry in runHistory" :key="entry.id" class="ide-history-item" :disabled="busy||testBusy||libraryBusy" @click="showHistoricalOutput(entry)"><span>{{entry.language}} · {{entry.profile}} · {{entry.operation}} · {{entry.status}}</span><small>{{new Date(entry.time).toLocaleTimeString()}}<template v-if="entry.execution_time_ms!=null"> · {{entry.execution_time_ms}} ms</template></small></button></details>
        </template>
        <template v-else>
          <div v-if="previewWarning" class="ide-output-info">{{previewWarning}}</div>
          <iframe ref="frame" class="ide-preview" title="Isolated web preview" sandbox="allow-scripts" :srcdoc="preview" />
          <div class="ide-output-toolbar"><button type="button" class="ide-btn" @click="copyBrowserOutput">Copy console</button><button type="button" class="ide-btn" @click="clearBrowserOutput">Clear console</button><button type="button" class="ide-btn" @click="preview='';logs=[];previewToken='';draftMessage='Preview cleared.'">Clear preview</button></div><div class="ide-output-label">BROWSER CONSOLE</div><pre class="ide-terminal ide-browser-log">{{logs.join('\n')||'Run preview to see browser console messages.'}}</pre>
          <div v-if="!canPreviewWeb" class="ide-build-guide" role="note">
            <strong>{{singleFile?'Source-only editing: no execution in the LMS':'This project requires a separate trusted frontend build tool'}}</strong>
            <p>This project is source-editable and exportable. The Studio preview deliberately blocks external dependencies and does not compile frameworks or execute source-only languages. Download the project ZIP, extract it, and run it locally with Node.js and the selected framework toolchain. It has no access to your EduSphere credentials or database.</p>
            <pre v-if="buildCommand">{{buildCommand}}</pre>
            <p v-else>For SQL, YAML, XML, Rust, Kotlin, shell, GraphQL, TOML and other source-only formats, use a trusted local toolchain. Angular and older frameworks require matching CLI and dependency versions. No source-only code is sent to the EduSphere judge.</p>
          </div>
        </template>
      </section>
    </div>
    <footer class="ide-status"><span>◈ EduSphere Code Studio</span><span>{{kind==='console'?language:(singleFile?selectedWebMode.name:activeWeb)}}</span><span>{{singleFile?'Single file':'Multi-file'}}</span><span v-if="kind==='web'">Ln {{webPosition.line}}, Col {{webPosition.column}}</span><span class="ide-status-right">{{kind==='console'?'Runtime: '+runtimeProfile+' · ':''}}Scratch code is not saved to Oracle · Docker and iframe isolated</span></footer>
  </section>
</template>
<style scoped>
.ide-project-tools{padding:10px;margin:8px;border:1px solid #6c809c;border-radius:6px;color:inherit;background:var(--ide-chrome)}.ide-project-tools summary{cursor:pointer;font-weight:700;margin-bottom:6px}.ide-project-tools label{display:inline-flex;align-items:center;gap:5px;margin:5px}.ide-project-tools input:not([type=checkbox]),.ide-project-tools textarea{background:var(--ide-bg);color:var(--ide-ink);border:1px solid #8397b1;border-radius:4px;padding:5px;font:inherit}.ide-project-tools textarea{display:block;width:100%;box-sizing:border-box}.ide-project-matches{display:flex;flex-wrap:wrap;gap:5px;max-height:160px;overflow:auto}.ide-project-matches button{white-space:normal;text-align:left;overflow-wrap:anywhere}
.ide-shell{--ide-bg:#10151f;--ide-chrome:#1d2533;--ide-lighter:#243046;--ide-muted:#9cacc0;--ide-ink:#e7edf7;color:var(--ide-ink);background:var(--ide-bg);border:1px solid #304156;border-radius:10px;overflow:hidden;min-height:580px;font:13px/1.45 system-ui,Segoe UI,sans-serif}
.ide-toolbar{display:flex;align-items:center;flex-wrap:wrap;gap:10px;padding:10px 12px;background:#eaf1fa;color:#1b2941;border-bottom:1px solid #b7c5d7}
.ide-brand{display:flex;align-items:center;gap:7px;white-space:nowrap;margin-right:6px}.ide-brand-logo{color:#2563eb;font-size:20px}.ide-version{font-size:10px;border-radius:6px;background:#dbeafe;color:#1e40af;padding:3px 6px}
.ide-pick{display:flex;align-items:center;gap:4px;color:#475569;font-size:11px}.ide-pick select,.ide-web-actions select{max-width:215px;padding:6px 5px;background:#fff;color:#26344c;border:1px solid #b8c6d8;border-radius:6px;font:inherit;font-size:12px}
.ide-toolbar-grow{flex:1}.ide-btn{background:#edf2f9;border:1px solid #bbc8da;border-radius:5px;color:#1e3b61;padding:7px 11px;cursor:pointer;font:inherit;white-space:nowrap}.ide-btn:hover{background:#dbe8fb}.ide-btn:disabled{opacity:.5;cursor:not-allowed}.ide-accent{background:#2767da;color:#fff;border-color:#2767da}.ide-accent:hover{background:#174dba}
.ide-content{display:grid;grid-template-columns:minmax(190px,225px) minmax(310px,1.4fr) minmax(285px,1fr);min-height:580px}
.ide-content:not(:has(.ide-explorer)){grid-template-columns:minmax(330px,1.4fr) minmax(285px,1fr)}
.ide-explorer{display:flex;background:#1c2533;border-right:1px solid #354256;min-width:0}.ide-activity-strip{display:flex;flex-direction:column;gap:18px;align-items:center;padding:16px 10px;color:#a8b8d1;background:#17202d;font-size:18px}.ide-explorer-body{min-width:0;flex:1;overflow:auto;padding:7px}.ide-side-heading{font-size:10px;letter-spacing:1px;color:#a8b7c9;display:flex;justify-content:space-between;padding:10px 6px;font-weight:700}.ide-folder{background:#26354b;border-radius:4px;color:#e4eeff;letter-spacing:.3px}.ide-file{width:100%;text-align:left;border:0;border-radius:4px;background:transparent;color:#c8d6eb;padding:8px 9px;cursor:pointer;font:12px Consolas,monospace;word-break:break-word}.ide-file:hover{background:#303f56}.ide-file.is-selected{background:#2a4c7a;color:#fff}.ide-side-note,.ide-explorer-help{font-size:11px;color:#9caec3;line-height:1.55;padding:12px 7px}.ide-add-file{display:flex;gap:5px;padding:8px 3px}.ide-add-file input{background:#101827;border:1px solid #465772;color:#fff;min-width:0;width:100%;padding:7px;border-radius:4px;font-size:11px}.ide-add-file button,.ide-link{background:#294162;border:0;color:#fff;border-radius:4px;cursor:pointer;padding:4px 9px}.ide-link{margin:5px}
.ide-work-area{min-width:0;display:flex;flex-direction:column;background:#101827}.ide-tabbar{height:41px;background:#202a3a;border-bottom:1px solid #38475e;display:flex;align-items:center;gap:12px}.ide-tab-active{background:#111b29;padding:13px 16px;min-width:130px;border-top:2px solid #4d87ef;font:12px Consolas,monospace}.ide-tab-hint{color:#a5b4c6;font-size:10px;overflow:hidden;text-overflow:ellipsis;white-space:nowrap}.ide-program-editor{padding:8px;flex:1}.ide-program-editor :deep(.atlas-editor){background:#172131;border:1px solid #36475c}.ide-program-editor :deep(.atlas-editor-tabs),.ide-program-editor :deep(.atlas-editor-tools),.ide-program-editor :deep(.atlas-editor-findbar){background:#222c3c;color:#e6ecf5;border-color:#38475c}.ide-program-editor :deep(.atlas-editor-body){border-color:#38475c}.ide-program-editor :deep(.atlas-editor-gutter){background:#202a3b}.ide-program-editor :deep(.atlas-editor-actions){background:#222d3e}.ide-program-editor :deep(.help),.ide-program-editor :deep(.muted){color:#bdcee1}.ide-program-editor :deep(.btn){background:#2b466f;color:#fff;border:1px solid #4e6385}.ide-program-editor :deep(.atlas-editor-tabs .is-active){background:#31518a}
.ide-input-bar{padding:10px 12px;border-top:1px solid #37445a;background:#192434;display:grid;gap:5px}.ide-input-bar label{font-size:11px;letter-spacing:.6px;color:#aabfd6}.ide-input-bar textarea{resize:vertical;min-height:68px;max-height:160px;background:#111b29;color:#e5eaf5;border:1px solid #41516c;padding:8px;font:12px/1.5 Consolas,monospace;border-radius:5px}
.ide-web-actions{padding:9px 12px;display:flex;flex-wrap:wrap;align-items:center;gap:8px;background:#1a283b;border-bottom:1px solid #34465e}.ide-web-actions label{font-size:11px;color:#bdc9de}.ide-info{font-size:11px;color:#afcaeb;flex:1}.ide-findbar{display:flex;gap:7px;align-items:center;flex-wrap:wrap;background:#29374b;padding:7px;color:#cbd7e6}.ide-findbar input{background:#132035;color:#fff;padding:7px;border:1px solid #4a5f7d;border-radius:4px;max-width:170px}
.ide-source-wrap{display:flex;position:relative;min-width:0;flex:1;min-height:390px;background:#111927;overflow:hidden}.ide-line-gutter{overflow:hidden;width:45px;flex:none;display:flex;flex-direction:column;text-align:right;background:#1a2434;color:#8293a9;padding:12px 8px 12px 0;box-sizing:border-box;font:13px/21px Consolas,monospace;user-select:none}.ide-line-gutter span{min-height:21px}.ide-text-layer{min-width:0;flex:1;position:relative;min-height:390px;overflow:hidden}.studio-web-source,.studio-web-highlight{position:absolute;inset:0;box-sizing:border-box;width:100%;height:100%;padding:12px!important;border:0!important;margin:0!important;white-space:pre!important;tab-size:2;font:13px/21px Consolas,'Courier New',monospace!important;overflow:auto!important;word-spacing:0;letter-spacing:0}.studio-web-source{resize:none;background:transparent!important;color:transparent!important;-webkit-text-fill-color:transparent;caret-color:#fff;z-index:2}.studio-web-source::selection{background:#3d578b!important}.studio-web-highlight{background:#111927;color:#e4edf9;pointer-events:none;z-index:1;scrollbar-width:none}.studio-web-highlight::-webkit-scrollbar{display:none}.studio-keyword{color:#d0a3ff;font-weight:600}.studio-string{color:#f6c48b}.studio-comment{color:#70b89b}.studio-number{color:#87cafd}.studio-tag{color:#8abaf8}.studio-attribute{color:#f0cc96}.studio-function{color:#ffe0a3}.studio-type{color:#87c9ee}.studio-builtin{color:#78d4d6}.studio-literal{color:#eaa0c1}.studio-operator{color:#d2a3ed}.studio-punctuation{color:#9faec7}.studio-variable{color:#e9f0fa}.studio-selector{color:#e6c891}.studio-property{color:#9ccafb}.studio-directive{color:#c4a1f3}
.ide-shortcuts{background:#1d293a;padding:8px 11px;color:#9fb0c5;font-size:10px}.ide-error{background:#492838;color:#ffd6db;padding:9px;margin:6px;border-radius:5px}.ide-source-buttons{display:flex;gap:8px;padding:9px;background:#1d293a}
.ide-result-panel{background:#151f2e;border-left:1px solid #344357;min-width:0;display:flex;flex-direction:column}.ide-result-heading{display:flex;justify-content:space-between;background:#263246;color:#eaf2ff;letter-spacing:.8px;font-size:11px;font-weight:700;padding:13px}.ide-output-dot{color:#53c99a}.ide-output-info{padding:10px 12px;font-size:11px;color:#a9bcd3;line-height:1.6}.ide-run-status{padding:9px 12px;color:#9eeac9;font-weight:700}.ide-output-label{font-size:10px;letter-spacing:.7px;color:#9db4d4;padding:10px 12px 5px}.ide-terminal{background:#0c1421;color:#b5ffca;font:12px/1.55 Consolas,monospace;padding:13px;margin:0 10px 10px;border:1px solid #35435b;border-radius:5px;min-height:75px;max-height:280px;overflow:auto;white-space:pre-wrap;overflow-wrap:anywhere}.ide-stderr{color:#ffb5b5}.ide-browser-log{flex:0 0 auto;max-height:170px}.ide-preview{background:#fff;border:0;margin:9px;min-height:390px;flex:1;max-width:calc(100% - 18px);border-radius:5px}.ide-plot{max-width:95%;object-fit:contain;margin:10px;border-radius:5px}
.ide-status{display:flex;align-items:center;gap:14px;flex-wrap:wrap;background:#265cae;padding:7px 12px;font-size:10px;color:#fff}.ide-status-right{margin-left:auto}
/* Phase 11E: explicit button contrast and focus states for both themes.
   No control depends on hover to become readable. */
.ide-shell{color-scheme:dark}
.ide-toolbar{color-scheme:light}
.ide-shell button,.ide-shell select,.ide-shell input,.ide-shell textarea{font-family:inherit}
.ide-shell button:focus-visible,.ide-shell select:focus-visible,.ide-shell input:focus-visible,.ide-shell textarea:focus-visible,
.ide-shell :deep(.atlas-editor button:focus-visible),.ide-shell :deep(.atlas-editor select:focus-visible),.ide-shell :deep(.atlas-editor input:focus-visible){outline:2px solid #6caaff;outline-offset:2px}
.ide-shell .ide-btn{color:#173152;background:#e8f0fa;border:1px solid #a6b9d2;font-weight:600;opacity:1}
.ide-shell .ide-btn:hover:not(:disabled){color:#0f2d53;background:#d1e1f6;border-color:#7396c5}
.ide-shell .ide-btn:active:not(:disabled){background:#b8d1f0}
.ide-shell .ide-btn.ide-accent{color:#fff;background:#235bba;border-color:#235bba}
.ide-shell .ide-btn.ide-accent:hover:not(:disabled){color:#fff;background:#194994}
.ide-shell .ide-btn:disabled{opacity:1;color:#c9d4e3;background:#344258;border-color:#475772;cursor:not-allowed}
.ide-shell .ide-toolbar .ide-btn:disabled{color:#526174;background:#d7dfe9;border-color:#b8c4d2}
.ide-shell .ide-toolbar .ide-btn.ide-accent:disabled{color:#44536b;background:#d0dae9;border-color:#afc1d7}
.ide-shell .ide-link,.ide-shell .ide-add-file button{background:#2e568b;border:1px solid #6087be;color:#fff;font-weight:600;opacity:1}
.ide-shell .ide-link:hover:not(:disabled),.ide-shell .ide-add-file button:hover:not(:disabled){background:#3d69a2}
.ide-shell .ide-link:disabled,.ide-shell .ide-add-file button:disabled{background:#303d50;border-color:#43536b;color:#afbed0;opacity:1;cursor:not-allowed}
.ide-shell .ide-file{color:#e0e9f6;background:transparent}
.ide-shell .ide-file:hover:not(:disabled){background:#31445f;color:#fff}
.ide-shell .ide-file.is-selected{color:#fff;background:#2a568d}
.ide-shell .ide-web-actions select{background:#f8fbff;color:#18283c}
.ide-shell .ide-findbar .ide-btn{background:#dbe9fc;color:#142f55}
.ide-shell :deep(.atlas-editor button){color:#dceaff;opacity:1}
.ide-shell :deep(.atlas-editor .btn),.ide-shell :deep(.atlas-editor .btn.btn-soft){background:#314f7b;color:#fff;border:1px solid #577fb5;font-weight:600;opacity:1}
.ide-shell :deep(.atlas-editor .btn:hover:not(:disabled)){background:#426b9e;color:#fff}
.ide-shell :deep(.atlas-editor .btn:disabled){background:#344154;color:#c2cedb;border-color:#4d5e76;opacity:1}
.ide-shell :deep(.atlas-editor .atlas-editor-tabs button){color:#dce9f9;background:transparent}
.ide-shell :deep(.atlas-editor .atlas-editor-tabs button:hover){background:#334763;color:#fff}
.ide-shell :deep(.atlas-editor .atlas-editor-tabs .is-active){background:#365f98;color:#fff}
.ide-shell :deep(.atlas-editor .atlas-editor-setting select),.ide-shell :deep(.atlas-editor .atlas-filename input){background:#f5f8ff;color:#122a44;border:1px solid #91abc9}
.ide-shell :deep(.atlas-editor .atlas-position){color:#c5d4e6}
.ide-shell :deep(.atlas-editor .atlas-editor-gutter button){color:#b5c7e1}
.ide-build-guide{margin:10px;padding:14px;border-radius:8px;border:1px solid #435877;background:#1d2b40;color:#d6e4f7;font-size:12px;line-height:1.55}
.ide-build-guide strong{color:#fff}.ide-build-guide p{margin:8px 0}.ide-build-guide pre{margin:10px 0 0;padding:10px;background:#0c1727;color:#9fe1bf;border:1px solid #41536a;border-radius:5px;white-space:pre-wrap}
/* Complete light theme: chrome, explorer, editor, gutters, results, tabs and controls. */
.ide-shell.ide-theme-light{color-scheme:light;--ide-bg:#f8fafc;--ide-chrome:#e8eef6;--ide-lighter:#dfe8f4;--ide-muted:#52637b;--ide-ink:#182638;color:#182638;background:#f8fafc;border-color:#b8c8d9}
.ide-theme-light .ide-toolbar{background:#edf3fa;border-color:#b9c9df;color:#1c2f4b}
.ide-theme-light .ide-explorer{background:#edf3fa;border-color:#c0cede;color:#18283e}
.ide-theme-light .ide-activity-strip{background:#dfe9f6;color:#345577}
.ide-theme-light .ide-side-heading{color:#354b67}
.ide-theme-light .ide-folder{color:#1e395c;background:#d7e5f6}
.ide-theme-light .ide-file{color:#234261;background:transparent}
.ide-theme-light .ide-file:hover:not(:disabled){background:#cbdff6;color:#17355a}
.ide-theme-light .ide-file.is-selected{background:#b6d2f2;color:#143d70;font-weight:700}
.ide-theme-light .ide-side-note,.ide-theme-light .ide-explorer-help{color:#3e526d}
.ide-theme-light .ide-add-file input{background:#fff;color:#1b2d44;border-color:#92a9c4}
.ide-theme-light .ide-link,.ide-theme-light .ide-add-file button{background:#215aa7;border-color:#215aa7;color:#fff}
.ide-theme-light .ide-link:hover:not(:disabled),.ide-theme-light .ide-add-file button:hover:not(:disabled){background:#15447e;color:#fff}
.ide-theme-light .ide-link:disabled,.ide-theme-light .ide-add-file button:disabled{background:#d8e2ee;color:#566e89;border-color:#b4c5d9}
.ide-theme-light .ide-work-area{background:#fff}
.ide-theme-light .ide-tabbar{background:#e4edf8;border-color:#b6c5d6}
.ide-theme-light .ide-tab-active{background:#fff;color:#173b66;border-color:#2563eb}
.ide-theme-light .ide-tab-hint{color:#50647d}
.ide-theme-light .ide-web-actions{background:#edf3fa;border-color:#b6c8db;color:#273f5b}
.ide-theme-light .ide-web-actions label,.ide-theme-light .ide-info{color:#304a69}
.ide-theme-light .ide-findbar{background:#e0ebf8;color:#253954;border-color:#b6c8db}
.ide-theme-light .ide-findbar input{background:#fff;color:#1d304b;border-color:#94abc8}
.ide-theme-light .ide-source-wrap,.ide-theme-light .ide-text-layer,.ide-theme-light .studio-web-highlight{background:#fff;color:#1b2d43}
.ide-theme-light .ide-line-gutter{background:#e8eff8;color:#516984}
.ide-theme-light .studio-web-source{caret-color:#142943}
.ide-theme-light .studio-web-source::selection{background:#c5dcf7!important}
.ide-theme-light .studio-keyword{color:#773ab5}.ide-theme-light .studio-string{color:#9b4c14}.ide-theme-light .studio-comment{color:#287651}.ide-theme-light .studio-number{color:#145f9e}.ide-theme-light .studio-tag{color:#0c5695}.ide-theme-light .studio-attribute{color:#8e470a}.ide-theme-light .studio-function{color:#855000}.ide-theme-light .studio-type{color:#14668b}.ide-theme-light .studio-builtin{color:#006f68}.ide-theme-light .studio-literal{color:#a52156}.ide-theme-light .studio-operator{color:#894b9b}.ide-theme-light .studio-punctuation{color:#53647d}.ide-theme-light .studio-variable{color:#1e304c}.ide-theme-light .studio-selector{color:#79520d}.ide-theme-light .studio-property{color:#0b5790}.ide-theme-light .studio-directive{color:#6337a6}
.ide-theme-light .ide-shortcuts,.ide-theme-light .ide-source-buttons{color:#445a75;background:#edf3fa}
.ide-theme-light .ide-input-bar{background:#edf3fa;border-color:#b9c9dc}
.ide-theme-light .ide-input-bar label{color:#355373}
.ide-theme-light .ide-input-bar textarea{background:#fff;color:#192b42;border-color:#9db1c9}
.ide-theme-light .ide-result-panel{background:#f4f8fc;border-color:#bacbde}
.ide-theme-light .ide-result-heading{color:#143455;background:#dce8f7}
.ide-theme-light .ide-output-dot{color:#187647}
.ide-theme-light .ide-output-info{color:#334d6c}
.ide-theme-light .ide-run-status{color:#176347}
.ide-theme-light .ide-output-label{color:#355573}
.ide-theme-light .ide-terminal{background:#fff;color:#153c2f;border-color:#aebfd1}
.ide-theme-light .ide-stderr{color:#9a2442}
.ide-theme-light .ide-preview{border:1px solid #b2c4d7;background:#fff}
.ide-theme-light .ide-error{color:#85253a;background:#fff0f1;border:1px solid #ebbac2}
.ide-theme-light .ide-status{background:#d9e8fa;color:#1d4169;border-top:1px solid #b8cee9}
.ide-theme-light .ide-build-guide{background:#e7f0fb;color:#274361;border-color:#acc3e0}
.ide-theme-light .ide-build-guide strong{color:#193b65}
.ide-theme-light .ide-build-guide pre{background:#fff;color:#24503b;border-color:#adc2d9}
.ide-theme-light .ide-btn,.ide-theme-light .ide-findbar .ide-btn{background:#e0ebf9;color:#193d66;border-color:#93b1d0}
.ide-theme-light .ide-btn:hover:not(:disabled){background:#c9def6;color:#12385f;border-color:#6b9ed2}
.ide-theme-light .ide-btn.ide-accent{background:#1855ad;color:#fff;border-color:#1855ad}
.ide-theme-light .ide-btn.ide-accent:hover:not(:disabled){background:#123f86;color:#fff}
.ide-theme-light .ide-btn:disabled,.ide-theme-light .ide-btn.ide-accent:disabled{background:#e0e8f2;color:#5d6e82;border-color:#b5c6d8;opacity:1}
.ide-theme-light .ide-program-editor :deep(.atlas-editor){background:#fff;border-color:#bbcde0;color:#1b3047}
.ide-theme-light .ide-program-editor :deep(.atlas-editor-tabs),.ide-theme-light .ide-program-editor :deep(.atlas-editor-tools),.ide-theme-light .ide-program-editor :deep(.atlas-editor-actions),.ide-theme-light .ide-program-editor :deep(.atlas-editor-findbar){background:#eaf1fa;color:#183b5e;border-color:#b9c9dc}
.ide-theme-light .ide-program-editor :deep(.atlas-editor-tabs button){background:transparent;color:#294e75}
.ide-theme-light .ide-program-editor :deep(.atlas-editor-tabs button:hover){background:#c6dcf4;color:#17385c}
.ide-theme-light .ide-program-editor :deep(.atlas-editor-tabs .is-active){background:#b7d5f5;color:#173d72}
.ide-theme-light .ide-program-editor :deep(.atlas-editor-gutter){background:#e7eff9;color:#425c79}
.ide-theme-light .ide-program-editor :deep(.atlas-editor-gutter button){color:#496783}
.ide-theme-light .ide-program-editor :deep(.atlas-editor-body){border-color:#b6c9df}
.ide-theme-light .ide-program-editor :deep(.atlas-editor-highlight){background:#fff;color:#1e3047}
.ide-theme-light .ide-program-editor :deep(.atlas-editor-source){caret-color:#183048}
.ide-theme-light .ide-program-editor :deep(.atlas-editor-actions){color:#234766}
.ide-theme-light .ide-program-editor :deep(.atlas-editor .help),.ide-theme-light .ide-program-editor :deep(.atlas-editor .muted),.ide-theme-light .ide-program-editor :deep(.atlas-position){color:#48627e}
.ide-theme-light .ide-program-editor :deep(.atlas-editor .btn),.ide-theme-light .ide-program-editor :deep(.atlas-editor .btn.btn-soft){color:#183c67;background:#d8e9fc;border-color:#8dadd0}
.ide-theme-light .ide-program-editor :deep(.atlas-editor .btn:hover:not(:disabled)){color:#14375e;background:#b8d6f6}
.ide-theme-light .ide-program-editor :deep(.atlas-editor .btn:disabled){color:#5c7188;background:#e1e8f1;border-color:#bdcddd;opacity:1}
.ide-theme-light .ide-program-editor :deep(.atlas-editor-setting select),.ide-theme-light .ide-program-editor :deep(.atlas-filename input){background:#fff;color:#203a59;border-color:#9fb5cf}

@media(max-width:1120px){.ide-content{grid-template-columns:minmax(150px,190px) minmax(300px,1fr)}.ide-result-panel{grid-column:1/-1;min-height:280px;border-left:0;border-top:1px solid #43516a}.ide-preview{min-height:260px}.ide-content:not(:has(.ide-explorer)){grid-template-columns:minmax(300px,1fr)}}
@media(max-width:660px){.ide-content,.ide-content:not(:has(.ide-explorer)){display:block}.ide-explorer{max-height:230px}.ide-toolbar{gap:7px}.ide-brand{width:100%}.ide-source-wrap,.ide-text-layer{min-height:300px}.ide-result-panel{min-height:310px}}

/* Phase 11F: keep the left language palette visible and keyboard operable in both themes. */
.ide-explorer .ide-file{display:block;min-height:34px;opacity:1!important;visibility:visible!important}
.ide-explorer .ide-file:focus-visible{outline:2px solid #8dc4ff;outline-offset:-2px}
.ide-theme-light .ide-explorer .ide-file:focus-visible{outline-color:#2459a6}
.ide-explorer .ide-side-note strong{color:#fff}
.ide-theme-light .ide-explorer .ide-side-note strong{color:#193d68}
</style>

<style scoped>
.ide-draft-banner{padding:.5rem 1rem;background:var(--ide-panel,#172034);color:var(--ide-text,#e2e8f0);border-bottom:1px solid #64748b;display:flex;gap:.75rem;align-items:center;flex-wrap:wrap;font-size:.86rem}.ide-draft-banner small{opacity:.82}.ide-draft-persist{display:flex;align-items:center;gap:.35rem;font-size:.8rem;white-space:nowrap;color:inherit}.ide-draft-persist input{accent-color:#20a39e}
.ide-theme-light .ide-draft-banner{background:#eff6ff;color:#1e293b}
</style>

<style scoped>
.ide-output-toolbar{padding:.5rem .65rem;display:flex;gap:.5rem;flex-wrap:wrap}.ide-run-history{padding:.75rem;border-top:1px solid #516078;color:var(--ide-ink,#e2e8f0)}.ide-run-history summary{cursor:pointer;font-weight:700}.ide-run-history p{font-size:.78rem;opacity:.85}.ide-history-item{display:flex;justify-content:space-between;gap:.5rem;width:100%;padding:.55rem .4rem;margin:.2rem 0;background:transparent;color:inherit;border:1px solid #506078;border-radius:.35rem;text-align:left;cursor:pointer}.ide-history-item:hover,.ide-history-item:focus-visible{background:#324966;outline:2px solid #64b8bd}.ide-theme-light .ide-run-history{color:#1e293b}.ide-theme-light .ide-history-item:hover{background:#dbeafe}
</style>

<style scoped>
.ide-library-panel{display:flex;gap:9px;flex-wrap:wrap;align-items:center;padding:9px 12px;border-top:1px solid #43516a;background:#1c2b40;color:#d2e4ff;font-size:11px}
.ide-library-panel span{flex:1 1 230px}.ide-library-panel strong{color:#fff}.ide-library-panel button{flex-shrink:0}
.ide-theme-light .ide-library-panel{background:#ecf4ff;color:#25486d;border-color:#b9cbdc}.ide-theme-light .ide-library-panel strong{color:#16385a}
</style>

<style scoped>
.ide-local-tests{padding:10px 12px;border-top:1px solid #3e5066;border-bottom:1px solid #3e5066;font-size:12px}
.ide-local-tests summary{cursor:pointer;font-weight:700;margin-bottom:9px}
.ide-test-case{display:flex;gap:8px;align-items:start;flex-wrap:wrap;margin:8px 0;padding:8px;border:1px solid #526278;border-radius:8px}
.ide-test-case label{display:grid;gap:4px;flex:1;min-width:140px}
.ide-test-case textarea{font:12px/1.5 Consolas,monospace;padding:7px;border-radius:5px;background:var(--ide-bg);color:var(--ide-ink);border:1px solid #65748b;max-width:100%;resize:vertical}
.ide-test-result{margin:6px 0;padding:10px;border-left:3px solid #c084fc;border-radius:5px;background:var(--ide-chrome)}
.ide-test-result.is-pass{border-left-color:#10b981}.ide-test-result.is-mismatch{border-left-color:#f59e0b}.ide-test-result.is-execution-error{border-left-color:#f87171}
.ide-test-result pre{white-space:pre-wrap;overflow-wrap:anywhere;max-height:125px;overflow:auto}
.ide-compiler-problems{display:grid;gap:5px;margin:8px 0}.ide-problem-link{font:12px/1.5 Consolas,monospace;text-align:left;border:1px solid #41516a;border-radius:5px;background:var(--ide-chrome);color:var(--ide-ink);padding:6px 8px;cursor:pointer;overflow-wrap:anywhere}.ide-problem-link:disabled{opacity:.8;cursor:default}
</style>

<style scoped>
/* Phase 21: viewport-sized IDE with workspace-specific editor/output modes. */
.ide-shell{min-height:max(620px,calc(100dvh - 190px));}
.ide-content{min-height:max(590px,calc(100dvh - 265px));grid-template-columns:minmax(175px,220px) minmax(310px,var(--ide-editor-share,58fr)) minmax(285px,var(--ide-output-share,42fr));}
.ide-content:not(:has(.ide-explorer)){grid-template-columns:minmax(310px,var(--ide-editor-share,58fr)) minmax(285px,var(--ide-output-share,42fr));}
.ide-content.ide-layout-editor{grid-template-columns:minmax(175px,220px) minmax(0,1fr);}
.ide-content.ide-layout-editor:not(:has(.ide-explorer)),.ide-content.ide-layout-output{grid-template-columns:minmax(0,1fr);}
.ide-content.ide-layout-editor .ide-work-area,.ide-content.ide-layout-output .ide-result-panel{min-width:0;}
.ide-immersive{position:fixed;inset:0;width:100vw;width:100dvw;height:100vh;height:100dvh;z-index:4000;border:0;border-radius:0;display:flex;flex-direction:column;overflow:hidden;min-height:0;}
.ide-immersive .ide-toolbar{flex:0 0 auto;max-height:27dvh;overflow-y:auto;}
.ide-immersive .ide-content{flex:1 1 auto;min-height:0;height:0;overflow:hidden;}
.ide-immersive .ide-work-area,.ide-immersive .ide-result-panel,.ide-immersive .ide-explorer{min-height:0;overflow:auto;}
.ide-immersive .ide-work-area{display:flex;flex-direction:column;}
.ide-immersive .ide-source-wrap,.ide-immersive .ide-text-layer{min-height:220px;flex:1 1 auto;}
.ide-immersive .ide-preview{min-height:160px;}
.ide-immersive .ide-program-editor :deep(.atlas-editor-edit-layer){height:clamp(260px,48dvh,880px);}
.ide-immersive .ide-status{flex:0 0 auto;}
.ide-pick input[type=range]{width:85px;accent-color:#2466a1;}
@media(max-width:1120px){
  .ide-content:not(.ide-layout-output):not(.ide-layout-editor){grid-template-columns:minmax(175px,210px) minmax(0,1fr);}
  .ide-content:not(.ide-layout-output):not(.ide-layout-editor):not(:has(.ide-explorer)){grid-template-columns:minmax(0,1fr);}
  .ide-content:not(.ide-layout-output):not(.ide-layout-editor) .ide-result-panel{grid-column:1/-1;min-height:275px;}
}
@media(max-width:660px){
  .ide-content,.ide-content.ide-layout-editor,.ide-content.ide-layout-output{display:block;overflow:auto;}
  .ide-immersive .ide-content{overflow:auto;height:auto;}
  .ide-immersive .ide-work-area,.ide-immersive .ide-result-panel{overflow:visible;}
  .ide-immersive .ide-source-wrap,.ide-immersive .ide-text-layer{min-height:45dvh;}
  .ide-pick input[type=range]{width:64px;}
}
</style>

<style scoped>
/* Phase 34: activity bar controls are real buttons with keyboard focus. */
.ide-sidecar-note{margin:0;background:#20334c;color:#d0eaff;padding:8px 12px;font-size:11px}
.ide-activity-strip button{display:block;border:1px solid transparent;background:transparent;color:inherit;border-radius:6px;font:16px/1.3 Consolas,monospace;min-width:34px;min-height:34px;cursor:pointer}
.ide-activity-strip button:hover{background:#304e77;color:#fff}
.ide-activity-strip button:focus-visible{outline:2px solid #81bbff;outline-offset:2px}
.ide-findbar label{display:flex;align-items:center;gap:4px;font-size:11px}
.ide-findbar input[type=number]{background:#132035;border:1px solid #4a5f7d;color:#fff;padding:6px;border-radius:4px}
.ide-theme-light .ide-findbar label{color:#17365a}
</style>
