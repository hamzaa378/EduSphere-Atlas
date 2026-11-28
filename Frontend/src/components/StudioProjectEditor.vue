<script setup>
import {computed,ref,watch,nextTick} from 'vue'
import {encodeProject} from '../utils/projectBundle.js'
import {colorizeCode} from '../utils/codeColorizer.js'
import {editCodeWithKey} from '../utils/editorIndent.js'
import {countLiteralMatches,replaceLiteral,lineOffset} from '../utils/phase25CodeTools.js'

const props=defineProps({
  modelValue:{type:String,default:''},filesText:{type:String,default:'{}'},
  language:{type:String,required:true},trace:{type:Object,default:null},
  busy:Boolean,debugBusy:Boolean,disabled:Boolean,singleFile:Boolean,studioTheme:{type:String,default:''},
  diagnostics:{type:Array,default:()=>[]},
  fullscreenStatus:{type:String,default:'Editor only. Save or submit using the parent assessment controls.'},
})
const emit=defineEmits(['update:modelValue','update:filesText','run','debug'])
const names={python:'main.py',javascript:'main.js',typescript:'main.ts',c:'main.c',cpp:'main.cpp',java:'Main.java',go:'main.go',ruby:'main.rb',php:'main.php',perl:'main.pl'}
const validExtensions={python:['py'],javascript:['js'],typescript:['ts'],c:['c','h'],cpp:['cpp','hpp','h'],java:['java'],go:['go'],ruby:['rb'],php:['php'],perl:['pl','pm']}
const mainName=computed(()=>names[props.language]||'main')
const expanded=ref(false)
const active=ref('main')
const newName=ref('')
const notice=ref('')
const breakpoints=ref({})
const step=ref(0)
const gutter=ref(null),highlight=ref(null),editorInput=ref(null),editorTheme=ref('dark'),fontSize=ref(13),indentSize=ref(4)
const caret=ref(0),findOpen=ref(false),findQuery=ref(''),findInput=ref(null)
const replaceOpen=ref(false),replaceValue=ref(''),caseSensitive=ref(false),lineTarget=ref(''),gotoOpen=ref(false)
const position=computed(()=>{const prefix=source.value.slice(0,caret.value),lines=prefix.split('\n');return {line:lines.length,column:lines.at(-1).length+1}})
function setCaret(event){caret.value=event.target.selectionStart||0}
async function showFind(){
 const input=editorInput.value
 if(input&&input.selectionEnd>input.selectionStart&&input.selectionEnd-input.selectionStart<=80)
  findQuery.value=source.value.slice(input.selectionStart,input.selectionEnd)
 findOpen.value=true;await nextTick();findInput.value?.focus();findInput.value?.select()
}
function nextMatch(backwards=false){
 const query=caseSensitive.value?findQuery.value:findQuery.value.toLowerCase();if(!query)return
 const haystack=caseSensitive.value?source.value:source.value.toLowerCase(),input=editorInput.value
 if(!input)return
 let at=backwards?haystack.lastIndexOf(query,Math.max(0,input.selectionStart-1)):haystack.indexOf(query,input.selectionEnd)
 if(at<0)at=backwards?haystack.lastIndexOf(query):haystack.indexOf(query)
 if(at<0)return
 input.focus();input.setSelectionRange(at,at+query.length);setCaret({target:input})
 syncGutter({target:input})
}
const matches=computed(()=>countLiteralMatches(source.value,findQuery.value,{caseSensitive:caseSensitive.value}))
async function replaceMatches(all=false){
 if(props.disabled||!findQuery.value)return
 const input=editorInput.value
 try{
  const current=source.value
  const result=replaceLiteral(current,findQuery.value,replaceValue.value,{all,caseSensitive:caseSensitive.value,start:input?.selectionStart||0,end:input?.selectionEnd||0})
  if(!result.count){notice.value='No matching text in the current file.';return}
  if(all&&!window.confirm(`Replace ${result.count} literal occurrence(s) in ${selectedFile.value}? This changes only the current unsaved editor buffer.`))return
  source.value=result.text;notice.value=`Replaced ${result.count} occurrence(s) in the current editor buffer.`
  await nextTick();input?.focus();input?.setSelectionRange(result.caret,result.caret);caret.value=result.caret
 }catch(error){notice.value=error.message}
}
async function goToLine(){
 const input=editorInput.value
 try{
  const pos=lineOffset(source.value,Number(lineTarget.value))
  if(!input)return
  gotoOpen.value=false;input.focus();input.setSelectionRange(pos,pos);caret.value=pos
  input.scrollTop=Math.max(0,(Number(lineTarget.value)-4)*20);syncGutter({target:input});notice.value=''
 }catch(error){notice.value=error.message}
}
const coloredSource=computed(()=>colorizeCode(source.value,props.language))
function syncGutter(event){
 if(gutter.value)gutter.value.scrollTop=event.target.scrollTop
 if(highlight.value){highlight.value.scrollTop=event.target.scrollTop;highlight.value.scrollLeft=event.target.scrollLeft}
}
watch(()=>props.studioTheme,mode=>{if(mode==='dark'||mode==='light')editorTheme.value=mode},{immediate:true})
watch(()=>props.language,lang=>{active.value='main';breakpoints.value={};notice.value='';indentSize.value=lang==='python'?4:2})
watch(()=>props.singleFile,(enabled)=>{if(enabled)active.value='main'})
watch(()=>props.trace,()=>{step.value=0})
const parsed=computed(()=>{
  try{
    const value=JSON.parse(props.filesText||'{}')
    if(!value || Array.isArray(value) || typeof value!=='object')throw Error()
    return {files:value,error:''}
  }catch{return {files:{},error:'Invalid helper-file JSON. Fix it before running or submitting.'}}
})
const helpers=computed(()=>Object.keys(parsed.value.files).sort())
const source=computed({
  get:()=>active.value==='main'?props.modelValue:(parsed.value.files[active.value]||''),
  set:value=>{
    if(active.value==='main')emit('update:modelValue',value)
    else emit('update:filesText',JSON.stringify({...parsed.value.files,[active.value]:value},null,2))
  },
})
const validation=computed(()=>{
  if(!props.singleFile&&parsed.value.error)return parsed.value.error
  try{encodeProject(props.language,props.modelValue,props.singleFile?'{}':props.filesText);return ''}
  catch(error){return error.message}
})
const lines=computed(()=>Math.min(160,Math.max(1,source.value.split('\n').length)))
const traceEvents=computed(()=>Array.isArray(props.trace?.trace)?props.trace.trace:[])
const currentTrace=computed(()=>traceEvents.value[step.value]||null)
const hitIndexes=computed(()=>traceEvents.value.map((event,i)=>event.breakpoint?i:-1).filter(i=>i>=0))
function jumpHit(direction){
  const candidates=direction>0?hitIndexes.value.filter(i=>i>step.value):hitIndexes.value.filter(i=>i<step.value)
  if(candidates.length)step.value=direction>0?candidates[0]:candidates[candidates.length-1]
}
const changedLocals=computed(()=>{
  const current=currentTrace.value?.locals||{},previous=traceEvents.value[step.value-1]?.locals||{}
  return Object.keys(current).filter(key=>JSON.stringify(current[key])!==JSON.stringify(previous[key]))
})
const selectedFile=computed(()=>active.value==='main'?mainName.value:active.value)
function addFile(){
  notice.value=''
  const name=newName.value.trim()
  const extension=name.split('.').pop()
  if(!/^[A-Za-z_][A-Za-z0-9_]{0,38}\.[A-Za-z0-9]{1,4}$/.test(name)||
    !validExtensions[props.language]?.includes(extension)||name.toLowerCase()===mainName.value.toLowerCase()||
    helpers.value.some(x=>x.toLowerCase()===name.toLowerCase())){notice.value='Use a unique, flat filename with an extension supported by the selected language.';return}
  if(helpers.value.length>=5){notice.value='Maximum five helper files.';return}
  if(parsed.value.error){notice.value=parsed.value.error;return}
  emit('update:filesText',JSON.stringify({...parsed.value.files,[name]:''},null,2))
  active.value=name;newName.value=''
}
function removeFile(name){
  if(!Object.hasOwn(parsed.value.files,name))return
  const files={...parsed.value.files};delete files[name]
  emit('update:filesText',JSON.stringify(files,null,2))
  if(active.value===name)active.value='main'
  const bp={...breakpoints.value};delete bp[name];breakpoints.value=bp
}
function toggleBreakpoint(line){
  const file=selectedFile.value, values=new Set(breakpoints.value[file]||[])
  if(values.has(line))values.delete(line)
  else if(values.size<20)values.add(line)
  breakpoints.value={...breakpoints.value,[file]:[...values].sort((a,b)=>a-b)}
}
function onEditorKey(event){
  if(event.key==='Escape'&&expanded.value){expanded.value=false;event.stopPropagation()}
}
function editKey(event){
  if((event.ctrlKey||event.metaKey)&&event.key.toLowerCase()==='h'){event.preventDefault();replaceOpen.value=true;showFind();return}
  if((event.ctrlKey||event.metaKey)&&event.key.toLowerCase()==='g'){event.preventDefault();gotoOpen.value=true;lineTarget.value=String(position.value.line);return}
  if((event.ctrlKey||event.metaKey)&&event.key.toLowerCase()==='f'){
    event.preventDefault();showFind();return
  }
  if(event.key==='Escape'&&(findOpen.value||gotoOpen.value)){findOpen.value=false;gotoOpen.value=false;replaceOpen.value=false;editorInput.value?.focus();return}
  if((event.ctrlKey||event.metaKey)&&event.key==='Enter'){
    event.preventDefault();if(!validation.value)emit('run');return
  }
  if(event.isComposing||((event.ctrlKey||event.metaKey)&&!['[',']','/'].includes(event.key))||
     (event.altKey&&!(event.shiftKey&&event.key==='ArrowDown')))return
  const input=event.target
  const change=editCodeWithKey(source.value,event.key,input.selectionStart,input.selectionEnd,props.language,{
    indentSize:indentSize.value,shiftKey:event.shiftKey,ctrlKey:event.ctrlKey,metaKey:event.metaKey,altKey:event.altKey,
  })
  if(!change)return
  event.preventDefault()
  source.value=change.text
  requestAnimationFrame(()=>{
    if(!input.isConnected)return
    input.setSelectionRange(change.start,change.end)
    setCaret({target:input});syncGutter({target:input})
  })
}
async function jumpToDiagnostic(diagnostic) {
  if (!diagnostic || !Number.isInteger(diagnostic.line) || diagnostic.line < 1) return
  const file = String(diagnostic.file || '')
  const target = !file || file === mainName.value ? 'main' : helpers.value.includes(file) ? file : null
  if (!target) { notice.value = 'The diagnostic refers to a generated or unavailable source file.'; return }
  active.value = target
  await nextTick()
  const input = editorInput.value
  if (!input) return
  const lines = source.value.split('\n')
  const line = Math.min(diagnostic.line, lines.length)
  const column = Math.max(1, Number(diagnostic.column) || 1)
  let start = 0
  for (let index = 0; index < line - 1; index++) start += lines[index].length + 1
  start += Math.min(lines[line - 1].length, column - 1)
  input.focus()
  input.setSelectionRange(start, start)
  caret.value = start
  input.scrollTop = Math.max(0, (line - 4) * 20)
  syncGutter({ target: input })
}
defineExpose({jumpToDiagnostic,openFind:showFind,focusSource:()=>editorInput.value?.focus()})
const canRun=computed(()=>!props.disabled&&!props.busy&&!props.debugBusy&&!validation.value&&props.modelValue.trim().length>0)
</script>
<template>
  <section class="atlas-editor" :class="{'atlas-editor--fullscreen':expanded}" aria-label="Multi-file coding project" @keydown="onEditorKey">
    <div class="atlas-editor-tabs" role="tablist" aria-label="Source files">
      <button type="button" role="tab" :aria-selected="active==='main'" :class="{'is-active':active==='main'}" @click="active='main'">{{mainName}} <small>main</small></button>
      <button v-for="name in (singleFile?[]:helpers)" :key="name" type="button" role="tab" :aria-selected="active===name" :class="{'is-active':active===name}" @click="active=name">{{name}}</button>
    </div>
    <div class="atlas-editor-tools">
      <button type="button" class="btn btn-soft btn-sm" :aria-pressed="expanded" @click="expanded=!expanded">{{expanded?'Restore editor':'⛶ Expand code editor'}}</button>
      <span v-if="expanded" class="atlas-fullscreen-status" role="status">{{fullscreenStatus}}</span>
      <label v-if="!singleFile" class="atlas-filename">New helper file <input v-model="newName" class="input" :placeholder="props.language==='python'?'helper.py':'helper.'+(validExtensions[props.language]?.[0]||'txt')" maxlength="45" @keydown.enter.prevent="addFile"/></label>
      <button v-if="!singleFile" type="button" class="btn btn-soft btn-sm" :disabled="helpers.length>=5||disabled" @click="addFile">+ File</button>
      <button v-if="!singleFile&&active!=='main'" type="button" class="btn btn-soft btn-sm" :disabled="disabled" @click="removeFile(active)">Remove file</button>
      <span v-if="!singleFile" class="muted">{{helpers.length}}/5 helper files</span>
      <label class="atlas-editor-setting">Theme <select v-model="editorTheme"><option value="dark">Dark</option><option value="light">Light</option></select></label>
      <label class="atlas-editor-setting">Indent <select v-model.number="indentSize" aria-label="Indent spaces"><option :value="2">2 spaces</option><option :value="4">4 spaces</option></select></label>
      <label class="atlas-editor-setting">Text <select v-model.number="fontSize"><option :value="12">12</option><option :value="13">13</option><option :value="15">15</option><option :value="17">17</option></select></label>
    </div>
    <div class="atlas-editor-findbar">
      <button type="button" class="btn btn-soft btn-sm" @click="showFind" title="Find (Ctrl+F)">Find</button><button type="button" class="btn btn-soft btn-sm" @click="replaceOpen=!replaceOpen;showFind()" title="Replace (Ctrl+H)">Replace</button><button type="button" class="btn btn-soft btn-sm" @click="gotoOpen=!gotoOpen;lineTarget=String(position.line)" title="Go to line (Ctrl+G)">Go to line</button>
      <template v-if="findOpen">
        <input ref="findInput" v-model="findQuery" aria-label="Find in current file" maxlength="100" placeholder="Find in file" @keydown.enter.prevent="nextMatch($event.shiftKey)" @keydown.esc.prevent="findOpen=false;editorInput?.focus()"/>
        <label class="atlas-editor-setting"><input type="checkbox" v-model="caseSensitive"/> Case sensitive</label><span class="muted">{{matches}} found</span>
        <button type="button" class="btn btn-soft btn-sm" @click="nextMatch(true)">Previous</button>
        <button type="button" class="btn btn-soft btn-sm" @click="nextMatch(false)">Next</button>
        <button type="button" class="btn btn-soft btn-sm" @click="findOpen=false;editorInput?.focus()" aria-label="Close find">×</button>
      </template>
      <template v-if="findOpen&&replaceOpen"><input v-model="replaceValue" maxlength="1000" :disabled="disabled" aria-label="Replace with" placeholder="Replace with"/><button type="button" class="btn btn-soft btn-sm" :disabled="disabled||!findQuery||!matches" @click="replaceMatches(false)">Replace next</button><button type="button" class="btn btn-secondary btn-sm" :disabled="disabled||!findQuery||!matches" @click="replaceMatches(true)">Replace all (confirm)</button></template>
      <template v-if="gotoOpen"><label class="atlas-editor-setting">Line <input v-model="lineTarget" class="input" type="number" min="1" :max="source.split('\n').length" style="width:75px" @keydown.enter.prevent="goToLine"/></label><button type="button" class="btn btn-soft btn-sm" @click="goToLine">Go</button></template>
      <span class="atlas-position">{{selectedFile}} · Ln {{position.line}}, Col {{position.column}} · {{source.length}} chars</span>
    </div>
    <p v-if="notice||validation" class="notice notice-error" role="alert">{{notice||validation}}</p>
    <div class="atlas-editor-body" :class="`atlas-theme-${editorTheme}`" :style="{'--ide-font-size':`${fontSize}px`}">
      <div ref="gutter" class="atlas-editor-gutter" aria-label="Toggle line breakpoints">
        <button v-for="line in lines" :key="`${selectedFile}:${line}`" type="button" :title="`Toggle breakpoint at ${selectedFile}:${line}`" :class="{'is-breakpoint':(breakpoints[selectedFile]||[]).includes(line),'is-traced':currentTrace?.file===selectedFile&&currentTrace?.line===line}" @click="toggleBreakpoint(line)">{{line}}</button>
      </div>
      <div class="atlas-editor-edit-layer">
        <pre ref="highlight" class="atlas-editor-highlight" aria-hidden="true"><span v-for="(token,i) in coloredSource" :key="i" :class="`ide-${token.kind}`">{{token.text}}</span><span>
