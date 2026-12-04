<script setup>
import { computed, onMounted, onUnmounted, reactive, ref, watch } from 'vue'
import QuizAuthoringLayout from '../../components/workspace/QuizAuthoringLayout.vue'
import { encodeProject } from '../../utils/projectBundle.js'
import { normalizeCaseBatch, parseCaseBatch, caseBatchSummary, codingDraftSignature } from '../../utils/codingCaseBatch.js'
import { buildAttachmentPlan } from '../../utils/quizAuthoringPlan.js'
import StagedQuestionEditor from '../../components/StagedQuestionEditor.vue'
import SqlFixtureBuilder from '../../components/SqlFixtureBuilder.vue'
import {validateStructuredDraft,starterFor} from '../../utils/structuredDraft.js'
import CodingComparisonFields from '../../components/CodingComparisonFields.vue'
import AppShell from '../../components/AppShell.vue'
import SectionCard from '../../components/SectionCard.vue'
import DataTable from '../../components/DataTable.vue'
import StatusBadge from '../../components/StatusBadge.vue'
import LoadingState from '../../components/LoadingState.vue'
import ConfirmDialog from '../../components/ConfirmDialog.vue'
import { api } from '../../services/api.js'
import { getAuthEpoch } from '../../services/http.js'
import { auth } from '../../stores/auth.js'
import { toast } from '../../stores/toast.js'
import { QUESTION_TYPES, displayLabel } from '../../utils/format.js'
import { generateNumericCases } from '../../utils/codingTestGenerator.js'
import { csvCell } from '../../utils/assessmentPlanning.js'
import { parseQuestionImport, exampleQuestionImport, exampleQuestionCsv } from '../../utils/questionBatchImport.js'
import {insertAuthoringSnippet,previewBlocks,authorSnippets,validateCodingSamples} from '../../utils/phase24Authoring.js'
import {reviewQuestion,bankReviewSummary,visibleBankSelection} from '../../utils/phase25BankReview.js'

let importGeneration=0
const importBatch=ref(null),importPreview=ref(null),importError=ref(''),importBusy=ref(false)
const pasteImport=ref(''),pasteFormat=ref('csv'),keepDuplicates=ref(false)
const lastImported=ref([]),removeBusy=ref(false)
// A staged edit is local; revalidate the entire batch before committing.
const editingImportRow=ref(null)
function cancelImportEdit(){editingImportRow.value=null}
function editImportRow(i){if(!importBusy.value)editingImportRow.value=i}
function saveImportEdit(row){
 if(importBusy.value||editingImportRow.value===null)return
 const next=[...importBatch.value.questions];next[editingImportRow.value]=row;importBatch.value={questions:next};importPreview.value=null;cancelImportEdit();previewImport()
}
function downloadStagedBatch(){if(!importBatch.value)return;const url=URL.createObjectURL(new Blob([JSON.stringify(importBatch.value,null,2)],{type:'application/json'}));const a=document.createElement('a');a.href=url;a.download='edusphere_staged_questions.json';a.click();setTimeout(()=>URL.revokeObjectURL(url),1000)}
async function removeSavedQuestions(ids){
 if(removeBusy.value||!ids.length||!window.confirm(`Remove ${ids.length} unused question(s) permanently? Questions used by quizzes, drafts or version histories are protected.`))return
 removeBusy.value=true;const epoch=getAuthEpoch()
 try{const result=await api.quizzes.removeQuestions(ids.map(Number));if(epoch!==getAuthEpoch())return;lastImported.value=lastImported.value.filter(id=>!result.removed_ids.includes(id));toast.success(`Removed ${result.count} questions.`);await refreshBank()}catch(e){if(epoch===getAuthEpoch())toast.error(e.message||'Unable to remove questions. No partial deletion.')}finally{removeBusy.value=false}
}
function clearImport(){importGeneration++;importBusy.value=false;cancelImportEdit();importBatch.value=null;importPreview.value=null;importError.value='';pasteImport.value='';keepDuplicates.value=false}
function removeImportRows(indices){if(importBusy.value||!importBatch.value)return;cancelImportEdit();const selected=new Set(indices);importBatch.value={questions:importBatch.value.questions.filter((_,i)=>!selected.has(i+1))};importPreview.value=null;importError.value='';if(importBatch.value.questions.length)previewImport();else clearImport()}
function loadPastedImport(){if(importBusy.value)return;cancelImportEdit();try{importBatch.value=parseQuestionImport('paste.'+pasteFormat.value,pasteImport.value,{allowInvalidRows:true});keepDuplicates.value=false;previewImport()}catch(e){importBatch.value=null;importPreview.value=null;importError.value=e.message}}

async function chooseImport(event){
  if(importBusy.value)return
  cancelImportEdit();const epoch=getAuthEpoch(),ticket=++importGeneration;importBatch.value=null;importPreview.value=null;importError.value=''
  const file=event.target?.files?.[0]
  if(!file)return
  try{
    if(file.size>250_000)throw new Error('Maximum file size is 250 KB.')
    const content=await file.text();if(epoch!==getAuthEpoch()||ticket!==importGeneration)return
    importBatch.value=parseQuestionImport(file.name,content,{allowInvalidRows:true});keepDuplicates.value=false;await previewImport()
  }catch(e){if(epoch===getAuthEpoch()&&ticket===importGeneration)importError.value=e.message}finally{event.target.value=''}
}
async function previewImport(){
  if(!importBatch.value||importBusy.value)return
  const epoch=getAuthEpoch(),ticket=++importGeneration;importBusy.value=true;importError.value='';importPreview.value=null
  try{const result=await api.quizzes.importQuestions({...importBatch.value,dry_run:true});if(epoch===getAuthEpoch()&&ticket===importGeneration)importPreview.value=result}
  catch(e){if(epoch===getAuthEpoch()&&ticket===importGeneration)importError.value=e.message}finally{if(ticket===importGeneration)importBusy.value=false}
}
async function commitImport(){
  if(!importPreview.value||!importBatch.value||importBusy.value||editingImportRow.value!==null||importPreview.value.errors?.length)return
  const collisions=importPreview.value.duplicates?.length||0
  if(collisions&&!keepDuplicates.value){removeImportRows(importPreview.value.duplicates.map(d=>d.row));return}
  const warning=collisions?` ${collisions} rows match questions already visible in your bank. New copies will still be created.`:''
  if(!window.confirm(`Create ${importPreview.value.count} NEW questions? No quizzes will be changed automatically.${warning}`))return
  const epoch=getAuthEpoch(),ticket=++importGeneration;importBusy.value=true;importError.value=''
  try{
    const result=await api.quizzes.importQuestions({...importBatch.value,dry_run:false,
      acknowledge_duplicates:collisions>0,preview_token:importPreview.value.preview_token})
    if(epoch!==getAuthEpoch()||ticket!==importGeneration)return
    lastImported.value=result.created_ids.map(Number);toast.success(`Created ${result.created_ids.length} new questions.`)
    clearImport()
    await refreshBank()
  }catch(e){if(epoch===getAuthEpoch()&&ticket===importGeneration)importError.value=e.message}finally{if(ticket===importGeneration)importBusy.value=false}
}
const exportBusy=ref(false)
async function exportSelectedQuestions(){
 const ids=bulkTagIds.value.map(Number),epoch=getAuthEpoch(),ticket=bankGeneration
 if(exportBusy.value||!ids.length||!window.confirm('Export selected questions including private answers and hidden tests? Keep the file private. Generated variants cannot be exported.'))return
 exportBusy.value=true
 try{const data=await api.quizzes.exportQuestions(ids);if(epoch!==getAuthEpoch()||ticket!==bankGeneration)return
 const url=URL.createObjectURL(new Blob([JSON.stringify(data,null,2)],{type:'application/json'}));const a=document.createElement('a');a.href=url;a.download='edusphere_private_question_exchange.json';a.click();setTimeout(()=>URL.revokeObjectURL(url),1000)
 }catch(e){if(epoch===getAuthEpoch()&&ticket===bankGeneration)toast.error(e.message||'Export failed.')}finally{exportBusy.value=false}
}
function downloadCsvTemplate(){
  const url=URL.createObjectURL(new Blob(['\uFEFF'+exampleQuestionCsv()],{type:'text/csv;charset=utf-8'}))
  const a=document.createElement('a');a.href=url;a.download='edusphere_mcq_import_template.csv';a.click()
  setTimeout(()=>URL.revokeObjectURL(url),1000)
}
function downloadImportExample(){
  const url=URL.createObjectURL(new Blob([exampleQuestionImport()],{type:'application/json;charset=utf-8'}))
  const a=document.createElement('a');a.href=url;a.download='edusphere_question_import_example.json';a.click()
  setTimeout(()=>URL.revokeObjectURL(url),1000)
}

const questions = ref([])
const bulkTagIds=ref([]), bulkTopic=ref(''), bulkTagPreview=ref(null), bulkTagBusy=ref(false),bulkTagMessage=ref('')
const questionPreview=computed(()=>previewBlocks(createForm.question_text))
const codingSampleWarnings=computed(()=>createForm.question_type==='CODING'?validateCodingSamples(quickCoding.tests):[])
function insertQuestionText(kind){createForm.question_text=insertAuthoringSnippet(createForm.question_text,kind)}
function toggleTopicBatch(q){const id=String(q.question_id);bulkTagPreview.value=null;bulkTagMessage.value='';bulkTagIds.value=bulkTagIds.value.includes(id)?bulkTagIds.value.filter(v=>v!==id):bulkTagIds.value.length<50?[...bulkTagIds.value,id]:bulkTagIds.value}
async function bulkTag(dry_run){if(!bulkTagIds.value.length||bulkTagBusy.value)return;bulkTagBusy.value=true;bulkTagMessage.value='';try{const ids=bulkTagIds.value.map(Number);if(!dry_run && (!bulkTagPreview.value || bulkTagPreview.value.signature!==JSON.stringify([ids,bulkTopic.value]) || !window.confirm(`Apply topic to ${ids.length} questions in one transaction? Attempts and other question data remain unchanged.`)))return;const result=await api.quizzes.bulkQuestionTopics(ids,bulkTopic.value,dry_run);if(dry_run){bulkTagPreview.value={...result,signature:JSON.stringify([ids,bulkTopic.value])};bulkTagMessage.value=`Validated ${result.validated_count} editable questions. No writes yet.`}else{if(!bulkTagPreview.value||bulkTagPreview.value.signature!==JSON.stringify([ids,bulkTopic.value]))throw new Error('Selection changed; preview again.');bulkTagPreview.value=null;bulkTagIds.value=[];bulkTagMessage.value=`Updated ${result.updated_count} topics atomically.`;await refreshBank()} }catch(e){bulkTagMessage.value=e.message||'Topic update failed.';bulkTagPreview.value=null}finally{bulkTagBusy.value=false}}
const bankScope = ref('teacher'), bankScopeValue=ref(''), availableOfferings=ref([])
const availableCourses=computed(()=>[...new Set(availableOfferings.value.map(o=>o.course_code).filter(Boolean))].sort())
function selectedBankQuery(){return bankScope.value==='class'?{offering_id:bankScopeValue.value}:
 bankScope.value==='course'?{course_code:bankScopeValue.value}:{}}
