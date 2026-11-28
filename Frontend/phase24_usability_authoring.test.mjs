import test from 'node:test'
import assert from 'node:assert/strict'
import { readFileSync } from 'node:fs'
import {flattenAuthorizedCourse,searchAuthorized,courseRoute,searchQuestionInventory} from './src/utils/phase24Search.js'
import {loadPreferences,savePreferences,applyPreferences} from './src/utils/phase24Preferences.js'
import {insertAuthoringSnippet,previewBlocks,validateCodingSamples} from './src/utils/phase24Authoring.js'
import {codingStarter} from './src/utils/phase24CodingStarters.js'
import {importPresetBundle,loadPresets} from './src/utils/assessmentPresets.js'
const load=(name)=>readFileSync(new URL(name,import.meta.url),'utf8')
test('Phase24 search routes reject nonpositive/unsafe ids and invalid tabs',()=>{
 assert.equal(courseRoute('3','path'),'/offerings/3?tab=path')
 assert.equal(courseRoute('-1'),null)
 assert.equal(courseRoute('3;delete'),null)
 assert.equal(courseRoute(3,'admin'),'/offerings/3?tab=overview')
})
test('locked module lesson text and hidden answer keys are excluded from search',()=>{
 const items=flattenAuthorizedCourse({offering_id:9,course_code:'CS1',course_name:'Programming'},
 {modules:[{title:'Restricted',locked:true,lessons:[{title:'Hidden lesson',body:'SECRET-ANSWERS'}]},{title:'Public module',locked:false,lessons:[{title:'Loops',body:'iteration basics'}]}]},
 {quizzes:[{quiz_title:'Quiz 1',answer_key:'NO-LEAK',hidden_tests:'SECRET-TEST'}]})
 assert.equal(searchAuthorized(items,'SECRET-ANSWERS').length,0)
 assert.equal(searchAuthorized(items,'SECRET-TEST').length,0)
 assert.equal(searchAuthorized(items,'iteration').length,1)
 assert.equal(searchAuthorized(items,'Iteration')[0].text,undefined)
 assert.equal(searchAuthorized(items,'Quiz 1').length,1)
})
test('search splits keywords, filters kinds and bounds results',()=>{
 const items=[{kind:'Course',title:'Algorithms Foundations',to:'/catalog'},{kind:'Lesson',title:'Algorithms advanced',detail:'Week one',to:'/catalog'}]
 assert.equal(searchAuthorized(items,'Algorithms week',{kind:'Lesson'}).length,1)
 assert.equal(searchAuthorized(items,'Algorithms',{limit:1}).length,1)
 assert.deepEqual(searchQuestionInventory([{question_id:3,question_text:'Stacks',solution:'SECRET',topic_tag:'DS'}])[0],{kind:'Question',title:'Stacks',detail:' · DS',to:'/question-bank'})
})
test('preferences are account-scoped, constrained, and apply only display data',()=>{
 const mem=new Map(),storage={getItem:k=>mem.get(k)||null,setItem:(k,v)=>mem.set(k,v)}
 const changed=savePreferences('instructor1',{theme:'dark',textScale:'extra',reduceMotion:true,accountRole:'ADMIN'},storage)
 assert.equal(changed.theme,'dark')
 assert.equal(changed.accountRole,undefined)
 assert.equal(loadPreferences('instructor2',storage).theme,'light')
 assert.equal(loadPreferences('instructor1',storage).reduceMotion,true)
 const dom={dataset:{}};applyPreferences(dom,changed)
 assert.equal(dom.dataset.edusphereMotion,'reduced')
 assert.equal(dom.dataset.edusphereText,'extra')
})
test('authoring snippets and reading preview never interpret HTML',()=>{
 const src=insertAuthoringSnippet('<script>alert(1)</script>','heading')
 assert.match(src,/<script>alert\(1\)<\/script>/)
 assert.ok(previewBlocks(src).every(x=>x.type!=='html'))
 assert.deepEqual(previewBlocks('## Intro\n- First\n```python\nprint(1)\n```').map(x=>x.type),['heading','bullet','code'])
 assert.equal(insertAuthoringSnippet('ABC','heading',1,2).startsWith('A## Topic'),true)
})
test('coding examples validate duplicate inputs and missing public samples',()=>{
 assert.ok(validateCodingSamples([{input:'1',expected_output:'2',hidden:true}]).some(x=>x.includes('public')))
 assert.ok(validateCodingSamples([{input:'1',expected_output:'2',hidden:false},{input:'1',expected_output:'3',hidden:true}]).some(x=>x.includes('repeats')))
 assert.deepEqual(validateCodingSamples([{input:'1',expected_output:'2',hidden:false},{input:'2',expected_output:'4',hidden:true}]),[])
 assert.match(codingStarter('python','input'),/input/)
 assert.equal(codingStarter('ruby','function'),null)
})
test('Phase24 UI routes and backend workflows are connected, not decorative',()=>{
 const router=load('./src/router/index.js'),api=load('./src/services/api.js')
 assert.match(router,/GlobalSearchView/)
 assert.match(api,/copyLearningPath:/)
 assert.match(api,/bulkQuestionTopics:/)
 assert.match(load('./src/views/instructor/QuestionBankView.vue'),/bulkTag\(true\)/)
 assert.match(load('./src/components/workspace/WorkspaceLearningPathTab.vue'),/previewCopy/)
 assert.match(load('./src/views/WebStudioView.vue'),/loadCodingStarter/)
})

test('practice preset bundle import is validated atomically and never carries official grading IDs',()=>{
 const map=new Map(),storage={getItem:k=>map.get(k)||null,setItem:(k,v)=>map.set(k,v)}
 const original=globalThis.localStorage;globalThis.localStorage=storage
 try{
  const kind='quiz',payload={format:'edusphere-practice-presets-v1',kind,items:[{name:'Practice weekly',value:{quiz_title:'Revision',question_draw_count:200,component_id:900,hidden_test:'SECRET',mode:'GRADED'}}]}
  const ok=importPresetBundle('teacher24',kind,payload)
  assert.equal(ok.ok,true)
  assert.equal(loadPresets('teacher24',kind)[0].value.question_draw_count,200)
  assert.equal(loadPresets('teacher24',kind)[0].value.component_id,undefined)
  assert.equal(loadPresets('teacher24',kind)[0].value.hidden_test,undefined)
  assert.equal(loadPresets('teacher24',kind)[0].value.mode,'PRACTICE')
  const invalid={...payload,items:[...payload.items,{name:'DROP <script>',value:{}}]}
  assert.equal(importPresetBundle('teacher24',kind,invalid).ok,false)
  assert.equal(loadPresets('teacher24',kind).length,1)
 }finally{if(original===undefined)delete globalThis.localStorage;else globalThis.localStorage=original}
})