</span></pre>
        <textarea ref="editorInput" v-model="source" class="textarea atlas-editor-source" rows="18" maxlength="40000" spellcheck="false" :disabled="disabled" :aria-label="`Code in ${selectedFile}`" @keydown="editKey" @scroll="syncGutter" @click="setCaret" @keyup="setCaret" @input="setCaret"/>
      </div>
    </div>
    <div v-if="diagnostics.length" class="atlas-diagnostics" aria-label="Compiler problems">
      <div class="atlas-diagnostics-heading"><strong>Problems ({{diagnostics.length}})</strong><span>Click a line to open the source</span></div>
      <div class="atlas-diagnostics-items">
        <button v-for="(item,i) in diagnostics" :key="i" type="button" class="atlas-diagnostic-item" :class="`is-${item.severity}`" :disabled="!item.line" @click="jumpToDiagnostic(item)">
          <span class="atlas-diagnostic-symbol" aria-hidden="true">{{item.severity==='warning'?'⚠':'●'}}</span>
          <span>{{item.file||selectedFile}}<template v-if="item.line">:{{item.line}}<template v-if="item.column">:{{item.column}}</template></template> · {{item.message}}</span>
        </button>
      </div>
    </div>
    <p class="help">Syntax colors · Enter auto-indents · Tab/Shift+Tab indent · Ctrl+/ comments · Alt+Shift+Down duplicates · Ctrl+F finds · Ctrl+H replaces · Ctrl+G goes to line · Ctrl+Enter runs · Click a line number to set a breakpoint. This editor stores code only when you explicitly submit through a course assignment; scratch Studio runs are not saved.</p>
    <div class="atlas-editor-actions">
      <button type="button" class="btn btn-secondary" :disabled="!canRun" @click="emit('run')">{{busy?'Running…':'Compile & Run'}}</button>
      <button type="button" class="btn btn-soft" :disabled="!canRun" @click="emit('debug',breakpoints)">{{debugBusy?'Checking…':language==='python'?'Debug / Trace':'Debug diagnostics'}}</button>
      <small v-if="language!=='python'">Compiler/runtime diagnostics for {{language}}; live breakpoint stepping is not yet supported.</small>
    </div>
    <div v-if="trace?.debug_mode==='diagnostic_run'" class="atlas-trace" aria-live="polite">
      <strong>Debug diagnostics · {{trace.status}}</strong>
      <p>This is a bounded diagnostic run, not a paused interactive debugger.</p>
      <pre v-if="trace.stderr">{{trace.stderr}}</pre><pre v-else>{{trace.stdout||'No compiler/runtime errors reported.'}}</pre>
    </div>
    <div v-if="traceEvents.length" class="atlas-trace" aria-live="polite">
      <strong>Python execution trace · {{traceEvents.length}} recorded steps</strong>
      <div class="atlas-editor-actions">
        <button class="btn btn-soft btn-sm" type="button" :disabled="step===0" @click="step--">Previous line</button>
        <span>{{step+1}} / {{traceEvents.length}}</span>
        <button class="btn btn-soft btn-sm" type="button" :disabled="step>=traceEvents.length-1" @click="step++">Next line</button>
        <button class="btn btn-soft btn-sm" type="button" :disabled="!hitIndexes.some(i=>i<step)" @click="jumpHit(-1)">Previous breakpoint</button>
        <button class="btn btn-soft btn-sm" type="button" :disabled="!hitIndexes.some(i=>i>step)" @click="jumpHit(1)">Next breakpoint</button>
        <button class="btn btn-soft btn-sm" type="button" @click="active=currentTrace?.file===mainName?'main':helpers.includes(currentTrace?.file)?currentTrace.file:'main'">Open traced file</button>
      </div>
      <label class="atlas-trace-seek">Trace position
        <input v-model.number="step" type="range" min="0" :max="traceEvents.length-1" step="1" aria-label="Execution trace step"/>
      </label>
      <p v-if="currentTrace"><strong>{{currentTrace.file}}:{{currentTrace.line}}</strong> {{currentTrace.breakpoint?' · Breakpoint reached':''}}</p>
      <p v-if="changedLocals.length" class="help">Changed at this step: {{changedLocals.join(', ')}}</p>
      <pre>{{JSON.stringify(currentTrace?.locals||{},null,2)}}</pre>
      <small v-if="trace?.trace_truncated">Trace limited to the first 80 executed lines. This is a replay after execution, not a paused live debugger.</small>
    </div>
  </section>