let bankGeneration=0,detailGeneration=0,readinessGeneration=0,quizChoicesGeneration=0,assessmentGeneration=0,officialGeneration=0
const bankError=ref(''),bankBusy=ref(false)
function clearQuestionDetail(){detailGeneration++;readinessGeneration++;detail.value=null;readiness.value=null;readinessBusy.value=false;attachForm.question_id=''}
async function refreshBank(){
 const ticket=++bankGeneration,epoch=getAuthEpoch(),query=selectedBankQuery()
 const current=()=>ticket===bankGeneration&&epoch===getAuthEpoch()
 batchIds.value=[];bulkTagIds.value=[];bulkTagPreview.value=null;questions.value=[];clearQuestionDetail();bankError.value='';bankBusy.value=true
 try{
   if(bankScope.value!=='teacher'&&!bankScopeValue.value)return
   const result=await api.quizzes.questions(query);if(current())questions.value=rows(result)
 }catch(e){if(current())bankError.value=e.message||'Question bank unavailable.'}finally{if(current())bankBusy.value=false}
}
async function changeScope(){batchIds.value=[];bankScopeValue.value='';await refreshBank()}
const detail = ref(null)
const quizzes = ref([])
const error = ref('')
const loading = ref(true)
const pending = reactive({create:false, option:false, attach:false, clone:false})
const confirmAttach = ref(false)
const role = computed(() => auth.state.user?.role)
const createForm = reactive({ question_text:'', question_type:'MCQ_SINGLE', true_false_correct:'YES' })
const quickOptions=ref([0,1,2,3].map(()=>({text:'',correct:false})))
const quickSingleCorrect=ref(0)
const quickCoding=reactive({languages:['python'],tests:[{input:'',expected_output:'',weight:1,hidden:true}]})
const quickCodingLanguageChoices=['python','c','cpp','javascript','typescript','java','go','ruby','php','perl']
// Templates are authoring hints; an instructor must supply content and submit manually.
const authorTemplates=[
 {id:'single',label:'Single-answer MCQ'},
 {id:'multi',label:'Multiple-answer MCQ'},
 {id:'coding',label:'Coding exercise'},
 {id:'tf',label:'True / False'},
]
function useAuthorTemplate(id){
 if(createForm.question_text.trim() || quickOptions.value.some(o=>o.text.trim())){
   if(!window.confirm('Replace the unsaved question text and choices with an empty starter?'))return
 }
 createForm.question_text=''
 createForm.question_type=({single:'MCQ_SINGLE',multi:'MCQ_MULTI',coding:'CODING',tf:'TRUE_FALSE'})[id]||'MCQ_SINGLE'
 createForm.true_false_correct='YES'
 quickOptions.value=[0,1,2,3].map(()=>({text:'',correct:false}))
 quickSingleCorrect.value=0
 if(id==='coding')quickCoding.tests=[{input:'',expected_output:'',weight:1,hidden:false},{input:'',expected_output:'',weight:1,hidden:true}]
}
const quickCorrectCount=computed(()=>createForm.question_type==='MCQ_SINGLE'?1:quickOptions.value.filter(option=>option.correct).length)
const composerProblems=computed(()=>{
 const problems=[]
 if(!createForm.question_text.trim())problems.push('Add a question or problem statement')
 if(['MCQ_SINGLE','MCQ_MULTI'].includes(createForm.question_type)){
   const values=quickOptions.value.map(option=>option.text.trim())
   if(values.some(value=>!value))problems.push('Fill in every answer choice')
   if(new Set(values.filter(Boolean).map(value=>value.toLowerCase())).size!==values.filter(Boolean).length)problems.push('Answer choices must be unique')
   if(createForm.question_type==='MCQ_MULTI'&&quickCorrectCount.value<1)problems.push('Mark at least one correct choice')
 }
 if(createForm.question_type==='CODING'){
   if(!quickCoding.languages.length)problems.push('Choose at least one compiler language')
   if(!quickCoding.tests.length)problems.push('Add at least one behavioral test')
 }
 return problems
})

function addQuickOption(){if(quickOptions.value.length<12)quickOptions.value.push({text:'',correct:false})}
function removeQuickOption(i){if(quickOptions.value.length<=2)return;quickOptions.value.splice(i,1);if(i===quickSingleCorrect.value)quickSingleCorrect.value=0;else if(i<quickSingleCorrect.value)quickSingleCorrect.value--}
function weightShare(tests,weight){const total=tests.reduce((sum,t)=>sum+(Number(t.weight)||0),0);return total>0?(100*Number(weight||0)/total).toFixed(1):"0.0"}
function addQuickCodingTest(){if(quickCoding.tests.length<20)quickCoding.tests.push({input:'',expected_output:'',weight:1,hidden:true})}
function removeQuickCodingTest(i){if(quickCoding.tests.length>1)quickCoding.tests.splice(i,1)}
const attachSearch=ref('')
const attachCandidates=computed(()=>questions.value.filter(q=>
  !attachSearch.value.trim()||String(q.question_text||'').toLowerCase().includes(attachSearch.value.trim().toLowerCase())||String(q.question_id).includes(attachSearch.value.trim())))

const optionForm = reactive({ option_text:'', is_correct:'N', option_order:1, match_side:'L', match_key:'' })
const attachForm = reactive({ quiz_id:'', question_id:'', question_order:1, question_marks:1 })
const numericForm = reactive({ expected_value:'', tolerance:0 })
const topicDraft=ref('')
const variantEnabled=ref(false)
const variantPreview=ref(null),previewBusy=ref(false)
const variantDraft=reactive({a_min:1,a_max:20,b_min:1,b_max:20,operation:'ADD',tolerance:'0'})
const readiness=ref(null)
const readinessBusy=ref(false)
async function inspectReadiness(){
  if(!detail.value?.question?.question_id||readinessBusy.value)return
  const id=detail.value.question.question_id, ticket=++readinessGeneration,epoch=getAuthEpoch()
  const current=()=>ticket===readinessGeneration&&epoch===getAuthEpoch()&&detail.value?.question?.question_id===id
  readinessBusy.value=true;readiness.value=null
  try{const result=await api.quizzes.questionReadiness(id);if(current())readiness.value=result}
  catch(e){if(current())toast.error(e.message)}finally{if(current())readinessBusy.value=false}
}
const choiceEnabled=ref(false)
const choiceBusy=ref(false)
const choicePreviews=ref(null)
const choiceDraft=reactive({kind:'ARITHMETIC_MCQ',a_min:1,a_max:20,b_min:1,b_max:20,
  operation:'ADD',distractor_deltas:[-2,1,3],false_offset:1})
const history=ref(null)
const historyBusy=ref(false)
const versionBusy=ref(false)
async function saveChoices(){
  if(!detail.value?.question?.question_id||choiceBusy.value)return
  choiceBusy.value=true
  try{
    const kind=detail.value.question.question_type
    const cfg=choiceEnabled.value?{
      kind:kind==='MCQ_MULTI'?'ARITHMETIC_MULTI':kind==='TRUE_FALSE'?'ARITHMETIC_TRUE_FALSE':'ARITHMETIC_MCQ',
      a_min:Number(choiceDraft.a_min),a_max:Number(choiceDraft.a_max),
      b_min:Number(choiceDraft.b_min),b_max:Number(choiceDraft.b_max),
      operation:choiceDraft.operation,
      ...(kind==='TRUE_FALSE'?{false_offset:Number(choiceDraft.false_offset)}:
        {distractor_deltas:choiceDraft.distractor_deltas.slice(0,kind==='MCQ_MULTI'?2:3).map(Number)})}:null
    await api.quizzes.choiceVariants(detail.value.question.question_id,cfg)
    await showQuestion(detail.value.question.question_id)
    toast.success('Per-attempt choice variants saved.')
  }catch(e){toast.error(e.message)}finally{choiceBusy.value=false}
}
async function previewChoices(){
  if(!detail.value?.question?.question_id||choiceBusy.value||!choiceEnabled.value)return
  choiceBusy.value=true;choicePreviews.value=null
  try{
    const kind=detail.value.question.question_type
    choicePreviews.value=await api.quizzes.previewChoiceVariants(detail.value.question.question_id,{
      kind:kind==='MCQ_MULTI'?'ARITHMETIC_MULTI':kind==='TRUE_FALSE'?'ARITHMETIC_TRUE_FALSE':'ARITHMETIC_MCQ',
      a_min:Number(choiceDraft.a_min),a_max:Number(choiceDraft.a_max),
      b_min:Number(choiceDraft.b_min),b_max:Number(choiceDraft.b_max),operation:choiceDraft.operation,
      ...(kind==='TRUE_FALSE'?{false_offset:Number(choiceDraft.false_offset)}:
        {distractor_deltas:choiceDraft.distractor_deltas.slice(0,kind==='MCQ_MULTI'?2:3).map(Number)})})
  }catch(e){toast.error(e.message)}finally{choiceBusy.value=false}
}
async function loadHistory(){
  if(!detail.value?.question?.question_id||historyBusy.value)return
  historyBusy.value=true;history.value=null
  try{history.value=await api.quizzes.codingVersionHistory(detail.value.question.question_id)}
  catch(e){toast.error(e.message)}finally{historyBusy.value=false}
}
async function createVersion(){
  if(!detail.value?.question?.question_id||versionBusy.value)return
  versionBusy.value=true
  try{
    const saved=await api.quizzes.newCodingVersion(detail.value.question.question_id)
    questions.value=rows(await api.quizzes.questions(selectedBankQuery()))
    await showQuestion(saved.question_id)
    toast.success(`New coding problem version ${saved.version} created. Existing quizzes remain unchanged.`)
  }catch(e){toast.error(e.message)}finally{versionBusy.value=false}
}

async function saveVariant(){
  if(!detail.value?.question?.question_id)return
  try{
    const cfg=variantEnabled.value?{...variantDraft,
      a_min:Number(variantDraft.a_min),a_max:Number(variantDraft.a_max),
      b_min:Number(variantDraft.b_min),b_max:Number(variantDraft.b_max)}:null
    await api.quizzes.numericVariants(detail.value.question.question_id,cfg)
    toast.success('Per-attempt numerical variants saved.');await showQuestion(detail.value.question.question_id)
  }catch(e){toast.error(e.message)}
}
async function previewVariants(){
  if(!detail.value?.question?.question_id||!variantEnabled.value||previewBusy.value)return
  previewBusy.value=true;variantPreview.value=null
  try{
    variantPreview.value=await api.quizzes.previewNumericVariants(detail.value.question.question_id,{
      ...variantDraft,a_min:Number(variantDraft.a_min),a_max:Number(variantDraft.a_max),
      b_min:Number(variantDraft.b_min),b_max:Number(variantDraft.b_max)})
  }catch(e){toast.error(e.message)}finally{previewBusy.value=false}
}
async function saveTopic(){
  if(!detail.value?.question?.question_id)return
  try{await api.quizzes.questionTopic(detail.value.question.question_id,topicDraft.value)
    toast.success('Academic topic saved.');await showQuestion(detail.value.question.question_id)}
  catch(e){toast.error(e.message)}
}

const keywordForm = reactive({ keyword_order:1, keyword_text:'' })
const codingMode=ref('console'), signatureName=ref('solve'), signatureParams=ref('x')
const modeFields=()=>codingMode.value==='console'?{}:{assessment_mode:codingMode.value,...(codingMode.value!=='sqlite_select'?{function_signature:{name:signatureName.value.trim(),parameters:signatureParams.value.trim()?signatureParams.value.split(',').map(s=>s.trim()):[]}}:{})}
const structuredStarter=computed(()=>{try{return starterFor(codingMode.value,modeFields().function_signature)}catch{return 'Enter a valid signature.'}})
const codingForm = reactive({languages:['python','c','cpp'],tests:[{input:'',expected_output:'',weight:1,hidden:true}]})
const reference = reactive({language:'python',code:'',filesText:'{}',busy:false,result:null})
const codingSaving=ref(false),caseJson=ref(''),caseImportError=ref('')
const draftSignature=computed(()=>{const base=codingDraftSignature(codingForm.languages,codingForm.tests);return base?JSON.stringify([base,modeFields()]):null})
const savedSignature=computed(()=>detail.value?.coding_config ? JSON.stringify([codingDraftSignature(detail.value.coding_config.languages,detail.value.coding_config.tests),Object.fromEntries(['assessment_mode','function_signature'].filter(k=>k in detail.value.coding_config).map(k=>[k,detail.value.coding_config[k]]))]) : null)
const codingDirty=computed(()=>!draftSignature.value||draftSignature.value!==savedSignature.value)
const caseValidation=computed(()=>{try{return {summary:caseBatchSummary(codingForm.tests),error:''}}catch(e){return {summary:null,error:e.message}}})
const caseSummary=computed(()=>caseValidation.value.summary)
let referenceRevision=0
watch([draftSignature,()=>reference.language,()=>reference.code,()=>reference.filesText,()=>detail.value?.question?.question_id],()=>{referenceRevision++;reference.result=null},{flush:'sync'})
function importCases(){
  if(codingSaving.value)return
  caseImportError.value=''
  try{const next=parseCaseBatch(caseJson.value);if(!window.confirm(`Replace the local draft with ${next.length} test cases? Nothing is saved until you save the auto-grader.`))return;codingForm.tests=next;caseJson.value='';toast.success('Test cases imported into the local draft.')}
  catch(e){caseImportError.value=e.message}
}
function copyCasesToEditor(){
  if(codingSaving.value)return
  try{caseJson.value=JSON.stringify(normalizeCaseBatch(codingForm.tests),null,2);caseImportError.value=''}catch(e){caseImportError.value=e.message}
}
function duplicateCase(index){if(!codingSaving.value&&codingForm.tests.length<20){const next=JSON.parse(JSON.stringify(codingForm.tests[index]));codingForm.tests.splice(index+1,0,next)}}
function moveCase(index,offset){const target=index+offset;if(codingSaving.value||target<0||target>=codingForm.tests.length)return;const next=[...codingForm.tests];[next[index],next[target]]=[next[target],next[index]];codingForm.tests=next}
async function validateReference(){
  if(!detail.value?.question?.question_id||!reference.code.trim()||reference.busy||codingDirty.value||codingSaving.value)return
  const id=detail.value.question.question_id, ticket=detailGeneration,epoch=getAuthEpoch(),revision=referenceRevision
  const current=()=>ticket===detailGeneration&&epoch===getAuthEpoch()&&revision===referenceRevision
  let source
  try{source=encodeProject(reference.language,reference.code,reference.filesText)}catch(e){toast.error(e.message);return}
  reference.busy=true;reference.result=null
  try{const result=await api.quizzes.preflightCodingQuestion(id,{language:reference.language,code:source});if(current())reference.result=result}
  catch(e){if(current())toast.error(e.message)}finally{reference.busy=false}
}

