import {test} from 'node:test'
import assert from 'node:assert/strict'
import {readFileSync} from 'node:fs'
import {lessonDocument,lessonInline,insertLessonTool,MAX_LESSON_CHARS} from './src/utils/phase25LessonDocument.js'
import {exportLearningBlueprint,readLearningBlueprint,validateLearningBlueprint} from './src/utils/phase25Blueprints.js'
import {replaceLiteral,countLiteralMatches,lineOffset} from './src/utils/phase25CodeTools.js'
import {bankReviewSummary,reviewQuestion,visibleBankSelection} from './src/utils/phase25BankReview.js'
const read=path=>readFileSync(new URL(path,import.meta.url),'utf8')
test('lesson parser supports formatting and fenced blocks without HTML interpretation',()=>{
 const blocks=lessonDocument('## Heading\n- item\n```python\nprint("x")\n```\n$$\na^2\n$$\n> quote')
 assert.deepEqual(blocks.map(b=>b.kind),['heading','bullet','code','equation','quote'])
 assert.deepEqual(lessonDocument('| Name | Value |\n| --- | --- |\n| A | 10 |')[0].rows,[['Name','Value'],['A','10']])
 assert.deepEqual(lessonInline('<script>alert(1)</script>'),[{kind:'text',text:'<script>alert(1)</script>'}])
 assert.match(read('./src/components/LessonDocument.vue'),/\{\{part\.text\}\}/)
 assert.ok(!read('./src/components/LessonDocument.vue').includes('v-html'))
})
test('link validation rejects script URLs, embedded credentials and non-http schemes',()=>{
 for(const link of ['javascript:alert(1)','data:text/html,bad','https://a:secret@example.org/','file:///etc/passwd']){
   const bits=lessonInline(`[click](${link})`);assert.equal(bits[0].kind,'text')
 }
 assert.equal(lessonInline('[guide](https://example.org/learn)')[0].kind,'link')
})
test('composer enforces existing 4000 character lesson schema',()=>{
 assert.equal(insertLessonTool('text','bold',1,2).text,'t**important text**xt')
 assert.throws(()=>insertLessonTool('x'.repeat(MAX_LESSON_CHARS),'bold'),/4000/)
})
test('blueprints export only teaching text and prerequisites, never student or grading state',()=>{
 const src=[{module_id:7,title:'Topic',status:'PUBLISHED',description:'desc',lessons:[{title:'Lesson',body:'Body',student_id:99,grade:100,resource_path:'/offerings/9?tab=quizzes'}],grade:100},
 {module_id:8,title:'Next',prerequisite_module_id:7,lessons:[]}]
 const bp=exportLearningBlueprint(src)
 assert.equal(bp.modules[1].prerequisite_index,0)
 assert.deepEqual(bp.modules[0].lessons,[{title:'Lesson',body:'Body'}])
 assert.ok(!JSON.stringify(bp).includes('student_id'))
 assert.deepEqual(readLearningBlueprint('bp.json',JSON.stringify(bp)),bp)
})
test('blueprints reject unrecognized fields, duplicate titles and forward prerequisites',()=>{
 const good=exportLearningBlueprint([{module_id:1,title:'T1',lessons:[]}])
 for(const patch of [{grades:[1]},{modules:[{...good.modules[0],hidden_tests:[]} ]},{modules:[good.modules[0],{...good.modules[0]}]}]){
   assert.throws(()=>validateLearningBlueprint({...good,...patch}))
 }
 assert.throws(()=>validateLearningBlueprint({...good,modules:[{...good.modules[0],prerequisite_index:0}]}))
 assert.throws(()=>readLearningBlueprint('bp.json','{broken'))
 assert.throws(()=>readLearningBlueprint('bp.txt',JSON.stringify(good)))
})
test('literal code replacement does not execute regex or change unrelated files',()=>{
 assert.equal(countLiteralMatches('a.* b a.*','a.*'),2)
 const one=replaceLiteral('xX xx','x','z',{caseSensitive:true,start:0,end:1})
 assert.equal(one.text,'zX xx')
 const all=replaceLiteral('Aa aa','aa','xy',{all:true})
 assert.equal(all.count,2);assert.equal(all.text,'xy xy')
 assert.equal(lineOffset('a\nhello\nworld',3,3),10)
 assert.throws(()=>lineOffset('a\nb',3),/between/)
 assert.throws(()=>replaceLiteral('a','a','x'.repeat(1100)),/oversized/)
})
test('instructor bank warnings and batch pick have hard limits',()=>{
 const items=[{question_id:1,question_text:'x',question_type:'MCQ_SINGLE',option_count:1,topic_tag:''},{question_id:2,question_text:'What is a database index in SQL?',question_type:'MCQ_SINGLE',option_count:4,topic_tag:'SQL'}]
 assert.equal(reviewQuestion(items[0]).length,3)
 assert.equal(bankReviewSummary(items).flagged,1)
 assert.deepEqual(visibleBankSelection(items),['1','2'])
 assert.equal(visibleBankSelection(Array.from({length:60},(_,i)=>({question_id:i+1}))).length,50)
})
test('new editor controls, course blueprint endpoint and mark preview are visibly wired',()=>{
 const editor=read('./src/components/StudioProjectEditor.vue'),study=read('./src/components/workspace/WorkspaceLearningPathTab.vue'),mark=read('./src/components/workspace/WorkspaceRosterGradingTab.vue'),api=read('./src/services/api.js')
 assert.ok(editor.includes('replaceMatches(true)')&&editor.includes('goToLine')&&editor.includes('replaceLiteral'))
 assert.ok(study.includes('LessonComposer')&&study.includes('LessonDocument')&&study.includes('previewBlueprint'))
 assert.ok(mark.includes('previewMark')&&mark.includes('previewCurrent')&&mark.includes('Confirm and record'))
 assert.ok(api.includes('importLearningBlueprint:'))
})