</template>
<style scoped>
.atlas-editor{border:1px solid var(--line,#cbd5e1);border-radius:12px;overflow:hidden;max-width:100%;background:var(--surface,#fff)}
.atlas-editor-tabs,.atlas-editor-tools,.atlas-editor-actions{display:flex;align-items:center;gap:8px;flex-wrap:wrap;padding:8px}
.atlas-editor-tabs{border-bottom:1px solid var(--line,#cbd5e1);overflow-x:auto;flex-wrap:nowrap}
.atlas-editor-tabs button{border:0;border-radius:6px;background:transparent;color:inherit;padding:9px 12px;white-space:nowrap;cursor:pointer}
.atlas-editor-tabs .is-active{background:var(--primary-subtle,#dbeafe);font-weight:700}
.atlas-filename{display:flex;align-items:center;gap:8px;font-size:12px}.atlas-filename .input{max-width:165px}
.atlas-editor-body{display:flex;min-height:330px;border-top:1px solid var(--line,#cbd5e1)}
.atlas-editor-gutter{display:flex;flex-direction:column;background:var(--surface-muted,#f1f5f9);min-width:42px;max-height:500px;overflow-y:auto}
.atlas-editor-gutter button{font:12px/20px monospace;height:20px;min-height:20px;border:0;color:var(--muted,#64748b);background:transparent;cursor:pointer}
.atlas-editor-gutter .is-breakpoint{background:#fee2e2;color:#991b1b}.atlas-editor-gutter .is-traced{outline:2px solid #0ea5e9;outline-offset:-2px}
.atlas-editor-edit-layer{position:relative;flex:1;min-width:0;min-height:330px;height:390px;overflow:hidden}
.atlas-editor-source,.atlas-editor-highlight{box-sizing:border-box;position:absolute;inset:0;width:100%;height:100%;margin:0!important;border:0!important;padding:12px!important;tab-size:2;font:var(--ide-font-size,13px)/20px Consolas,'Courier New',monospace!important;white-space:pre!important;overflow:auto;letter-spacing:0;word-spacing:0}
.atlas-editor-source{resize:none!important;background:transparent!important;color:transparent!important;caret-color:#fff;z-index:2;-webkit-text-fill-color:transparent}
.atlas-editor-source::selection{background:rgba(95,165,250,.35)!important}
.atlas-editor-highlight{pointer-events:none;z-index:1;background:#121a29;color:#e2e8f0;scrollbar-width:none;overflow-wrap:normal}
.atlas-editor-highlight::-webkit-scrollbar{display:none}
.atlas-editor-body.atlas-theme-light .atlas-editor-highlight{background:#f8fafc;color:#15233b}
.atlas-editor-body.atlas-theme-light .atlas-editor-source{caret-color:#111827}
.atlas-editor-highlight .ide-keyword{color:#c9a3ff;font-weight:600}
.atlas-editor-highlight .ide-comment{color:#7fb199}
.atlas-editor-highlight .ide-string{color:#edba81}
.atlas-editor-highlight .ide-number{color:#91d6f5}
.atlas-theme-light .ide-keyword{color:#6943ac}.atlas-theme-light .ide-comment{color:#287353}.atlas-theme-light .ide-string{color:#a34f17}.atlas-theme-light .ide-number{color:#176ca1}
.atlas-editor-setting{font-size:12px;display:flex;align-items:center;gap:4px}.atlas-editor-setting select{border:1px solid #94a3b8;border-radius:5px;background:var(--surface,#fff);color:inherit}

.atlas-editor-findbar{display:flex;align-items:center;gap:7px;flex-wrap:wrap;padding:5px 8px;border-bottom:1px solid var(--line,#cbd5e1)}
.atlas-editor-findbar input{width:135px;border:1px solid #94a3b8;padding:6px;border-radius:6px;background:var(--surface,#fff);color:inherit}
.atlas-position{font-size:11px;color:var(--muted,#64748b);margin-left:auto}
.atlas-editor .help,.atlas-editor .notice{margin:8px}.atlas-trace{padding:12px;border-top:1px solid var(--line,#cbd5e1)}
.atlas-trace pre{white-space:pre-wrap;max-height:150px;overflow:auto}

.atlas-editor-highlight .ide-literal{color:#ff9cb7;font-weight:600}
.atlas-editor-highlight .ide-builtin{color:#7ddbd4}
.atlas-editor-highlight .ide-type{color:#81c4fa}
.atlas-editor-highlight .ide-function{color:#f8d18a}
.atlas-editor-highlight .ide-variable{color:#e2e8f0}
.atlas-editor-highlight .ide-operator{color:#e7a9ee}
.atlas-editor-highlight .ide-punctuation{color:#a8b7d4}
.atlas-editor-highlight .ide-directive{color:#c79bf8}
.atlas-theme-light .ide-literal{color:#a52156}
.atlas-theme-light .ide-builtin{color:#006c69}
.atlas-theme-light .ide-type{color:#075891}
.atlas-theme-light .ide-function{color:#905000}
.atlas-theme-light .ide-variable{color:#202e43}
.atlas-theme-light .ide-operator{color:#894b9b}
.atlas-theme-light .ide-punctuation{color:#526178}
.atlas-theme-light .ide-directive{color:#6337a6}
</style>

<style scoped>
.atlas-diagnostics{border-top:1px solid var(--line,#cbd5e1);padding:10px;background:var(--surface,#fff)}
.atlas-diagnostics-heading{display:flex;justify-content:space-between;gap:12px;flex-wrap:wrap;font-size:12px;margin-bottom:6px}
.atlas-diagnostics-heading span{color:var(--muted,#64748b)}
.atlas-diagnostics-items{max-height:170px;overflow:auto;display:grid;gap:3px}
.atlas-diagnostic-item{background:transparent;border:0;padding:7px 9px;text-align:left;cursor:pointer;font:12px/1.5 Consolas,monospace;color:inherit;display:flex;gap:8px;border-radius:5px;overflow-wrap:anywhere}
.atlas-diagnostic-item:hover:not(:disabled),.atlas-diagnostic-item:focus-visible{background:var(--primary-subtle,#dbeafe)}
.atlas-diagnostic-item:disabled{cursor:default;opacity:.75}
.atlas-diagnostic-item.is-error .atlas-diagnostic-symbol{color:#dc2626}
.atlas-diagnostic-item.is-warning .atlas-diagnostic-symbol{color:#b45309}
</style>

<style scoped>
/* Phase 21: shared full-window coding view for Studio, quizzes and assignments. */
.atlas-editor--fullscreen{position:fixed!important;inset:0!important;width:100vw!important;width:100dvw!important;height:100vh!important;height:100dvh!important;z-index:4500;display:flex!important;flex-direction:column!important;overflow-y:auto!important;background:var(--surface,#fff);color:var(--text,#15263a);border-radius:0!important;}
.atlas-editor--fullscreen .atlas-editor-tabs,.atlas-editor--fullscreen .atlas-editor-tools{flex:0 0 auto;}
.atlas-editor--fullscreen .atlas-editor-body{flex:1 1 auto;min-height:300px;overflow:hidden;}
.atlas-editor--fullscreen .atlas-editor-gutter{max-height:none;overflow:auto;}
.atlas-editor--fullscreen .atlas-editor-edit-layer{height:auto!important;min-height:300px;flex:1 1 auto;}
.atlas-editor--fullscreen .atlas-editor-source,.atlas-editor--fullscreen .atlas-editor-highlight{height:100%!important;}
.atlas-fullscreen-status{font-size:12px;font-weight:650;color:inherit;opacity:.85;flex:1 1 210px;}
@media(max-width:650px){.atlas-editor--fullscreen .atlas-editor-body{min-height:42dvh;}.atlas-editor--fullscreen .atlas-editor-tools{max-height:28dvh;overflow:auto;}}
</style>