const caseGenerator=reactive({kind:'sum',seed:42,count:5})
function generateCases() {
  try {
    const next=generateNumericCases({...caseGenerator,count:Number(caseGenerator.count),seed:Number(caseGenerator.seed)})
    if(codingForm.tests.some(t=>t.input.trim()||t.expected_output.trim())&&!window.confirm('Replace existing unsaved test cases?'))return
    codingForm.tests=next
    toast.success('Generated test cases locally. Review and save them to publish.')
  } catch(e){toast.error(e.message)}
}
const codingLanguages = ref([{value:'python',label:'Python 3'},{value:'c',label:'C (C11)'},{value:'cpp',label:'C++ (C++17)'},{value:'javascript',label:'JavaScript (Node.js)'},{value:'java',label:'Java (JDK 17)'},{value:'go',label:'Go'},{value:'ruby',label:'Ruby'},{value:'php',label:'PHP'},{value:'perl',label:'Perl 5'}])
function addCodingTest(){if(codingForm.tests.length<20)codingForm.tests.push({input:'',expected_output:'',weight:1,hidden:true})}
function removeCodingTest(index){if(codingForm.tests.length>1)codingForm.tests.splice(index,1)}
async function saveCoding(){
  if(!detail.value?.question?.question_id||codingSaving.value||reference.busy)return
  const id=detail.value.question.question_id,ticket=detailGeneration,epoch=getAuthEpoch()
  const current=()=>ticket===detailGeneration&&epoch===getAuthEpoch()
  codingSaving.value=true;reference.result=null
  try{
    if(!codingForm.languages.length)throw new Error('Select at least one programming language.')
    const tests=normalizeCaseBatch(codingForm.tests)
    const config={languages:[...codingForm.languages],tests,...modeFields()}
    if(codingMode.value!=='console')validateStructuredDraft(config)
    await api.quizzes.codingConfig(id,config)
    if(current()){toast.success('Programming languages and grading cases saved.');await showQuestion(id)}
  }catch(e){if(current())toast.error(e.message)}finally{codingSaving.value=false}
}

const questionSearch = ref('')
const reviewOnly=ref(false)
const reviewSummary=computed(()=>bankReviewSummary(questions.value))
function selectFilteredTopics(){bulkTagIds.value=visibleBankSelection(filteredQuestions.value,bulkTagIds.value,50);bulkTagPreview.value=null;bulkTagMessage.value='Selected up to 50 authorized questions. Preview on server before committing.'}
const questionTypeFilter = ref('ALL')
// Phase 14: local batch planner. Only instructor-authorized API calls can write.
const topicFilter=ref('ALL')
const availableTopics=computed(()=>[...new Set(questions.value.map(q=>String(q.topic_tag||'').trim()).filter(Boolean))].sort())
const showAuthoringLayout=ref(false), individualBatchMarks=ref(false), batchOverrides=ref({})
const batchIds=ref([]),batchBusy=ref(false),batchMarks=ref(1),batchStart=ref(1),batchProgress=ref('')
watch(batchIds,ids=>{batchOverrides.value=Object.fromEntries(Object.entries(batchOverrides.value).filter(([id])=>ids.includes(id)))},{flush:'sync'})
function toggleBatch(q){
  const id=String(q.question_id)
  batchIds.value=batchIds.value.includes(id)?batchIds.value.filter(x=>x!==id):batchIds.value.length<50?[...batchIds.value,id]:batchIds.value
  if(batchIds.value.length===50)batchProgress.value='Batch limit: 50 questions per operation.'
}
const batchQuestions=computed(()=>batchIds.value.map(id=>questions.value.find(q=>String(q.question_id)===id)).filter(Boolean))
const plannedBatch=computed(()=>{try{return buildAttachmentPlan(batchQuestions.value.map(q=>q.question_id),batchStart.value,batchMarks.value,individualBatchMarks.value,batchOverrides.value)}catch{return null}})
async function attachBatch(){
  if(batchBusy.value||!selectedQuiz.value||batchQuestions.value.length<1)return
  const plan=plannedBatch.value
  if(!plan){toast.error('Enter a valid starting order and marks (up to two decimals).');return}
  const order=plan.payload.start_order, signature=JSON.stringify(plan.payload)
  const batch=[...batchQuestions.value],quizId=Number(selectedQuiz.value.quiz_id),epoch=getAuthEpoch(),ticket=bankGeneration
  const current=()=>epoch===getAuthEpoch()&&ticket===bankGeneration&&Number(selectedQuiz.value?.quiz_id)===quizId&&batch.map(q=>String(q.question_id)).join(',')===batchIds.value.join(',')&&JSON.stringify(plannedBatch.value?.payload)===signature
  if(!window.confirm(`Attach ${batch.length} questions to ${selectedQuiz.value.quiz_title} starting at order ${order}, totaling ${plan.total} marks? The whole batch commits or rolls back together. Existing attempts remain protected.`))return
  batchBusy.value=true;batchProgress.value='Checking readiness…'
  try{
    for(const q of batch){
      const readiness=await api.quizzes.questionReadiness(q.question_id)
      if(!current())throw new Error('Quiz or bank selection changed; review the queue again.')
      if(!readiness?.ready)throw new Error(`Question ${q.question_id} is not ready: ${(readiness?.issues||[]).join('; ')||'review its answer keys'}`)
    }
    batchProgress.value='Attaching as one database transaction…'
    if(!current())throw new Error('Quiz or bank selection changed; review the queue again.')
    const result=await api.quizzes.attachQuestionBatch(quizId,plan.payload)
    if(!current())return
    batchIds.value=[]
    batchProgress.value=`Attached ${result.attached_count} questions successfully.`
    batchStart.value=result.next_order
    assessmentAudit.value=null;showAuthoringLayout.value=false
    toast.success(batchProgress.value)
  }catch(e){batchProgress.value=e.message;toast.error(e.message)}finally{batchBusy.value=false}
}

const filteredQuestions = computed(() => {
  const query = questionSearch.value.trim().toLowerCase()
  return questions.value.filter(q => {
    const matchesText = !query || String(q.question_text || '').toLowerCase().includes(query) || String(q.question_id || '').includes(query)
    const matchesType = questionTypeFilter.value === 'ALL' || q.question_type === questionTypeFilter.value
    const matchesTopic = topicFilter.value === 'ALL' || (topicFilter.value === '__untagged' ? !q.topic_tag : String(q.topic_tag) === topicFilter.value)
    return matchesText && matchesType && matchesTopic && (!reviewOnly.value || reviewQuestion(q).length>0)
  })
})
const questionTypeCounts = computed(() => QUESTION_TYPES.reduce((counts, type) => { counts[type] = questions.value.filter(q => q.question_type === type).length; return counts }, {}))
function exportBankInventory(){
  // No correct options, hidden tests or grading rules are included in the inventory.
  const header=['Question ID','Question type','Topic','Option count','Question text']
  const csv='\ufeff'+[header.map(csvCell).join(','),...filteredQuestions.value.map(q=>[q.question_id,q.question_type,q.topic_tag||'',q.option_count||0,q.question_text||''].map(csvCell).join(','))].join('\r\n')+'\r\n'
  const url=URL.createObjectURL(new Blob([csv],{type:'text/csv;charset=utf-8'}))
  const link=document.createElement('a');link.href=url;link.download='edusphere_question_inventory.csv';document.body.appendChild(link);link.click();link.remove();URL.revokeObjectURL(url)
  toast.success('Filtered question inventory exported without answer keys.')
}


function rows(data){return Array.isArray(data)?data:(data?.results||data?.items||[])}
async function loadQuizChoices() {
  const ticket=++quizChoicesGeneration,epoch=getAuthEpoch(),current=()=>ticket===quizChoicesGeneration&&epoch===getAuthEpoch()
  const offeringRows = role.value === 'INSTRUCTOR' ? rows(await api.academics.instructorOfferings()) : rows(await api.academics.offerings(1,200))
  if(!current())return
  availableOfferings.value=offeringRows
  const discovered = []
  const quizResults = await Promise.allSettled(offeringRows.map(async (o) =>
    ({offering:o, list:rows(await api.quizzes.listOffering(o.offering_id))})))
  for(const result of quizResults){
    if(result.status!=='fulfilled')continue
    const {offering,list}=result.value
    for(const q of list)discovered.push({...q,course_code:offering.course_code,section_code:offering.section_code})
  }
  if(current())quizzes.value=discovered
}
async function load() {
  const epoch=getAuthEpoch();loading.value=true;error.value=''
  try { await Promise.all([refreshBank(),loadQuizChoices()]) }
  catch(e){if(epoch===getAuthEpoch())error.value=e.message}
  finally{if(epoch===getAuthEpoch())loading.value=false}
}
async function showQuestion(id){clearQuestionDetail();const ticket=detailGeneration,epoch=getAuthEpoch();const current=()=>ticket===detailGeneration&&epoch===getAuthEpoch();try{const result=await api.quizzes.question(id);if(!current())return;detail.value=result;
  topicDraft.value=detail.value.question?.topic_tag||''
  variantPreview.value=null;choicePreviews.value=null;history.value=null;readiness.value=null
  variantEnabled.value=detail.value.question?.question_type==='NUMERICAL'&&!!detail.value.variant_config
  choiceEnabled.value=['MCQ_SINGLE','MCQ_MULTI','TRUE_FALSE'].includes(detail.value.question?.question_type)&&!!detail.value.variant_config
  if(variantEnabled.value)Object.assign(variantDraft,detail.value.variant_config)
  if(choiceEnabled.value)Object.assign(choiceDraft,detail.value.variant_config)
  reference.result=null;reference.code='';reference.filesText='{}';caseJson.value='';caseImportError.value='';attachForm.question_id=id;if(detail.value?.question?.question_type==='CODING'){const c=detail.value.coding_config;codingMode.value=c?.assessment_mode||'console';signatureName.value=c?.function_signature?.name||'solve';signatureParams.value=c?.function_signature?.parameters?.join(', ')??'x';codingForm.languages=c?.languages?.slice()||['python','c','cpp'];codingForm.tests=c?.tests?.map(t=>({...t}))||[{input:'',expected_output:'',weight:1,hidden:true}];reference.language=c?.languages?.[0]||'python'}}catch(e){if(current())toast.error(e.message)}}
async function createQuestion(){
  if(pending.create)return
  let payload={...createForm}
  if(['MCQ_SINGLE','MCQ_MULTI'].includes(createForm.question_type)){
    const options=quickOptions.value.map((option,i)=>({text:option.text.trim(),
      correct:createForm.question_type==='MCQ_SINGLE'?i===Number(quickSingleCorrect.value):!!option.correct}))
    if(options.some(o=>!o.text)||new Set(options.map(o=>o.text.toLowerCase())).size!==options.length){toast.error('Enter unique text for every answer choice.');return}
    if(createForm.question_type==='MCQ_MULTI'&&!options.some(o=>o.correct)){toast.error('Mark at least one correct choice.');return}
    payload.options=options
  }
  if(createForm.question_type==='CODING'){
    if(!quickCoding.languages.length){toast.error('Select at least one programming language.');return}
    if(quickCoding.tests.some(t=>typeof t.expected_output!=='string'||!Number.isInteger(Number(t.weight))||Number(t.weight)<1||Number(t.weight)>100)){
      toast.error('Each test needs a valid positive weight. Blank expected output means the program should print nothing.');return
    }
    payload.coding_config={languages:[...quickCoding.languages],tests:quickCoding.tests.map(t=>({...t,weight:Number(t.weight)}))}
  }
  pending.create=true
  try{
    const created=await api.quizzes.createQuestion(payload)
    toast.success(`Question ${created.question_id} created with its ${payload.options?.length||quickCoding.tests.length} answer/test settings.`)
    createForm.question_text='';createForm.true_false_correct='YES'
    quickOptions.value=[0,1,2,3].map(()=>({text:'',correct:false}));quickSingleCorrect.value=0
    questions.value=rows(await api.quizzes.questions(selectedBankQuery()))
    await showQuestion(created.question_id)
  }catch(e){toast.error(e.message)}finally{pending.create=false}
}
const duplicateText=ref(''),duplicateOpen=ref(false)
watch(()=>detail.value?.question?.question_id,()=>{duplicateOpen.value=false;duplicateText.value=''})
function openDuplicate(){duplicateText.value=detail.value?.question?.question_text||'';duplicateOpen.value=true}
async function duplicateStatic(){
  if(!detail.value?.question||pending.clone||!duplicateText.value.trim())return
  const source=detail.value.question.question_id,epoch=getAuthEpoch(),ticket=bankGeneration
  if(!window.confirm('Create an independent question with copied grading settings? Review all answers before attaching.'))return
  pending.clone=true
  try{
    const result=await api.quizzes.duplicateStaticQuestion(source,duplicateText.value)
    if(epoch!==getAuthEpoch()||ticket!==bankGeneration||source!==detail.value?.question?.question_id)return
    duplicateOpen.value=false;toast.success(`Created question #${result.question_id}. Review the copied answer configuration.`)
    bankScope.value='teacher';bankScopeValue.value='';const reload=refreshBank(),nextTicket=bankGeneration;await reload
    if(epoch===getAuthEpoch()&&bankGeneration===nextTicket&&bankScope.value==='teacher'&&!detail.value)await showQuestion(result.question_id)
  }catch(e){if(epoch===getAuthEpoch())toast.error(e.message)}finally{pending.clone=false}
}
async function cloneCoding() {
  if(detail.value?.question?.question_type!=='CODING'||pending.clone)return
  pending.clone=true
  try {
    const saved=await api.quizzes.cloneCodingQuestion(detail.value.question.question_id)
    questions.value=rows(await api.quizzes.questions(selectedBankQuery()))
    await showQuestion(saved.question_id)
    toast.success('Created a new editable copy of the coding problem.')
  } catch(e){toast.error(e.message)}finally{pending.clone=false}
}
async function createOption(){if(!detail.value?.question?.question_id)return;pending.option=true;try{await api.quizzes.createOption({question_id:Number(detail.value.question.question_id),option_text:optionForm.option_text,is_correct:optionForm.is_correct,option_order:Number(optionForm.option_order),match_side:optionForm.match_side,match_key:optionForm.match_key});toast.success('Option created.');await showQuestion(detail.value.question.question_id);optionForm.option_text='';optionForm.option_order++}catch(e){toast.error(e.message)}finally{pending.option=false}}
async function saveNumeric(){try{await api.quizzes.numericRule({question_id:Number(detail.value.question.question_id),expected_value:Number(numericForm.expected_value),tolerance:Number(numericForm.tolerance)});toast.success('Numeric rule saved.');await showQuestion(detail.value.question.question_id)}catch(e){toast.error(e.message)}}
async function addKeyword(){try{await api.quizzes.addKeyword({question_id:Number(detail.value.question.question_id),keyword_order:Number(keywordForm.keyword_order),keyword_text:keywordForm.keyword_text});toast.success('Keyword added.');keywordForm.keyword_text='';keywordForm.keyword_order++;await showQuestion(detail.value.question.question_id)}catch(e){toast.error(e.message)}}
function askAttach(){if(!attachForm.question_id||!attachForm.quiz_id){toast.error('Select a question and quiz first.');return}confirmAttach.value=true}
async function attachQuestion(){confirmAttach.value=false;pending.attach=true;try{await api.quizzes.addQuestion({quiz_id:Number(attachForm.quiz_id),question_id:Number(attachForm.question_id),question_order:Number(attachForm.question_order),question_marks:Number(attachForm.question_marks)});toast.success('Question attached to quiz.')}catch(e){toast.error(e.message)}finally{pending.attach=false}}
const selectedQuestion = computed(()=>questions.value.find(q=>String(q.question_id)===String(attachForm.question_id)))
const selectedQuiz = computed(()=>quizzes.value.find(q=>String(q.quiz_id)===String(attachForm.quiz_id)))
const questionStats=ref(null),statsBusy=ref(false),statsError=ref('')
async function inspectQuestionStats(quality=false){
 const id=Number(attachForm.quiz_id),epoch=getAuthEpoch(),ticket=assessmentGeneration
 if(!id||statsBusy.value)return
 statsBusy.value=true;statsError.value='';questionStats.value=null
 const current=()=>epoch===getAuthEpoch()&&ticket===assessmentGeneration&&id===Number(attachForm.quiz_id)
 try{const r=await (quality?api.quizzes.itemQuality(id):api.quizzes.questionStatistics(id));if(current())questionStats.value=r}catch(e){if(current())statsError.value=e.message||'Statistics unavailable.'}finally{if(current())statsBusy.value=false}
}
const assessmentAudit=ref(null), assessmentAuditBusy=ref(false), assessmentAuditError=ref('')
// Phase37: instructor-only explicit two-step official pool activation.
const officialDraw=ref(5),officialPreview=ref(null),officialBusy=ref(false),officialMessage=ref('')
const officialReviewed=ref(false)
const isOfficialQuiz=computed(()=>selectedQuiz.value?.component_id!==null && selectedQuiz.value?.component_id!==undefined)
async function inspectOfficialPool(){
 if(!selectedQuiz.value||!isOfficialQuiz.value||officialBusy.value)return
 const id=Number(selectedQuiz.value.quiz_id),draw=Number(officialDraw.value),epoch=getAuthEpoch(),ticket=++officialGeneration
 const current=()=>ticket===officialGeneration&&epoch===getAuthEpoch()&&Number(selectedQuiz.value?.quiz_id)===id&&Number(officialDraw.value)===draw
 officialBusy.value=true;officialPreview.value=null;officialMessage.value='';officialReviewed.value=false
 try{
  const result=await api.quizzes.officialPool(id,{question_draw_count:draw,dry_run:true})
  if(current()&&Number(result?.quiz_id)===id)officialPreview.value=result
 }catch(e){if(current())officialMessage.value=e.message||'Could not check the official pool.'}
 finally{if(ticket===officialGeneration)officialBusy.value=false}
}
async function activateOfficialPool(){
 if(!officialPreview.value?.eligible||!officialReviewed.value||officialBusy.value)return
 if(Number(officialPreview.value.quiz_id)!==Number(selectedQuiz.value?.quiz_id)||Number(officialPreview.value.draw_count)!==Number(officialDraw.value)){
  officialMessage.value='Quiz or draw count changed; preview again.';officialPreview.value=null;return
 }
 if(!window.confirm(`Enable official randomized forms with ${officialDraw.value} questions for ${selectedQuiz.value.quiz_title}? Question selections will be frozen per student attempt. This action does not publish grades.`))return
 officialBusy.value=true;officialMessage.value=''
 try{
  const result=await api.quizzes.officialPool(Number(selectedQuiz.value.quiz_id),{
   question_draw_count:Number(officialDraw.value),dry_run:false,acknowledge:true})
  officialMessage.value=result.status==='ACTIVE'?'Official per-attempt subset mode enabled. Existing assessment visibility rules still apply.':'Settings saved.'
  officialPreview.value=null;officialReviewed.value=false
  await loadQuizChoices()
 }catch(e){officialMessage.value=e.message||'Official pool activation failed.'}
 finally{officialBusy.value=false}
}
async function disableOfficialPool(){
 if(!selectedQuiz.value||!isOfficialQuiz.value||officialBusy.value)return
 if(!window.confirm('Disable official question subset mode? This is blocked once any attempt exists.'))return
 officialBusy.value=true;officialMessage.value=''
 try{
  const result=await api.quizzes.officialPool(Number(selectedQuiz.value.quiz_id),{
    question_draw_count:null,dry_run:false,acknowledge:true})
  officialMessage.value=result.status==='DISABLED'?'Official pool disabled; all linked questions will be used.':'Settings updated.'
  officialPreview.value=null;officialReviewed.value=false;await loadQuizChoices()
 }catch(e){officialMessage.value=e.message||'Could not disable official subsets.'}
 finally{officialBusy.value=false}
}

const publicationChecklist=['Confirm question wording and diagrams are readable','Review answer keys and hidden coding tests','Verify assessment duration and submission policy','Verify accommodations and release visibility']
const publicationChecked=ref([])
function copyPublicationSummary(){
 if(!assessmentAudit.value)return
 const a=assessmentAudit.value
 const report=['EduSphere instructor pre-publication checklist',`Questions: ${a.question_count}`,`Marks total: ${a.total_marks ?? 'Invalid or unavailable'}`,`Basic issues: ${a.issues?.length||0}`,...publicationChecklist.map((item,i)=>`${publicationChecked.value.includes(i)?'Reviewed':'Not reviewed'}: ${item}`), 'Advisory only; no grade changes, question keys or student records included.'].join('\n')
 navigator.clipboard?.writeText(report).then(()=>toast.success('Aggregate checklist copied.'),()=>toast.error('Clipboard permission was denied.'))
}

async function inspectAssessment(){
  if(!attachForm.quiz_id||assessmentAuditBusy.value)return
  const id=Number(attachForm.quiz_id),ticket=++assessmentGeneration,epoch=getAuthEpoch()
  const current=()=>ticket===assessmentGeneration&&epoch===getAuthEpoch()&&Number(attachForm.quiz_id)===id
  publicationChecked.value=[]
  assessmentAuditBusy.value=true;assessmentAudit.value=null;assessmentAuditError.value=''
  try{const result=await api.quizzes.assessmentReadiness(id);if(current()&&Number(result?.quiz_id)===id)assessmentAudit.value=result}
  catch(e){if(current())assessmentAuditError.value=e.message||'Could not inspect this quiz.'}
  finally{if(ticket===assessmentGeneration)assessmentAuditBusy.value=false}
}


watch(()=>attachForm.quiz_id,()=>{showAuthoringLayout.value=false;assessmentGeneration++;questionStats.value=null;statsBusy.value=false;statsError.value='';assessmentAudit.value=null;assessmentAuditError.value='';assessmentAuditBusy.value=false;publicationChecked.value=[];officialPreview.value=null;officialReviewed.value=false},{flush:'sync'})
watch(()=>[auth.state.user?.username,auth.state.user?.role],()=>{clearImport();lastImported.value=[];bankGeneration++;quizChoicesGeneration++;assessmentGeneration++;questionStats.value=null;statsBusy.value=false;statsError.value='';officialGeneration++;clearQuestionDetail();questions.value=[];quizzes.value=[];availableOfferings.value=[];batchIds.value=[];bulkTagIds.value=[];bulkTagPreview.value=null;loading.value=false;bankBusy.value=false;attachForm.quiz_id='';assessmentAudit.value=null;assessmentAuditBusy.value=false;officialPreview.value=null;officialReviewed.value=false;officialBusy.value=false})
onUnmounted(()=>{importGeneration++;bankGeneration++;detailGeneration++;readinessGeneration++;quizChoicesGeneration++;assessmentGeneration++;officialGeneration++})
onMounted(() => {
  void load()
  api.quizzes.languages().then(rows => {
    if (Array.isArray(rows) && rows.length) codingLanguages.value=rows.map(lang => ({value:lang.code,label:lang.label}))
  }).catch(() => {})
})
</script>

<template>
  <AppShell>
    <template #title>Question Bank</template>
    <div class="page-heading"><div><div class="eyebrow">Quiz authoring</div><h1>Reusable question bank</h1><p>Create questions and options, then attach them to a named quiz without typing database IDs.</p></div></div>
    <div v-if="error" class="notice notice-error">{{error}}</div>
    <LoadingState v-else-if="loading" message="Loading question bank and available quizzes…" />
    <template v-else>
      <nav class="bank-shortcuts" aria-label="Question bank sections">
        <a href="#bank-create">Create question</a><a href="#bank-attach">Attach to quiz</a><a href="#bank-import">Bulk import</a><a href="#bank-library">Browse questions</a>
        <span>{{questions.length}} questions in current bank</span>
      </nav>
      <div class="grid grid-2 question-authoring-grid">
        <SectionCard id="bank-create" title="Create question" subtitle="MCQs and coding problems can now be saved in one step with their answers or test cases.">
          <div class="bank-template-picker" aria-label="Question starter templates">
            <span>Start with</span><button v-for="starter in authorTemplates" :key="starter.id" type="button" class="btn btn-soft btn-sm" @click="useAuthorTemplate(starter.id)">{{starter.label}}</button>
          </div>
          <form class="form-grid" @submit.prevent="createQuestion">
            <div class="field full"><label>Question or coding problem statement</label><div class="p24-author-toolbar" aria-label="Insert structured text"><button v-for="item in authorSnippets" :key="item.key" class="btn btn-soft btn-sm" type="button" @click="insertQuestionText(item.key)">+ {{item.label}}</button></div><textarea v-model="createForm.question_text" class="textarea" rows="6" required maxlength="4000" placeholder="Write what students should solve…" /><div v-if="questionPreview.length" class="p24-document-preview" aria-label="Question preview"><strong>Reading preview (plain text, no HTML)</strong><template v-for="(block,i) in questionPreview" :key="i"><h4 v-if="block.type==='heading'">{{block.text}}</h4><pre v-else-if="block.type==='code'">{{block.text}}</pre><div v-else-if="block.type==='bullet'">• {{block.text}}</div><p v-else>{{block.text}}</p></template></div></div>
            <div class="field"><label>Question type</label><select v-model="createForm.question_type" class="select"><option v-for="x in QUESTION_TYPES" :key="x" :value="x">{{displayLabel(x)}}</option></select></div>
            <div v-if="createForm.question_type==='TRUE_FALSE'" class="field"><label>Correct answer</label><select v-model="createForm.true_false_correct" class="select"><option value="YES">Yes</option><option value="NO">No</option></select></div>
            <template v-if="['MCQ_SINGLE','MCQ_MULTI'].includes(createForm.question_type)">
              <div class="field full"><strong>Answer choices</strong><p class="help">{{createForm.question_type==='MCQ_SINGLE'?'Choose one correct answer.':'Tick every correct answer.'}} All choices are created with the question atomically.</p></div>
              <div v-for="(opt,i) in quickOptions" :key="i" class="field full" style="display:flex;align-items:center;gap:10px">
                <input v-if="createForm.question_type==='MCQ_SINGLE'" type="radio" v-model="quickSingleCorrect" :value="i" name="quick-mcq-answer" :aria-label="`Mark choice ${i+1} correct`"/>
                <input v-else type="checkbox" v-model="opt.correct" :aria-label="`Mark choice ${i+1} correct`"/>
                <input v-model="opt.text" class="input" :placeholder="`Choice ${i+1}`" maxlength="1000" required/>
                <button v-if="quickOptions.length>2" type="button" class="btn btn-soft btn-sm" @click="removeQuickOption(i)" :aria-label="`Remove choice ${i+1}`">Remove</button>
              </div>
              <div class="field full"><button class="btn btn-secondary" type="button" :disabled="quickOptions.length>=12" @click="addQuickOption">Add answer choice ({{quickOptions.length}}/12)</button></div>
            </template>
            <template v-if="createForm.question_type==='CODING'">
              <div class="field full"><strong>Coding setup</strong><p class="help">Choose languages, then add input and expected-output examples. Hidden cases are available to graders only. Reference code can be tested from the question details after saving.</p></div>
              <div class="field full"><label>Allowed programming languages</label><div class="toolbar" style="flex-wrap:wrap;gap:10px"><label v-for="language in quickCodingLanguageChoices" :key="language"><input type="checkbox" v-model="quickCoding.languages" :value="language"/> {{language}}</label></div></div>
              <div v-for="(t,i) in quickCoding.tests" :key="i" class="field full" style="padding:10px;border:1px solid var(--border-color,#cbd5e1);border-radius:8px">
                <strong>Test case {{i+1}}</strong>
                <div class="form-grid form-grid-3">
                  <div class="field"><label>Standard input</label><textarea class="textarea" v-model="t.input" rows="2" placeholder="Optional stdin"/></div>
                  <div class="field"><label>Expected output (blank = no output)</label><textarea class="textarea" v-model="t.expected_output" rows="2"/><CodingComparisonFields :test="t"/><label>Other accepted outputs (one per line)</label><textarea class="textarea" :value="(t.accepted_outputs||[]).join('\n')" @change="t.accepted_outputs=$event.target.value.split('\n').filter(x=>x.length)" rows="2"/></div>
                  <div class="field"><label>Weight</label><input class="input" v-model.number="t.weight" type="number" min="1" max="100" step="1" required/><small>{{weightShare(quickCoding.tests,t.weight)}}% of suggested marks</small><label><input type="checkbox" v-model="t.hidden"/> Hidden from students</label></div>
                </div>
                <button v-if="quickCoding.tests.length>1" class="btn btn-soft btn-sm" type="button" @click="removeQuickCodingTest(i)">Remove test</button>
              </div>
              <div class="field full"><button class="btn btn-secondary" type="button" :disabled="quickCoding.tests.length>=20" @click="addQuickCodingTest">Add test case ({{quickCoding.tests.length}}/20)</button></div>
            </template>
            <div v-if="createForm.question_type==='FILL_BLANK'" class="field full"><span class="help">Use visible blanks (for example, The ___ is the primary key), then open details to configure expected answers.</span></div>
            <div class="field full bank-author-preview" aria-label="Instructor-only question preview">
              <strong>Live preview · instructor only</strong>
              <p>{{createForm.question_text.trim()||'Question statement will appear here.'}}</p>
              <template v-if="['MCQ_SINGLE','MCQ_MULTI'].includes(createForm.question_type)">
                <ol><li v-for="(opt,i) in quickOptions" :key="i">{{opt.text.trim()||`Choice ${i+1}`}} <span v-if="createForm.question_type==='MCQ_SINGLE'?Number(quickSingleCorrect)===i:opt.correct" class="bank-correct-label">✓ correct</span></li></ol>
                <small>{{quickCorrectCount}} correct {{quickCorrectCount===1?'option':'options'}} marked. Correct labels are not part of the student quiz response.</small>
              </template>
              <template v-else-if="createForm.question_type==='CODING'"><p>{{quickCoding.languages.length}} language(s), {{quickCoding.tests.length}} test(s), {{quickCoding.tests.filter(t=>t.hidden).length}} hidden. Hidden expected outputs are never published to student APIs. Test weights determine suggested marks; instructors can adjust the final grade.</p><ul v-if="codingSampleWarnings.length" class="bank-draft-warnings"><li v-for="warning in codingSampleWarnings" :key="warning">{{warning}}</li></ul><p v-else class="help">Test cases have distinct input and at least one public example.</p></template>
              <template v-else><small>Additional answer/grading rules can be configured from Question details after creation.</small></template>
              <ul v-if="composerProblems.length" class="bank-draft-warnings"><li v-for="message in composerProblems" :key="message">{{message}}</li></ul>
              <div v-else class="help">Ready to submit for server validation.</div>
            </div>
            <div class="field full"><button class="btn btn-primary" type="submit" :disabled="pending.create||composerProblems.length>0">{{pending.create?'Saving…':'Create '+displayLabel(createForm.question_type)}}</button></div>
          </form>
        </SectionCard>
        <SectionCard id="bank-attach" title="Attach question to quiz"><p class="help">You can append new questions after earlier attempts are submitted and graded. Existing answers remain locked; complete pending attempts first.</p>
          <form class="form-grid" @submit.prevent="askAttach">
            <div class="field full"><label>Quiz</label><select v-model="attachForm.quiz_id" :disabled="officialBusy||batchBusy||pending.attach" @change="assessmentAudit=null;publicationChecked=[];officialPreview=null;officialMessage='';officialReviewed=false" class="select" required><option value="" disabled>Select quiz</option><option v-for="q in quizzes" :key="q.quiz_id" :value="q.quiz_id">{{q.course_code}} · {{q.quiz_title}} · Section {{q.section_code}}</option></select></div>
            <div class="field full"><label>Find question</label><input v-model="attachSearch" class="input" placeholder="Search question text or ID…"/></div><div class="field full"><label>Question</label><select v-model="attachForm.question_id" class="select" required><option value="" disabled>Select question</option><option v-for="q in attachCandidates" :key="q.question_id" :value="q.question_id">{{q.question_text}}</option></select></div>
            <div class="field"><label>Question order</label><input v-model="attachForm.question_order" type="number" min="1" class="input" required /></div><div class="field"><label>Marks</label><input v-model="attachForm.question_marks" type="number" min="0.1" step="0.1" class="input" required /></div>
            <div class="field full"><button class="btn btn-primary" type="submit" :disabled="pending.attach||!quizzes.length">{{pending.attach?'Attaching…':'Attach to quiz'}}</button></div>
            <div class="field full"><button type="button" class="btn btn-soft" :disabled="!attachForm.quiz_id||assessmentAuditBusy" @click="inspectAssessment">{{assessmentAuditBusy?'Inspecting…':'Check assessment readiness'}}</button><p class="help">This is an advisory review. Official subset selection is configured separately below.</p><button type="button" class="btn btn-soft" :disabled="!attachForm.quiz_id||statsBusy" @click="inspectQuestionStats(false)">Released question statistics</button><button type="button" class="btn btn-soft" :disabled="!attachForm.quiz_id||statsBusy" @click="inspectQuestionStats(true)">Fixed-form item reliability</button><p v-if="statsError" role="alert">{{statsError}}</p><div v-if="questionStats" class="notice notice-info"><p>{{questionStats.basis||questionStats.note}}</p><p v-if="questionStats.minimum_learners">Complete learners: {{questionStats.complete_learners}} · Excluded: {{questionStats.excluded_learners}} · Alpha: {{questionStats.alpha??'Unavailable'}}</p><div style="max-height:240px;overflow:auto" tabindex="0" aria-label="Question statistics"><table class="table"><thead><tr><th>Question</th><th>Samples</th><th>Mean %</th><th v-if="questionStats.minimum_learners">Item-rest correlation</th></tr></thead><tbody><tr v-for="r in questionStats.items" :key="r.question_id"><td>{{r.question_order}}</td><td>{{r.sample_count??questionStats.complete_learners}}</td><td>{{r.mean_percent??'Unavailable'}}</td><td v-if="questionStats.minimum_learners">{{r.item_rest_correlation??'Unavailable'}}</td></tr></tbody></table></div></div></div>
            <div v-if="isOfficialQuiz" class="field full" style="padding:15px;border:1px solid var(--border-color,#cbd5e1);border-radius:12px" aria-label="Official randomized assessment forms">
              <strong>Official randomized forms · instructor review required</strong>
              <p class="help">Equal-mark single-choice, multiple-choice and true/false questions are supported. Each attempt receives the same number of questions of each type. Disable the subset before changing its membership. The drawn score must exactly match the assessment component maximum. Existing student attempts and grade records are never rewritten. Manual difficulty-equivalence review is still required.</p>
              <label for="official-draw-count">Questions per student attempt</label>
              <input id="official-draw-count" v-model.number="officialDraw" class="input" type="number" min="1" max="500" step="1" style="max-width:130px" @input="officialPreview=null;officialReviewed=false"/>
              <div style="display:flex;flex-wrap:wrap;gap:9px;margin-top:10px">
                <button type="button" class="btn btn-secondary" :disabled="officialBusy||!attachForm.quiz_id" @click="inspectOfficialPool">{{officialBusy?'Checking…':'Preview official form settings'}}</button>
                <button type="button" class="btn btn-primary" :disabled="officialBusy||!officialPreview?.eligible||!officialReviewed" @click="activateOfficialPool">Activate official subset</button>
                <button type="button" class="btn btn-soft" :disabled="officialBusy||!attachForm.quiz_id" @click="disableOfficialPool">Disable subset</button>
              </div>
              <div v-if="officialPreview" class="notice" :class="officialPreview.eligible?'notice-info':'notice-warning'" role="status" style="margin-top:10px">
                <strong>{{officialPreview.eligible?'Structurally eligible':'Not ready'}}:</strong> {{officialPreview.pool_size}} pooled questions, {{officialPreview.draw_count}} per attempt, official component maximum {{officialPreview.component_max_marks}}.
                <p v-if="officialPreview.eligible">Questions per type: <span v-for="(count,kind) in officialPreview.type_draw_counts" :key="kind">{{kind.replaceAll('_',' ')}}: {{count}} · </span></p>
                <ul v-if="officialPreview.issues.length"><li v-for="(issue,i) in officialPreview.issues" :key="i">{{issue}}</li></ul>
                <label v-if="officialPreview.eligible" style="display:block;margin-top:8px"><input v-model="officialReviewed" type="checkbox"/> I reviewed the question difficulty, fairness, and permitted accommodations for this form.</label>
              </div>
              <p v-if="officialMessage" class="help" role="status">{{officialMessage}}</p>
            </div>
            <p v-if="assessmentAuditError" class="notice notice-error full" role="alert">{{assessmentAuditError}}</p>
            <div v-if="assessmentAudit" class="notice notice-info full" role="status"><strong>{{assessmentAudit.question_count}} attached questions.</strong> <strong>Total configured pool marks: {{assessmentAudit.total_marks??'Not valid'}}. Possible form marks: {{assessmentAudit.form_min_marks??'Unavailable'}} – {{assessmentAudit.form_max_marks??'Unavailable'}}.</strong> Types: {{assessmentAudit.question_types.join(', ')||'none'}}. Equal marks: {{assessmentAudit.equal_question_marks?'Yes':'No'}}. <p>{{assessmentAudit.note}}</p><ul v-if="assessmentAudit.issues.length"><li v-for="(issue,i) in assessmentAudit.issues" :key="i">{{issue}}</li></ul><p v-else>Basic structural checks passed; instructor review is still required.</p><fieldset aria-label="Manual publication checklist"><legend>Instructor review before publication</legend><label v-for="(item,i) in publicationChecklist" :key="item" style="display:block;margin:8px 0"><input type="checkbox" :value="i" v-model="publicationChecked"/> {{item}}</label></fieldset><button type="button" class="btn btn-soft btn-sm" @click="copyPublicationSummary">Copy aggregate checklist</button></div>
          </form>
        </SectionCard>
      </div>
      <SectionCard id="bank-import" title="Bulk question import" subtitle="Add up to 50 questions of any supported static type together. Preview and repair rows before saving.">
        <div class="form-grid">
          <div class="field full"><label for="question-import-file">Question file (.csv or .json)</label><input id="question-import-file" class="input" type="file" accept=".csv,.json,text/csv,application/json" :disabled="importBusy" @change="chooseImport"/><p class="help">CSV accepts reordered headers, optional topics, 2–12 choices and multiple answers such as A;C. Use TRUE or FALSE for rows without options. JSON supports all ten static question types, including coding, numerical, ordering and matching.</p></div>
          <div class="field full"><label for="paste-question-import">Or paste CSV / JSON</label><select v-model="pasteFormat" class="select" :disabled="importBusy"><option value="csv">CSV</option><option value="json">JSON</option></select><textarea id="paste-question-import" v-model="pasteImport" class="textarea" rows="4" :disabled="importBusy" placeholder="Paste questions here"/><button type="button" class="btn btn-secondary" :disabled="importBusy||!pasteImport.trim()" @click="loadPastedImport">Load and preview pasted questions</button></div>
          <div class="field full" style="display:flex;gap:10px;flex-wrap:wrap"><button type="button" class="btn btn-secondary" @click="downloadCsvTemplate">Download MCQ CSV template</button><button type="button" class="btn btn-secondary" @click="downloadImportExample">Download JSON example</button><button type="button" class="btn btn-secondary" :disabled="!bulkTagIds.length||exportBusy" @click="exportSelectedQuestions">Export selected bank questions (private)</button><button type="button" class="btn btn-secondary" :disabled="!importBatch||importBusy" @click="previewImport">Validate / preview</button><button type="button" class="btn btn-primary" :disabled="!importPreview||importBusy||editingImportRow!==null||!!importPreview.errors?.length||(!keepDuplicates&&!!importPreview.duplicates?.length)" @click="commitImport">{{importBusy?'Working…':'Create '+(importPreview?.count||0)+' questions'}}</button><button type="button" class="btn btn-soft" :disabled="importBusy||!importBatch" @click="clearImport">Clear batch</button></div>
        </div>
        <div v-if="lastImported.length" class="notice notice-info">Last import: {{lastImported.length}} questions. <button class="btn btn-secondary" type="button" :disabled="removeBusy||importBusy" @click="removeSavedQuestions(lastImported)">Remove last import</button></div>
        <p v-if="importError" role="alert" class="notice notice-error">{{importError}}</p>
        <div v-if="importPreview" class="notice notice-info" role="status"><strong>{{importPreview.count}} validated questions.</strong> {{JSON.stringify(importPreview.types)}}. None has been saved yet. Remove unwanted or invalid rows below, then import the remaining valid rows together.</div>
        <div v-if="importPreview?.errors?.length" class="notice notice-error" role="alert"><strong>{{importPreview.errors.length}} rows need attention.</strong><ul><li v-for="item in importPreview.errors" :key="item.row">Row {{item.row}}: {{item.message}} <button type="button" class="btn btn-soft btn-sm" :disabled="importBusy" @click="removeImportRows([item.row])">Remove row</button></li></ul><button type="button" class="btn btn-secondary" :disabled="importBusy" @click="removeImportRows(importPreview.errors.map(e=>e.row))">Remove all invalid rows</button></div>
        <div v-if="importPreview?.duplicates?.length" class="notice notice-warning" role="status"><strong>{{importPreview.duplicates.length}} possible existing-bank duplicates.</strong> <button type="button" class="btn btn-secondary" :disabled="importBusy" @click="removeImportRows(importPreview.duplicates.map(d=>d.row))">Skip duplicates</button> <label><input type="checkbox" v-model="keepDuplicates" :disabled="importBusy"/> Keep independent copies</label></div>
        <div v-if="importBatch" class="toolbar"><button type="button" class="btn btn-secondary" :disabled="importBusy" @click="downloadStagedBatch">Download staged batch (includes answers)</button></div><ol v-if="importBatch" style="max-height:280px;overflow-y:auto;padding-left:24px"><li v-for="(item,i) in importBatch.questions" :key="i" style="margin-bottom:8px">{{item?.question_type||'MCQ_SINGLE'}} · {{String(item?.question_text||'(Missing question text)').slice(0,180)}} <button type="button" class="btn btn-soft btn-sm" :disabled="importBusy" @click="removeImportRows([i+1])">Remove</button> <button type="button" class="btn btn-secondary btn-sm" :disabled="importBusy" @click="editImportRow(i)">Edit row</button></li></ol>
        <div v-if="editingImportRow!==null" class="field full"><label>Repair row {{editingImportRow+1}}</label><StagedQuestionEditor :key="editingImportRow" :row="importBatch.questions[editingImportRow]" @save="saveImportEdit" @cancel="cancelImportEdit"/></div>
      </SectionCard>
      <SectionCard id="bank-library" title="Question bank" subtitle="Search reusable questions, filter by type, and open a question to manage its answer settings.">
        <div class="question-bank-tools">
          <div class="field question-filter-field"><label>Bank view</label><select class="select" v-model="bankScope" @change="changeScope"><option value="teacher">My teacher bank</option><option value="class">By class (attached questions)</option><option value="course">By course (attached questions)</option></select></div>
          <div v-if="bankScope==='class'" class="field question-filter-field"><label>Class</label><select class="select" v-model="bankScopeValue" @change="refreshBank"><option value="">Choose class</option><option v-for="o in availableOfferings" :key="o.offering_id" :value="o.offering_id">{{o.course_code}} · {{o.section_code}} (#{{o.offering_id}})</option></select></div>
          <div v-if="bankScope==='course'" class="field question-filter-field"><label>Course</label><select class="select" v-model="bankScopeValue" @change="refreshBank"><option value="">Choose course</option><option v-for="c in availableCourses" :key="c" :value="c">{{c}}</option></select></div>
          <div class="field question-search-field"><label for="question-bank-search">Search questions</label><input id="question-bank-search" v-model="questionSearch" class="input" placeholder="Search question text or ID…" /></div>
          <div class="field question-filter-field"><label for="question-type-filter">Question type</label><select id="question-type-filter" v-model="questionTypeFilter" class="select"><option value="ALL">All types ({{ questions.length }})</option><option v-for="type in QUESTION_TYPES" :key="type" :value="type">{{ displayLabel(type) }} ({{ questionTypeCounts[type] || 0 }})</option></select></div>
          <div class="field question-filter-field"><label for="phase14-topic-filter">Academic topic</label><select id="phase14-topic-filter" v-model="topicFilter" class="select"><option value="ALL">All topics</option><option value="__untagged">Not tagged</option><option v-for="topic in availableTopics" :key="topic" :value="topic">{{topic}}</option></select></div>
          <div class="field question-filter-field"><label><input type="checkbox" v-model="reviewOnly"/> Needs author review</label></div>
          <div class="question-bank-count"><strong>{{ filteredQuestions.length }}</strong><span>of {{ questions.length }} questions</span></div>
        </div>
        <div class="notice notice-info" role="status"><strong>Authoring health: {{reviewSummary.total-reviewSummary.flagged}} / {{reviewSummary.total}} question(s) have no basic metadata warnings.</strong> {{reviewSummary.flagged}} need author review, including {{reviewSummary.untagged}} without a topic. This is advisory only; it does not validate correct answers, hidden tests, or exam readiness.</div>
        <p v-if="bankError" class="notice notice-error" role="alert">{{bankError}} <button type="button" class="btn btn-soft" @click="refreshBank">Retry</button></p><p v-if="bankBusy" role="status">Loading selected bank…</p>
        <p class="help" v-if="bankScope!=='teacher'">Shows questions already attached to quizzes in the selected {{bankScope}}. Unattached questions remain in the teacher bank.</p>
        <button class="btn btn-soft" type="button" :disabled="bulkTagBusy||!filteredQuestions.length" @click="selectFilteredTopics">Select filtered questions (max 50)</button>
        <button class="btn btn-secondary" type="button" style="margin-bottom:10px" @click="exportBankInventory">Export filtered inventory (CSV)</button>
        <DataTable :rows="filteredQuestions" :columns="[{key:'question_text',label:'Question'},{key:'question_type',label:'Type'},{key:'topic_tag',label:'Topic'},{key:'option_count',label:'Options'}]" :searchable="false" empty="No questions match these filters."><template #cell-question_type="{value}"><StatusBadge :value="value" /></template><template #cell-topic_tag="{value}">{{value||'Not tagged'}}</template><template #actions="{row}"><div style="display:flex;flex-wrap:wrap;gap:6px"><button class="btn btn-soft btn-sm" :class="{ 'btn-secondary': detail?.question?.question_id === row.question_id }" @click="showQuestion(row.question_id)">{{ detail?.question?.question_id === row.question_id ? 'Selected' : 'Open details' }}</button><button class="btn btn-soft btn-sm" type="button" :aria-pressed="bulkTagIds.includes(String(row.question_id))" :disabled="bulkTagBusy||(!bulkTagIds.includes(String(row.question_id))&&bulkTagIds.length>=50)" @click="toggleTopicBatch(row)">{{bulkTagIds.includes(String(row.question_id))?'Unselect':'Select'}}</button><button class="btn btn-soft btn-sm" type="button" :aria-pressed="batchIds.includes(String(row.question_id))" :disabled="batchBusy||(!batchIds.includes(String(row.question_id))&&batchIds.length>=50)" @click="toggleBatch(row)">{{batchIds.includes(String(row.question_id))?'Remove from queue':'Queue for quiz'}}</button></div></template></DataTable>
        <div class="p24-topic-card"><button class="btn btn-secondary" type="button" :disabled="removeBusy||!bulkTagIds.length||bulkTagBusy" @click="removeSavedQuestions(bulkTagIds)">Remove selected unused questions</button><strong>Bulk edit academic topics ({{bulkTagIds.length}}/50)</strong><p class="help">Select questions above. Preview validates instructor ownership, editability and attempt locks; commit rechecks and saves in one Oracle transaction. This does not change any question answers or grades.</p><div class="p24-author-toolbar"><label>New topic<input v-model="bulkTopic" class="input" maxlength="80" placeholder="e.g. Algorithms" @input="bulkTagPreview=null" /></label><button type="button" class="btn btn-secondary" :disabled="bulkTagBusy||!bulkTagIds.length" @click="bulkTag(true)">Validate selection</button><button type="button" class="btn btn-primary" :disabled="bulkTagBusy||!bulkTagPreview" @click="bulkTag(false)">Apply to selected</button><button type="button" class="btn btn-soft" @click="bulkTagIds=[];bulkTagPreview=null">Clear</button></div><p v-if="bulkTagMessage" role="status" class="help">{{bulkTagMessage}}</p></div>
        <div style="padding:16px;margin-top:12px;border:1px solid var(--border-color,#cbd5e1);border-radius:10px">
          <strong>Question attachment queue ({{batchQuestions.length}} / 50)</strong>
          <p class="help">Queue any authorized ready question type for standard quizzes. Existing randomized practice pools still require single-choice questions. Attach all selected questions in one transaction.</p>
          <p v-if="batchQuestions.length" class="help">Queued IDs: {{batchQuestions.map(q=>q.question_id).join(', ')}}</p>
          <div class="form-grid form-grid-3">
            <div class="field"><label>Starting question order</label><input v-model.number="batchStart" type="number" min="1" max="99999" step="1" class="input" :disabled="batchBusy"/></div>
            <div class="field"><label>Default marks per question</label><input v-model.number="batchMarks" type="number" min="0.01" max="1000" step="0.01" class="input" :disabled="batchBusy"/></div>
            <div class="field" style="justify-content:end"><label>Target quiz</label><strong>{{selectedQuiz?.quiz_title||'Select a quiz above'}}</strong></div>
          </div>
          <label class="field"><span><input type="checkbox" v-model="individualBatchMarks" :disabled="batchBusy"/> Set individual question marks</span></label>
          <div v-if="individualBatchMarks" class="table-wrap"><table class="data-table"><thead><tr><th>Question</th><th>Marks</th></tr></thead><tbody><tr v-for="q in batchQuestions" :key="q.question_id"><td>#{{q.question_id}} · {{q.question_text}}</td><td><input type="number" min="0.01" max="1000" step="0.01" class="input" :aria-label="`Marks for question ${q.question_id}`" :value="batchOverrides[String(q.question_id)]??batchMarks" :disabled="batchBusy" @input="batchOverrides[String(q.question_id)]=$event.target.value"/></td></tr></tbody></table></div>
          <p class="help">Batch raw maximum: {{plannedBatch?.total??'Enter valid marks'}}</p>
          <button v-if="selectedQuiz" class="btn btn-secondary" type="button" @click="showAuthoringLayout=!showAuthoringLayout">{{showAuthoringLayout?'Close':'Preview'}} attached assessment layout</button>
          <QuizAuthoringLayout v-if="showAuthoringLayout&&selectedQuiz" :key="selectedQuiz.quiz_id" :quiz-id="selectedQuiz.quiz_id"/>
          <p v-if="batchProgress" role="status" class="help">{{batchProgress}}</p>
          <div style="display:flex;gap:8px;flex-wrap:wrap"><button class="btn btn-primary" type="button" :disabled="batchBusy||!selectedQuiz||!plannedBatch" @click="attachBatch">{{batchBusy?'Processing…':'Validate and attach queued questions'}}</button><button type="button" class="btn btn-secondary" :disabled="batchBusy||!batchIds.length" @click="batchIds=[];batchProgress=''">Clear queue</button></div>
        </div>
      </SectionCard>
      <SectionCard v-if="detail" title="Question details" subtitle="Correct-answer metadata is visible only in authoring views."><div class="notice notice-info" style="margin-bottom:16px"><strong>{{detail.question?.question_text}}</strong><br/>Question type: {{ displayLabel(detail.question?.question_type) }}<p v-if="reviewQuestion(detail.question).length" class="help">Authoring suggestions: {{reviewQuestion(detail.question).join('; ')}}</p></div><DataTable v-if="detail.options?.length" :rows="detail.options||[]" :columns="[{key:'option_order',label:'Order'},{key:'option_text',label:'Option'},{key:'is_correct',label:'Correct'}]"><template #cell-is_correct="{value}"><StatusBadge :value="value" /></template></DataTable><form v-if="!['FILL_BLANK','CODING'].includes(detail.question?.question_type)" class="form-grid form-grid-3" style="margin-top:18px" @submit.prevent="createOption"><div class="field"><label>Option text</label><input v-model="optionForm.option_text" class="input" required /></div><div class="field"><label>Correct?</label><select v-model="optionForm.is_correct" class="select"><option value="Y">Yes</option><option value="N">No</option></select></div><div class="field"><label>Order</label><input v-model="optionForm.option_order" type="number" min="1" class="input" required /></div><template v-if="detail.question?.question_type==='MATCHING'"><div class="field"><label>Side</label><select v-model="optionForm.match_side" class="select"><option value="L">Left</option><option value="R">Right</option></select></div><div class="field"><label>Match key</label><input v-model="optionForm.match_key" class="input" placeholder="A, B, C…" /></div></template><div class="field full"><button class="btn btn-primary" type="submit" :disabled="pending.option">{{pending.option?'Adding…':'Add option'}}</button></div></form></SectionCard>
      <SectionCard v-if="detail" title="Question readiness check" subtitle="Author-only validation of required answer keys and grading configuration. No marks are changed." style="margin-top:18px">
        <button type="button" class="btn btn-secondary" :disabled="readinessBusy" @click="inspectReadiness">{{readinessBusy?'Checking…':'Check before attaching'}}</button>
        <div v-if="readiness" class="notice" :class="readiness.ready?'notice-success':'notice-error'" role="status">
          <strong>{{readiness.ready?'Basic question checks passed':'Question needs changes'}}</strong>
          <ul v-if="readiness.issues?.length"><li v-for="(issue,i) in readiness.issues" :key="i">{{issue}}</li></ul>
          <p class="help">{{readiness.message}}</p>
        </div>
      </SectionCard>
      <SectionCard v-if="detail" title="Academic topic tag" subtitle="Used by course topic analytics. A question can have one topic; changes are locked after attempts begin." style="margin-top:18px">
        <form class="toolbar" @submit.prevent="saveTopic"><label for="question-topic">Topic</label><input id="question-topic" v-model="topicDraft" maxlength="80" class="input" placeholder="e.g. Loops, Arrays, Probability"/><button type="submit" class="btn btn-soft">Save topic</button></form>
      </SectionCard>
      <SectionCard v-if="detail?.question && detail.question.question_type!=='CODING' && !detail.variant_config" title="Reuse static question" subtitle="Copy the answer settings and topic into an independent new question. No quiz links, grades or attempts are copied.">
        <button v-if="!duplicateOpen" class="btn btn-secondary" type="button" :disabled="pending.clone" @click="openDuplicate">Duplicate question</button>
        <form v-else class="form-grid" @submit.prevent="duplicateStatic"><label class="field">Question text for new copy<textarea v-model="duplicateText" class="input" rows="5" maxlength="11500" required :disabled="pending.clone"/></label><p class="help">Changing wording may invalidate the copied answer key. Check it before using the new question.</p><div class="toolbar"><button class="btn btn-primary" type="submit" :disabled="pending.clone||!duplicateText.trim()">Create independent copy</button><button class="btn btn-secondary" type="button" :disabled="pending.clone" @click="duplicateOpen=false">Cancel</button></div></form>
      </SectionCard>
      <div v-if="detail?.question?.question_type==='CODING'" class="toolbar" style="margin-top:1rem;margin-bottom:.6rem"><button type="button" class="btn btn-soft" :disabled="pending.clone" @click="cloneCoding">{{pending.clone?'Duplicating…':'Duplicate reusable coding problem'}}</button><span class="help">Creates an independent question and test configuration; the original stays unchanged.</span></div>
      <SectionCard v-if="detail?.question?.question_type==='CODING'" title="Coding problem version history" subtitle="Append new revisions rather than modifying a problem already used in quizzes." style="margin-top:18px">
        <div class="toolbar">
          <button type="button" class="btn btn-secondary" :disabled="versionBusy||!detail.coding_config" @click="createVersion">{{versionBusy?'Creating…':'Create next version'}}</button>
          <button type="button" class="btn btn-soft" :disabled="historyBusy" @click="loadHistory">{{historyBusy?'Loading…':'View version history'}}</button>
          <span class="help">{{detail.question?.problem_version ? `Version ${detail.question.problem_version}` : 'Original version (v1)'}}</span>
        </div>
        <div v-if="history?.versions?.length" class="metric-list" aria-label="Problem versions">
          <div v-for="item in history.versions" :key="item.question_id" class="metric-pair">
            <span>Version {{item.problem_version}} · Question #{{item.question_id}}</span>
            <button type="button" class="btn btn-soft btn-sm" @click="showQuestion(item.question_id)">Open revision</button>
          </div>
        </div>
        <p class="help">Every revision has a separate question ID. Existing quiz links, attempts, grading tests and marks are not changed.</p>
      </SectionCard>
      <SectionCard v-if="detail?.question?.question_type==='CODING'" title="Coding auto-grader" subtitle="Select languages and define input/output test cases. Hidden cases are never shown to students." style="margin-top:18px">
        <form class="form-grid" @submit.prevent="saveCoding">
          <fieldset class="field full" :disabled="codingSaving" style="border:0;padding:0;margin:0;min-width:0">
          <div class="field full"><label>Assessment mode</label><select v-model="codingMode" class="select" @change="codingMode!=='console'&&(codingForm.languages=[codingMode==='ruby_function'?'ruby':'python'])"><option value="console">Console input/output</option><option value="python_function">Python function (experimental)</option><option value="ruby_function">Ruby function (experimental)</option><option value="sqlite_select">SQLite SELECT (experimental)</option></select><p v-if="codingMode!=='console'" class="help">Requires operator activation after native acceptance. Use exact JSON input and expected results; Python is the SQL transport language. SQL must be one read-only query against the supplied fixture.</p><template v-if="['python_function','ruby_function'].includes(codingMode)"><label for="rc1e-function-name">Function name</label><input id="rc1e-function-name" v-model="signatureName" class="input" maxlength="40"/><label for="rc1e-function-parameters">Positional parameter names (comma separated)</label><input id="rc1e-function-parameters" v-model="signatureParams" class="input" maxlength="327"/><small>Case input is a JSON argument array; expected output is the JSON return value.</small><pre class="output-panel">{{structuredStarter}}</pre></template><small v-if="codingMode==='sqlite_select'">Case input: {"tables":[{"name":"items","columns":["id"],"rows":[[1]]}]}; expected output: [[1]]. Use ORDER BY for deterministic results.</small></div>
          <div class="field full"><label>Allowed languages</label><div style="display:flex;gap:20px;flex-wrap:wrap">
            <label v-for="lang in codingLanguages" :key="lang.value"><input v-model="codingForm.languages" :disabled="codingMode!=='console'" type="checkbox" :value="lang.value" /> {{lang.label}}</label>
          </div></div>
          <fieldset v-if="codingMode==='console'" class="field full" style="border:1px solid var(--line,#ccc);border-radius:10px;padding:12px">
            <legend>Generate arithmetic test cases</legend>
            <div class="form-grid form-grid-3"><div class="field"><label>Operation</label><select v-model="caseGenerator.kind" class="select"><option value="sum">Sum of two integers</option><option value="product">Product of two integers</option><option value="maximum">Maximum of two integers</option></select></div><div class="field"><label>Random seed</label><input v-model.number="caseGenerator.seed" class="input" type="number" min="0" max="2147483647"/></div><div class="field"><label>Number of cases</label><input v-model.number="caseGenerator.count" class="input" type="number" min="1" max="20"/></div></div>
            <button class="btn btn-soft" type="button" @click="generateCases">Generate and preview</button>
            <small>Creates a visible first example and hidden additional cases. Inspect the expected outputs before saving. No compiler runs during generation.</small>
          </fieldset>
          <fieldset class="field full" style="border:1px solid var(--line,#ccc);border-radius:10px;padding:12px">
            <legend>Batch test-case authoring (JSON)</legend>
            <p class="help">Paste a JSON array with input, expected_output, weight, hidden and optional comparison fields. Includes hidden cases: keep this draft private. Imported cases are local until saved.</p>
            <textarea v-model="caseJson" class="textarea code-box" rows="6" maxlength="256000" aria-label="Test-case JSON draft" spellcheck="false"/>
            <div class="toolbar"><button type="button" class="btn btn-soft" @click="copyCasesToEditor">Load current cases into JSON editor</button><button type="button" class="btn btn-secondary" @click="importCases" :disabled="!caseJson.trim()">Validate and replace draft</button></div>
            <p v-if="caseImportError" class="help" role="alert">{{caseImportError}}</p>
          </fieldset>
          <p v-if="caseValidation.error" class="help" role="alert">{{caseValidation.error}}</p>
          <div v-if="caseSummary" class="field full notice" role="status">
            {{caseSummary.count}} cases · {{caseSummary.publicCount}} public / {{caseSummary.hiddenCount}} hidden · {{caseSummary.totalWeight}} total weight ({{caseSummary.publicWeight}} public, {{caseSummary.hiddenWeight}} hidden).
            <p v-if="caseSummary.repeated.length" class="help">Repeated input at case(s) {{caseSummary.repeated.join(', ')}}. Review whether weighting the same input more than once is intentional.</p>
            <p v-if="!caseSummary.publicCount" class="help">No public examples configured.</p>
          </div>
          <div v-for="(test,index) in codingForm.tests" :key="`${detail.question.question_id}:${index}`" class="field full" style="border:1px solid var(--line,#ccc);padding:12px;border-radius:8px">
            <strong>Test case {{index+1}}</strong><div class="form-grid form-grid-3">
              <div class="field"><label>{{codingMode==='console'?'Standard input':'JSON fixture / arguments'}}</label><textarea v-model="test.input" class="textarea" :aria-label="`Case ${index+1} input`" rows="3" /><SqlFixtureBuilder v-if="codingMode==='sqlite_select'" v-model="test.input"/></div>
              <div class="field"><label>{{codingMode==='console'?'Expected stdout (blank = no output)':'Expected JSON result'}}</label><textarea v-model="test.expected_output" class="textarea" :aria-label="`Case ${index+1} expected result`" rows="3" /><template v-if="codingMode==='console'"><CodingComparisonFields :test="test"/><label>Other accepted outputs (one per line)</label><textarea class="textarea" :value="(test.accepted_outputs||[]).join('\n')" @change="test.accepted_outputs=$event.target.value.split('\n').filter(x=>x.length)" rows="2"/></template><button v-else type="button" class="btn btn-soft btn-sm" @click="delete test.comparison;delete test.accepted_outputs;delete test.absolute_tolerance;delete test.relative_tolerance">Use exact JSON comparison</button></div>
              <div class="field"><label>Weight</label><input v-model.number="test.weight" type="number" min="1" max="100" class="input" /><small>{{weightShare(codingForm.tests,test.weight)}}% of suggested marks</small><label><input v-model="test.hidden" type="checkbox" /> Hidden test</label></div>
            </div><button type="button" class="btn btn-soft btn-sm" :disabled="codingForm.tests.length<=1" @click="removeCodingTest(index)">Remove case</button> <button type="button" class="btn btn-soft btn-sm" :disabled="codingForm.tests.length>=20" @click="duplicateCase(index)">Duplicate</button> <button type="button" class="btn btn-soft btn-sm" :disabled="index===0" @click="moveCase(index,-1)">Move up</button> <button type="button" class="btn btn-soft btn-sm" :disabled="index===codingForm.tests.length-1" @click="moveCase(index,1)">Move down</button>
          </div>
          <div style="display:flex;gap:8px"><button type="button" class="btn btn-soft" :disabled="codingForm.tests.length>=20" @click="addCodingTest">Add test case</button><button class="btn btn-primary" type="submit" :disabled="codingSaving||reference.busy||!caseSummary||!codingForm.languages.length">{{codingSaving?'Saving…':'Save auto-grader'}}</button></div>
          </fieldset>
        </form>
        <div class="field full" style="margin-top:1rem;border-top:1px solid var(--line,#ccc);padding-top:1rem">
          <strong>Verify saved grading tests with reference code</strong>
          <p class="help">Save the test cases above first. This instructor-only check uses the saved version, does not save your code and does not change any student scores.</p>
          <label>Reference language</label>
          <select v-model="reference.language" class="select"><option v-for="language in (detail.coding_config?.languages||[])" :key="language" :value="language">{{language}}</option></select>
          <label>Reference program</label>
          <textarea v-model="reference.code" class="textarea code-box" rows="10" maxlength="40000" spellcheck="false" />
          <label>Optional helper files (JSON object: filename to source)</label>
          <textarea v-model="reference.filesText" class="textarea code-box" rows="4" maxlength="40000" spellcheck="false"/>
          <p class="help">Up to five language-compatible flat filenames, 12 KB per helper, 40 KB for the complete encoded project. No paths or custom execution commands.</p>
          <div class="toolbar"><button type="button" class="btn btn-secondary" :disabled="reference.busy||codingSaving||codingDirty||!reference.code.trim()||!detail.coding_config" @click="validateReference">{{reference.busy?'Checking…':'Validate reference against all tests'}}</button></div>
          <div v-if="reference.result" class="notice" :class="reference.result.all_passed?'notice-success':'notice-error'" role="status"><strong>{{reference.result.all_passed?'All saved cases passed':'Some saved cases failed'}}</strong> · {{reference.result.weighted_percent}}% · {{reference.result.summary}}</div>
          <p v-if="codingDirty" class="help">Save the changed test configuration before checking a reference.</p>
          <p v-if="reference.result?.configuration_readiness?.conflicting_exact_case_groups?.length" role="alert" class="notice notice-error">Some cases repeat an input with conflicting exact expected results. Review the private configuration before publication.</p><p v-if="reference.result?.configuration_readiness?.dominant_case" role="status" class="help">One test contributes more than half of the total grading weight. Review the intended partial-credit policy.</p><p v-if="reference.result?.configuration_readiness" class="help">Distinct inputs: {{reference.result.configuration_readiness.distinct_input_count}} · Public weight: {{reference.result.configuration_readiness.public_weight}} · Hidden weight: {{reference.result.configuration_readiness.hidden_weight}}</p><p v-if="reference.result?.configuration_readiness?.public_cases===0" class="help">No public examples are configured.</p><div v-if="reference.result?.diagnostics_available" class="table-wrap">
            <table class="table"><caption>Saved test diagnostics — instructor only</caption><thead><tr><th>Case</th><th>Visibility</th><th>Outcome</th><th>Earned weight</th></tr></thead><tbody><tr v-for="row in reference.result.case_results" :key="row.case_number"><td>{{row.case_number}}</td><td>{{row.hidden?'Hidden':'Public'}}</td><td>{{row.outcome.replaceAll('_',' ')}}</td><td>{{row.earned_weight}} / {{row.weight}}</td></tr></tbody></table>
          </div>
          <p v-else-if="reference.result" class="help">This judge returned aggregate results only; per-case diagnostics require comparison protocol 3.</p>
        </div>
      </SectionCard>
      <div v-if="detail?.question?.question_type==='NUMERICAL'" class="grid grid-2" style="margin-top:18px"><SectionCard title="Numerical grading rule"><form class="form-grid" @submit.prevent="saveNumeric"><div class="field"><label>Expected value</label><input v-model="numericForm.expected_value" type="number" step="any" class="input" required/></div><div class="field"><label>Tolerance</label><input v-model="numericForm.tolerance" type="number" step="any" min="0" class="input" required/><span class="help">Accepted when absolute error is within tolerance.</span></div><button class="btn btn-primary" type="submit">Save rule</button></form></SectionCard><SectionCard title="Current rule"><div class="metric-list"><div class="metric-pair"><span>Expected</span><strong>{{detail.numeric_rule?.expected_value ?? '—'}}</strong></div><div class="metric-pair"><span>Tolerance</span><strong>{{detail.numeric_rule?.tolerance ?? '—'}}</strong></div></div></SectionCard></div>
      <SectionCard v-if="detail?.question?.question_type==='NUMERICAL'" title="Individualized numerical variants" subtitle="Each attempt receives an immutable arithmetic question and server-only answer snapshot. Does not expose the answer key to students." style="margin-top:18px">
        <label><input v-model="variantEnabled" type="checkbox" /> Enable numeric variants</label>
        <p class="help">Write the question using <code>&#123;&#123;a&#125;&#125;</code>, <code>&#123;&#123;op&#125;&#125;</code> and <code>&#123;&#123;b&#125;&#125;</code>. Example: Calculate <code>&#123;&#123;a&#125;&#125;</code> <code>&#123;&#123;op&#125;&#125;</code> <code>&#123;&#123;b&#125;&#125;</code>. Supported operations: add, subtract, multiply. Only configure before students begin attempts.</p>
        <form class="form-grid" @submit.prevent="saveVariant">
          <div v-if="variantEnabled" class="form-grid form-grid-3 field full">
            <div class="field"><label>A minimum</label><input v-model.number="variantDraft.a_min" type="number" min="-10000" max="10000" class="input"/></div>
            <div class="field"><label>A maximum</label><input v-model.number="variantDraft.a_max" type="number" min="-10000" max="10000" class="input"/></div>
            <div class="field"><label>B minimum</label><input v-model.number="variantDraft.b_min" type="number" min="-10000" max="10000" class="input"/></div>
            <div class="field"><label>B maximum</label><input v-model.number="variantDraft.b_max" type="number" min="-10000" max="10000" class="input"/></div>
            <div class="field"><label>Operation</label><select v-model="variantDraft.operation" class="select"><option value="ADD">Add</option><option value="SUBTRACT">Subtract</option><option value="MULTIPLY">Multiply</option></select></div>
            <div class="field"><label>Tolerance</label><input v-model="variantDraft.tolerance" type="number" min="0" max="1000" step="any" class="input"/></div>
          </div>
          <button type="submit" class="btn btn-primary">Save variant settings</button>
          <button type="button" class="btn btn-secondary" :disabled="!variantEnabled||previewBusy" @click="previewVariants">{{previewBusy?'Generating…':'Preview 3 example variants'}}</button>
          <div v-if="variantPreview?.previews?.length" class="field full" aria-live="polite">
            <strong>Temporary instructor-only examples</strong>
            <ul><li v-for="(item,i) in variantPreview.previews" :key="i">{{item.question_text}} — expected: {{item.expected_value}} (±{{item.tolerance}})</li></ul>
            <small>Preview answers are never shown to students or stored as attempts.</small>
          </div>
        </form>
      </SectionCard>
      <SectionCard v-if="['MCQ_SINGLE','MCQ_MULTI','TRUE_FALSE'].includes(detail?.question?.question_type)" title="Arithmetic choice variants" subtitle="Each attempt receives a server-saved arithmetic question and answer key. Correct answers are never sent to student APIs." style="margin-top:18px">
        <label><input v-model="choiceEnabled" type="checkbox" /> Enable per-attempt arithmetic MCQs</label>
        <p class="help">Single-answer MCQ requires four choices; multi-select requires four choices and a prompt asking for all expressions equal to the result (two generated correct expressions); True/False requires saved True and False options and <code>&#123;&#123;c&#125;&#125;</code> for the comparison result. All types require <code>&#123;&#123;a&#125;&#125;</code>, <code>&#123;&#123;op&#125;&#125;</code>, <code>&#123;&#123;b&#125;&#125;</code>. Configure before attempts begin.</p>
        <form class="form-grid" @submit.prevent="saveChoices">
          <div v-if="choiceEnabled" class="form-grid form-grid-3 field full">
            <div class="field"><label>A min</label><input v-model.number="choiceDraft.a_min" class="input" type="number" min="-10000" max="10000" required/></div>
            <div class="field"><label>A max</label><input v-model.number="choiceDraft.a_max" class="input" type="number" min="-10000" max="10000" required/></div>
            <div class="field"><label>B min</label><input v-model.number="choiceDraft.b_min" class="input" type="number" min="-10000" max="10000" required/></div>
            <div class="field"><label>B max</label><input v-model.number="choiceDraft.b_max" class="input" type="number" min="-10000" max="10000" required/></div>
            <div class="field"><label>Operation</label><select v-model="choiceDraft.operation" class="select"><option value="ADD">Add</option><option value="SUBTRACT">Subtract</option><option value="MULTIPLY">Multiply</option></select></div>
            <div v-if="detail.question.question_type!=='TRUE_FALSE'" class="field"><label>Wrong answer offsets</label><span class="help">Distinct nonzero integers ({{detail.question.question_type==='MCQ_MULTI'?2:3}} required)</span>
              <div class="toolbar"><input v-for="i in (detail.question.question_type==='MCQ_MULTI'?2:3)" :key="i" v-model.number="choiceDraft.distractor_deltas[i-1]" class="input" style="width:76px" type="number" min="-1000" max="1000" required/></div></div>
            <div v-else class="field"><label>Incorrect comparison offset</label><input v-model.number="choiceDraft.false_offset" class="input" type="number" min="-1000" max="1000" required/><small>Enter a nonzero integer; the generated claim is either true or false.</small></div>
          </div>
          <div class="toolbar">
            <button type="submit" class="btn btn-primary" :disabled="choiceBusy">{{choiceBusy?'Saving…':'Save choice variant'}}</button>
            <button type="button" class="btn btn-secondary" :disabled="choiceBusy||!choiceEnabled" @click="previewChoices">Preview examples</button>
          </div>
          <div v-if="choicePreviews?.previews?.length" aria-live="polite" class="field full">
            <strong>Instructor-only previews</strong>
            <ul><li v-for="(sample,i) in choicePreviews.previews" :key="i">{{sample.question_text}} ·
              <span v-for="(answer,id) in sample.option_texts" :key="id"> {{answer}}{{(sample.correct_option_ids||[sample.correct_option_id]).includes(Number(id))?' ✓':''}} </span>
            </li></ul>
            <small>These answer keys are not sent to students.</small>
          </div>
        </form>
      </SectionCard>
      <SectionCard v-if="['SHORT_TEXT','FILL_BLANK'].includes(detail?.question?.question_type)" :title="detail?.question?.question_type==='FILL_BLANK' ? 'Blank answers' : 'Accepted keywords'" style="margin-top:18px"><div v-if="detail?.question?.question_type==='FILL_BLANK'" class="notice notice-info" style="margin-bottom:14px">Add exactly one correct answer for each blank, in left-to-right order. Use 1, 2, 3, … for the blank positions.</div><div v-else class="notice notice-info" style="margin-bottom:14px">Add accepted answers. Student answers are matched case-insensitively after trimming whitespace.</div><form class="form-grid form-grid-3" @submit.prevent="addKeyword"><div class="field"><label>Order</label><input v-model="keywordForm.keyword_order" type="number" min="1" class="input" required/></div><div class="field"><label>{{detail?.question?.question_type==='FILL_BLANK' ? 'Correct answer' : 'Accepted keyword'}}</label><input v-model="keywordForm.keyword_text" class="input" required/></div><div class="field" style="align-self:end"><button class="btn btn-primary" type="submit">{{detail?.question?.question_type==='FILL_BLANK' ? 'Add blank answer' : 'Add keyword'}}</button></div></form><DataTable :rows="detail.keywords||[]" :columns="[{key:'keyword_order',label:'Order'},{key:'keyword_text',label:detail?.question?.question_type==='FILL_BLANK' ? 'Correct answer' : 'Accepted keyword'}]" /></SectionCard>
    </template>
    <ConfirmDialog :open="confirmAttach" title="Attach question?" :message="`Attach “${selectedQuestion?.question_text||'selected question'}” to “${selectedQuiz?.quiz_title||'selected quiz'}”?`" confirm-label="Attach" :busy="pending.attach" @cancel="confirmAttach=false" @confirm="attachQuestion" />
  </AppShell>
</template>

<style scoped>
/* Phase 21: authoring navigation and live validation without exposing keys to students. */
.question-authoring-grid{align-items:start;}
.bank-shortcuts{position:relative;display:flex;align-items:center;gap:8px;flex-wrap:wrap;padding:10px 0 18px;}
.bank-shortcuts a{border:1px solid #cbded5;background:#edf7f2;padding:9px 13px;border-radius:10px;font-size:13px;font-weight:700;color:#1e5d4c;text-decoration:none;}
.bank-shortcuts a:hover,.bank-shortcuts a:focus-visible{background:#dcefe5;outline:2px solid #5c9b81;}
.bank-shortcuts span{font-size:12px;color:var(--muted,#64748b);margin-left:auto;}
.bank-template-picker{display:flex;align-items:center;gap:7px;flex-wrap:wrap;margin-bottom:16px;}
.bank-template-picker span{font-size:12px;color:var(--muted,#64748b);font-weight:700;}
.bank-author-preview{border:1px solid #b9d8c7;background:#f5fbf7;padding:16px;border-radius:12px;white-space:pre-wrap;}
.bank-author-preview p{white-space:pre-wrap;overflow-wrap:anywhere;}
.bank-author-preview ol{margin:12px 0;padding-left:22px;}
.bank-author-preview li{margin:5px 0;overflow-wrap:anywhere;}
.bank-correct-label{font-size:12px;font-weight:700;color:#187047;padding-left:6px;}
.bank-draft-warnings{margin:10px 0 0;color:#945b23;font-size:12px;padding-left:18px;}
#bank-create,#bank-attach,#bank-import,#bank-library{scroll-margin-top:100px;}
@media(max-width:920px){.question-authoring-grid{grid-template-columns:minmax(0,1fr);}.bank-shortcuts span{width:100%;margin-left:0;}}
</style>
