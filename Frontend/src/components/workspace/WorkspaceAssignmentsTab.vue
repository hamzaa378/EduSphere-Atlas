<script setup>
import StructuredAssessmentWizard from '../StructuredAssessmentWizard.vue'
import SqlFixtureBuilder from '../SqlFixtureBuilder.vue'
import VerdictBreakdown from '../VerdictBreakdown.vue'
import {validateImportedCodingDraft} from '../../utils/importCodingDraft.js'
import {starterFor,validateStructuredDraft} from '../../utils/structuredDraft.js'
import { academicId } from '../../utils/lmsNavigation.js'
import {feedbackChanges,nextCriterionId,rubricScorePreview,reusableRubric,validReviewRevision} from '../../utils/assignmentReviewBatch.js'
import {filterActivities} from '../../utils/lmsActivityFilters.js'
import {outputMatches,comparisonLabels} from '../../utils/outputComparison.js'
import LatePenaltyPreview from './LatePenaltyPreview.vue'
import AssignmentVersionCompare from './AssignmentVersionCompare.vue'
import { latestRows } from '../../utils/phase52Review.js'
import { getAuthEpoch } from '../../services/http.js'
import StudioProjectEditor from '../StudioProjectEditor.vue'
import WebAssignmentEditor from '../WebAssignmentEditor.vue'
import {encodeWebAssignment,decodeWebAssignment} from '../../utils/webAssignment.js'
import { parseCompilerDiagnostics } from '../../utils/compilerDiagnostics.js'
import { submissionIdentity, retryKeyFor, durableRetryKey, forgetDurableRetry } from '../../utils/phase36Submission.js'
import { encodeProject, decodeProject } from '../../utils/projectBundle.js'
import { computed, reactive, ref, onMounted, onUnmounted, watch } from 'vue'
import { useRoute } from 'vue-router'
import { auth } from '../../stores/auth.js'
import { draftKey, readDraft, saveDraft, deleteDraft } from '../../utils/draftVault.js'
import SectionCard from '../SectionCard.vue'
import InstructorPresetBar from '../InstructorPresetBar.vue'
import DataTable from '../DataTable.vue'
import ConfirmDialog from '../ConfirmDialog.vue'
import StatusBadge from '../StatusBadge.vue'
import { api } from '../../services/api.js'
import { toast } from '../../stores/toast.js'
import { safeExternalUrl } from '../../utils/safeLinks.js'

const props=defineProps({
  assignments:{type:Array,default:()=>[]}, assignmentComponents:{type:Array,default:()=>[]},
  offeringId:{type:Number,required:true}, roster:{type:Array,default:()=>[]},
  isInstructor:Boolean, isStudent:Boolean, canCreate:{type:Boolean,default:true},
  canSubmit:{type:Boolean,default:true}, createBlockedMessage:{type:String,default:''},
  submitBlockedMessage:{type:String,default:''},
})
const activityKind=ref('ALL'), activityFormat=ref('ALL'), activitySearch=ref('')
const filteredAssignments=computed(()=>filterActivities(props.assignments,{kind:activityKind.value,format:activityFormat.value,query:activitySearch.value}))
const emit=defineEmits(['refresh'])
const MAX_SUBMISSION_FILE_BYTES=4*1024*1024 // 4 MiB per uploaded assignment file
const creating=ref(false),submitting=ref(false),running=ref(false),savingRow=ref(null)
const reviewRows=ref([]),reviewTitle=ref(''),reviewAssignmentId=ref(null),reviewPractice=ref(false),reviewMax=ref(null)
const rubricEditing=ref(null),rubricDraft=ref({criteria:[]}),rubricBusy=ref(false),reviewRubric=ref(null),bulkBusy=ref(false),studentRubric=ref(null)
const rubricSourceId=ref('')
const rubricTargetMax=computed(()=>rubricEditing.value?.is_practice==='Y'?rubricEditing.value?.practice_max_marks:rubricEditing.value?.official_max_marks)
const reusableSources=computed(()=>props.assignments.filter(a=>a.has_rubric==='Y'&&String(a.assignment_id)!==String(rubricEditing.value?.assignment_id)))
const rubricMaximum=computed(()=>rubricDraft.value.criteria.reduce((sum,c)=>sum+Number(c.max_points||0),0))

const myHistory=ref([]),myHistoryTitle=ref(''),myHistoryPractice=ref(false),myHistoryRubric=ref(null)
const confirmOpen=ref(false),fileInput=ref(null),selectedFile=ref(null)
const displayedSubmission=ref(null),loadingContent=ref(false),runOutput=ref(null),showSyntaxPreview=ref(false)
const publicSampleCache=ref({}),sampleLoadError=ref(''),sampleRunningIndex=ref(null),sampleRunResults=ref({})
const storedSampleAssignmentId=ref(null),storedSampleRunningIndex=ref(null),storedSampleResults=ref({}),storedSamplesError=ref('')
const myHistoryAssignmentId=ref(null),historySampleError=ref('')
const selectedPublicSamples=computed(()=>publicSampleCache.value[String(submitForm.assignment_id)]||[])
const historyPublicSamples=computed(()=>publicSampleCache.value[String(myHistoryAssignmentId.value)]||[])
const storedPublicSamples=computed(()=>publicSampleCache.value[String(storedSampleAssignmentId.value)]||[])
function samplePasses(result,expected){
  return result?.status==='success'&&outputMatches(result.stdout,typeof expected==='string'?{expected_output:expected}:expected)
}
function sampleVerdict(result,expected){return samplePasses(result,expected)?'Output matches expected':`Status: ${result?.status||'unknown'} · Output differs`}
async function fetchPublicSamples(assignmentId,valid=()=>true){
  const epoch=getAuthEpoch(),offering=props.offeringId
  if(!assignmentId)return []
  const data=await api.assignments.publicSamples(Number(assignmentId))
  if(!Array.isArray(data?.samples)||data.samples.some(c=>typeof c.input!=='string'||typeof c.expected_output!=='string'))throw new Error('Invalid public sample response.')
  if(valid()&&epoch===getAuthEpoch()&&offering===props.offeringId)publicSampleCache.value={...publicSampleCache.value,[String(assignmentId)]:data.samples}
  return data.samples
}
const debugTrace=ref(null),debugging=ref(false)
const displayedProject=computed(()=>displayedSubmission.value?.submission_kind==='CODE'
  ?decodeProject(displayedSubmission.value.submission_text):null)
const displayedHelperFiles=computed(()=>{
  try{return Object.entries(JSON.parse(displayedProject.value?.filesText||'{}'))}catch{return []}
})
const insights=ref([]),loadingInsights=ref(false),languages=ref([]),enabledLanguages=ref([]),languageLoading=ref(false),languageError=ref('')
const createForm=reactive({mode:'PRACTICE',component_id:'',assignment_title:'',assignment_description:'',due_date:'',allow_resubmission:'Y',practice_max_marks:10,submission_mode:'ANY'})
const sampleConfig={languages:['python','c','cpp','javascript','typescript','java','go','ruby','php','perl'],tests:[{input:'4\n',expected_output:'16\n',weight:1,hidden:false},{input:'5\n',expected_output:'25\n',weight:2,hidden:true}]}
const assessmentMode=ref('console'), functionSignature=ref(null)
const codingConfigText=ref(JSON.stringify(sampleConfig,null,2)),authoringScope=ref(0)
watch(()=>[props.offeringId,auth.state.user?.username,auth.state.user?.role],()=>{authoringScope.value++;codingConfigText.value=JSON.stringify(sampleConfig,null,2);Object.assign(createForm,{mode:'PRACTICE',component_id:'',assignment_title:'',assignment_description:'',due_date:'',allow_resubmission:'Y',practice_max_marks:10,submission_mode:'ANY'})},{flush:'sync'})
const retryRequest={identity:null,key:null}
const submitForm=reactive({assignment_id:'',submission_kind:'TEXT',submission_text:'',source_language:'python',custom_input:'',project_files_text:'{}'})
const selectedAssignment=computed(()=>props.assignments.find(a=>String(a.assignment_id)===String(submitForm.assignment_id)))
let runRevision=0
watch(()=>[submitForm.submission_text,submitForm.project_files_text,submitForm.source_language,submitForm.custom_input,submitForm.assignment_id,props.offeringId,auth.state.user],()=>{runRevision++;sampleRunResults.value={};runOutput.value=null;debugTrace.value=null},{flush:'sync'})
function runContext(){const revision=runRevision,epoch=getAuthEpoch();return ()=>revision===runRevision&&epoch===getAuthEpoch()}
const codeOnly=computed(()=>selectedAssignment.value?.submission_mode==='CODE_ONLY')
const webOnly=computed(()=>selectedAssignment.value?.web_project_mode==='Y')
const webDraft=ref({html:'<h1>My web assignment</h1>',css:'body { font-family: sans-serif; }',js:''})
// Phase 12: browser-only drafts. Not a submission, not an Oracle record, no credentials.
const route = useRoute()
const draftDevice = ref(false)
const draftStatus = ref('')
const restorableDraft = ref(null)
const draftKeyNow = computed(() => draftKey({
  username:auth.state.user?.username,role:auth.state.user?.role,kind:'assignment',
  offeringId:props.offeringId,assignmentId:submitForm.assignment_id,
}))
let draftTimer = null
let pendingDraft = null
const initialWebDraft = () => ({html:'<h1>My web assignment</h1>',css:'body { font-family: sans-serif; }',js:''})
function draftSnapshot() {
  if (!props.isStudent || !draftKeyNow.value || !selectedAssignment.value || submitForm.submission_kind==='FILE') return null
  if (codeOnly.value && !submitForm.submission_text.trim() && submitForm.project_files_text.trim()==='{}') return null
  if (webOnly.value && JSON.stringify(webDraft.value)===JSON.stringify(initialWebDraft())) return null
  if (!codeOnly.value && !webOnly.value && !submitForm.submission_text.trim()) return null
  return {
    key:draftKeyNow.value,label:selectedAssignment.value.assignment_title,
    data:{type:codeOnly.value?'code':webOnly.value?'web':'text',
      kind:submitForm.submission_kind,source:submitForm.submission_text,
      language:submitForm.source_language,files:submitForm.project_files_text,
      input:submitForm.custom_input,web:{...webDraft.value}},
  }
}
function persistDraft(snapshot, device = draftDevice.value) {
  if (!snapshot) return
  const result = saveDraft(snapshot.key,snapshot.data,{device,label:snapshot.label})
  draftStatus.value=result.ok?(result.mode==='device'?'Saved on this device':'Saved in this tab'):`Draft not saved: ${result.reason}`
  if(result.ok && restorableDraft.value && snapshot.key===draftKeyNow.value)restorableDraft.value=null
}
function scheduleDraft() {
  const snapshot=draftSnapshot()
  if (!snapshot) return
  pendingDraft=snapshot
  draftStatus.value='Saving draft…'
  if (draftTimer) clearTimeout(draftTimer)
  draftTimer=setTimeout(()=>{draftTimer=null;const current=pendingDraft;pendingDraft=null;persistDraft(current)},700)
}
function flushDraft() {
  if (draftTimer) clearTimeout(draftTimer)
  draftTimer=null
  if(pendingDraft){const snapshot=pendingDraft;pendingDraft=null;persistDraft(snapshot)}
}
function checkRestorableDraft() {
  draftStatus.value=''
  const entry=readDraft(draftKeyNow.value)
  const expected=codeOnly.value?'code':webOnly.value?'web':'text'
  restorableDraft.value=entry?.data?.type===expected?entry:null
  if(restorableDraft.value)draftStatus.value='Saved work found. Restore it below before editing.'
}
function restoreAssignmentDraft() {
  const entry=restorableDraft.value
  if(!entry || !draftKeyNow.value)return
  const data=entry.data
  if(data.type==='code'){
    const allowed=enabledLanguages.value
    if(!allowed.includes(data.language)){
      toast.error('The previously selected language is no longer enabled. Your source is restored using the current allowed language.')
    }else submitForm.source_language=data.language
    submitForm.project_files_text=typeof data.files==='string'?data.files:'{}'
    submitForm.custom_input=typeof data.input==='string'?data.input.slice(0,4096):''
  }
  if(data.type==='web' && data.web && typeof data.web==='object'){
    webDraft.value={...initialWebDraft(),...Object.fromEntries(['html','css','js'].filter(k=>typeof data.web[k]==='string').map(k=>[k,data.web[k]]))}
  }
  if(data.type!=='web')submitForm.submission_text=typeof data.source==='string'?data.source.slice(0,40000):''
  draftDevice.value=entry.mode==='device'
  restorableDraft.value=null
  draftStatus.value='Draft restored to editor. This is not a submission.'
}
function discardAssignmentDraft() {
  deleteDraft(draftKeyNow.value)
  restorableDraft.value=null
  draftStatus.value='Saved browser draft discarded. Editor content is unchanged.'
}
function saveDraftNow(){const snapshot=draftSnapshot();if(!snapshot){toast.error('Enter some source or text before saving a draft.');return}flushDraft();persistDraft(snapshot)}
watch(()=>[submitForm.submission_text,submitForm.source_language,submitForm.project_files_text,submitForm.custom_input,submitForm.submission_kind,webDraft.value.html,webDraft.value.css,webDraft.value.js],scheduleDraft)
watch(draftDevice,device=>{const snapshot=draftSnapshot();if(snapshot){flushDraft();persistDraft(snapshot,device)}})
let selectionGeneration=0
let openedAssignmentFromUrl=false
watch(()=>[props.assignments,route.query.assignment],()=>{
  if(openedAssignmentFromUrl || !props.isStudent || submitForm.assignment_id)return
  const raw=academicId(route.query.assignment), id=Number(raw)
  if(!raw||!props.assignments.some(a=>academicId(a.assignment_id)===raw))return
  openedAssignmentFromUrl=true
  submitForm.assignment_id=id
  chooseAssignment()
},{immediate:true})


const storedWebProject=computed(()=>decodeWebAssignment(displayedSubmission.value?.submission_text))
const compilerMessages=computed(()=>parseCompilerDiagnostics(runOutput.value?.stderr))
const managingCodingAssignment=ref(null),codingUpdateText=ref(''),codingUpdateBusy=ref(false)
const referenceAssignment=ref(null), referenceLanguage=ref(''), referenceCode=ref(''), referenceLanguages=ref([])
const referenceResult=ref(null), referenceBusy=ref(false), referenceMode=ref('console')
let referenceTicket=0
function closeReference(){referenceTicket++;referenceAssignment.value=null;referenceCode.value='';referenceResult.value=null;referenceBusy.value=false;referenceMode.value='console'}
watch(()=>[props.offeringId,auth.state.user],closeReference,{flush:'sync'})
watch([referenceCode,referenceLanguage],()=>{referenceResult.value=null},{flush:'sync'})
onUnmounted(closeReference)
async function editCodingAssignment(row){
  managingCodingAssignment.value=null;codingUpdateText.value='';codingUpdateBusy.value=true
  try{
    const config=await api.assignments.codingConfig(row.assignment_id)
    codingUpdateText.value=JSON.stringify(config,null,2)
    managingCodingAssignment.value=row
  }catch(error){toast.error(error.message||'Could not load coding configuration.')}
  finally{codingUpdateBusy.value=false}
}
function enableAllExistingCodingLanguages(){
  try{
    const config=JSON.parse(codingUpdateText.value)
    if(!config||!Array.isArray(config.tests))throw new Error('Invalid coding test configuration.')
    if(config.assessment_mode&&config.assessment_mode!=='console')throw new Error('Structured assessments require their designated language.')
    config.languages=[...sampleConfig.languages]
    codingUpdateText.value=JSON.stringify(config,null,2)
  }catch(error){toast.error(error.message||'Invalid JSON.')}
}
async function saveExistingCodingLanguages(){
  if(!managingCodingAssignment.value||codingUpdateBusy.value)return
  codingUpdateBusy.value=true
  try{
    const config=JSON.parse(codingUpdateText.value)
    if(!Array.isArray(config.languages)||!config.languages.length)throw new Error('Select at least one allowed language.')
    await api.assignments.saveCodingConfig(managingCodingAssignment.value.assignment_id,config)
    toast.success('Instructor coding configuration saved. Student choices follow this allowlist.')
    managingCodingAssignment.value=null;codingUpdateText.value='';emit('refresh')
  }catch(error){toast.error(error.message||'Could not update coding assignment.')}
  finally{codingUpdateBusy.value=false}
}
async function openReferencePreflight(row){
  referenceAssignment.value=null;referenceResult.value=null;referenceLanguages.value=[];referenceCode.value=''
  const ticket=++referenceTicket,epoch=getAuthEpoch(),course=props.offeringId
  const current=()=>ticket===referenceTicket&&epoch===getAuthEpoch()&&course===props.offeringId
  referenceBusy.value=true
  try{
    const config=await api.assignments.codingConfig(row.assignment_id)
    if(!current())return
    referenceMode.value=config?.assessment_mode||'console'
    referenceLanguages.value=Array.isArray(config?.languages)?config.languages:[]
    if(!referenceLanguages.value.length)throw new Error('No languages configured for this assignment.')
    referenceLanguage.value=referenceLanguages.value[0]
    referenceAssignment.value=row
  }catch(e){if(current())toast.error(e.message)}finally{if(current())referenceBusy.value=false}
}
async function checkReference(){
  if(!referenceAssignment.value||!referenceCode.value.trim()||referenceBusy.value)return
  const ticket=++referenceTicket,epoch=getAuthEpoch(),course=props.offeringId,id=referenceAssignment.value.assignment_id,code=referenceCode.value,language=referenceLanguage.value
  const scope=()=>ticket===referenceTicket&&epoch===getAuthEpoch()&&course===props.offeringId&&id===referenceAssignment.value?.assignment_id
  referenceBusy.value=true;referenceResult.value=null
  try{const result=await api.assignments.preflightReference(id,{language,code});if(scope()&&referenceCode.value===code&&referenceLanguage.value===language)referenceResult.value=result}
  catch(e){if(scope())toast.error(e.message)}finally{if(scope())referenceBusy.value=false}
}
const rosterByStudentId=computed(()=>new Map(props.roster.map(s=>[String(s.student_id),s])))
// Phase 14: instructor review triage. Filtering never edits student data or marks.
const reviewSearch=ref(''),reviewStatus=ref('ALL'),reviewVersionScope=ref('LATEST')
const reviewLoading=ref(false),reviewError=ref(''),historyLoading=ref(false),historyError=ref('')
let reviewGeneration=0,historyGeneration=0,contentGeneration=0,rubricGeneration=0
const reviewConflict=ref('')
const reviewLatest=computed(()=>latestRows(reviewRows.value,reviewAssignmentId.value))
function clearStoredContent(){contentGeneration++;displayedSubmission.value=null;loadingContent.value=false;storedSampleAssignmentId.value=null;storedSampleResults.value={};storedSamplesError.value=''}
function resetReviewContext(){reviewConflict.value='';savingRow.value=null;bulkBusy.value=false;selectionGeneration++;studentRubric.value=null;publicSampleCache.value={};reviewGeneration++;historyGeneration++;rubricGeneration++;rubricEditing.value=null;rubricSourceId.value='';rubricDraft.value={criteria:[]};rubricBusy.value=false;clearStoredContent();reviewRows.value=[];reviewTitle.value='';reviewAssignmentId.value=null;reviewRubric.value=null;reviewLoading.value=false;reviewError.value='';myHistory.value=[];myHistoryTitle.value='';myHistoryAssignmentId.value=null;myHistoryRubric.value=null;historyLoading.value=false;historyError.value=''}
watch(()=>[props.offeringId,auth.state.user],resetReviewContext,{flush:'sync'})
onUnmounted(()=>{runRevision++;resetReviewContext()})
const reviewStatuses=computed(()=>[...new Set(reviewRows.value.map(r=>String(r.submission_status||'UNKNOWN')))].sort())
const reviewDisplayRows=computed(()=>(reviewVersionScope.value==='LATEST'?reviewLatest.value:reviewRows.value).filter(r=>
  (reviewStatus.value==='ALL'||String(r.submission_status||'UNKNOWN')===reviewStatus.value)&&
  `${r.student_name||''} ${r.admission_no||''} ${r.submission_id||''} ${r.submission_kind||''}`.toLowerCase().includes(reviewSearch.value.trim().toLowerCase())))
const reviewSuggestions=[
  'Good effort. Review the task requirements and check the incomplete parts.',
  'The main idea is correct. Please provide clearer reasoning and supporting examples.',
  'Some required cases are missing. Revisit the published rubric before resubmitting.',
]
function appendReviewSuggestion(row,text){
  if(!row||!text)return
  const previous=String(row.feedback||'').trim()
  if(previous.includes(text))return
  row.feedback=(previous?previous+'\n':'')+text
}

const starterPrograms={
  python:'n=int(input())\nprint(n*n)\n',
  c:'#include <stdio.h>\nint main(void) { int n; scanf("%d",&n); printf("%d\\n",n*n); return 0; }\n',
  cpp:'#include <iostream>\nint main() { int n; std::cin>>n; std::cout<<n*n<<"\\n"; }\n',
  javascript:'const fs=require("fs");\nconst n=Number(fs.readFileSync(0,"utf8").trim());\nconsole.log(n*n);\n',
  typescript:'const fs = require("fs");\nconst n: number = Number(fs.readFileSync(0, "utf8").trim());\nconsole.log(n * n);\n',
  java:'import java.util.*;\npublic class Main { public static void main(String[] args) { Scanner s=new Scanner(System.in); int n=s.nextInt(); System.out.println(n*n); } }\n',
  go:'package main\nimport "fmt"\nfunc main() { var n int; fmt.Scan(&n); fmt.Println(n*n) }\n',
  ruby:'n=STDIN.read.to_i\nputs n*n\n',
  php:'<?php\n$n=(int)trim(stream_get_contents(STDIN));\necho $n*$n, "\\n";\n',
  perl:'my $n = <STDIN>;\nprint $n * $n, "\\n";\n',
}
function windowConfirmRemoveHelpers(){if(window.confirm('Remove helper files from this local draft?'))submitForm.project_files_text='{}'}
function insertStarter(){if(submitForm.submission_text.trim()&&!window.confirm('Replace your code with the starter template?'))return;try{submitForm.submission_text=assessmentMode.value==='console'?(starterPrograms[submitForm.source_language]||''):starterFor(assessmentMode.value,functionSignature.value)}catch(e){toast.error(e.message)}}
const syntaxTokens=computed(()=>{
  const src=submitForm.submission_text.slice(0,4000)
  const tokenPattern=/(\/\/[^\n]*|#[^\n]*|"(?:\\.|[^"\\])*"|'(?:\\.|[^'\\])*'|\b\d+(?:\.\d+)?\b|\b[a-zA-Z_]\w*\b)/g
  const keywords=new Set(['def','class','import','from','return','if','else','elif','for','while','print','int','float','void','public','static','function','const','let','var','package','func','include','using','namespace','new','true','false','None','null','try','except','catch'])
  const output=[];let pos=0
  for(const match of src.matchAll(tokenPattern)){
    if(match.index>pos)output.push({text:src.slice(pos,match.index),kind:'plain'})
    const v=match[0]
    const kind=v.startsWith('//')||v.startsWith('#')?'comment':v.startsWith('"')||v.startsWith("'")?'string':/^\d/.test(v)?'number':keywords.has(v)?'keyword':'plain'
    output.push({text:v,kind});pos=match.index+v.length
  }
  if(pos<src.length)output.push({text:src.slice(pos),kind:'plain'})
  return output
})
const visibleLanguages=computed(()=>{const catalog=languages.value.length?languages.value:[{code:'python',label:'Python 3'},{code:'c',label:'C (C11)'},{code:'cpp',label:'C++ (C++17)'},{code:'javascript',label:'JavaScript / Node.js'},{code:'typescript',label:'TypeScript / Node.js'},{code:'java',label:'Java 17'},{code:'go',label:'Go'},{code:'ruby',label:'Ruby'},{code:'php',label:'PHP'},{code:'perl',label:'Perl 5'}];return codeOnly.value?catalog.filter(x=>enabledLanguages.value.includes(x.code)):catalog})

onMounted(async()=>{window.addEventListener('pagehide',flushDraft);try{const data=await api.quizzes.languages();const items=Array.isArray(data)?data:(data?.languages||[]);languages.value=items.map(x=>typeof x==='string'?{code:x,label:x}:x).filter(x=>x.code)}catch{/* Backend validates languages */}})
onUnmounted(()=>{window.removeEventListener('pagehide',flushDraft);flushDraft()})
function resetSubmission(){webDraft.value=initialWebDraft();debugTrace.value=null;sampleRunResults.value={};submitForm.submission_text='';submitForm.custom_input='';submitForm.project_files_text='{}';selectedFile.value=null;if(fileInput.value)fileInput.value.value=''}
async function chooseAssignment(){
  const ticket=++selectionGeneration,epoch=getAuthEpoch(),requestId=String(submitForm.assignment_id),offering=props.offeringId
  const current=()=>ticket===selectionGeneration&&epoch===getAuthEpoch()&&offering===props.offeringId&&String(submitForm.assignment_id)===requestId
  resetSubmission();assessmentMode.value='console';functionSignature.value=null;languageLoading.value=false;enabledLanguages.value=[];languageError.value='';sampleLoadError.value='';studentRubric.value=null;submitForm.submission_kind=codeOnly.value?'CODE':'TEXT';
  const coding=codeOnly.value
  if(coding)languageLoading.value=true
  if(selectedAssignment.value){try{const data=await api.assignments.rubric(Number(requestId));if(!current())return;studentRubric.value=data?.rubric||null}catch(e){if(!current())return;toast.error('Rubric unavailable: '+e.message)}}
  if(!current())return
  if(!coding){checkRestorableDraft();return}
  try{
    const data=await api.assignments.languagesForAssignment(Number(requestId))
    if(!current())return
    enabledLanguages.value=Array.isArray(data?.languages)?data.languages:[]
    assessmentMode.value=data?.assessment_mode||'console';functionSignature.value=data?.function_signature||null
    try{await fetchPublicSamples(Number(requestId),current)}catch(error){if(current())sampleLoadError.value=error.message}
    if(!current())return
    submitForm.source_language=enabledLanguages.value[0]||''
    if(!enabledLanguages.value.length)languageError.value='No languages are enabled for this assignment.'
  }catch(e){
    if(!current())return
    enabledLanguages.value=[];submitForm.source_language='';languageError.value=e.message
    toast.error(e.message)
  }finally{if(current()){languageLoading.value=false;checkRestorableDraft()}}
}
function chooseFile(e){const file=e.target.files?.[0]||null;if(file&&file.size>MAX_SUBMISSION_FILE_BYTES){selectedFile.value=null;e.target.value='';toast.error('File limit: 4 MiB.');return}selectedFile.value=file}
function editorTab(e){if((e.ctrlKey||e.metaKey)&&e.key==='Enter'&&codeOnly.value){e.preventDefault();runCustom();return}if(e.key!=='Tab')return;e.preventDefault();const el=e.target,start=el.selectionStart,end=el.selectionEnd;submitForm.submission_text=submitForm.submission_text.slice(0,start)+'  '+submitForm.submission_text.slice(end);requestAnimationFrame(()=>{el.selectionStart=el.selectionEnd=start+2})}
function enableAllCodingLanguages(){
  try{
    const config=JSON.parse(codingConfigText.value)
    if(!config||!Array.isArray(config.tests))throw new Error('Keep a valid test-case JSON object first.')
    if(config.assessment_mode&&config.assessment_mode!=='console')throw new Error('Structured assessments require their designated language.')
    config.languages=[...sampleConfig.languages]
    codingConfigText.value=JSON.stringify(config,null,2)
    toast.success('All ten judge languages enabled for this new assignment. Existing assignments are unchanged.')
  }catch(error){toast.error(error.message||'Invalid coding configuration JSON.')}
}
function downloadConfig(){try{const valid=JSON.parse(codingConfigText.value);const blob=new Blob([JSON.stringify(valid,null,2)],{type:'application/json'});const url=URL.createObjectURL(blob);const a=document.createElement('a');a.href=url;a.download='edusphere-coding-tests.json';a.click();URL.revokeObjectURL(url)}catch{toast.error('Test-case JSON must be valid.')}}
let configImportGeneration=0
watch(codingConfigText,()=>{configImportGeneration++},{flush:'sync'})
onUnmounted(()=>{configImportGeneration++})
async function importConfig(event){
 const f=event.target.files?.[0];event.target.value='';if(!f||creating.value)return
 if(f.size>128000){toast.error('Test configuration exceeds 128 KB.');return}
 const epoch=getAuthEpoch(),course=props.offeringId,scope=authoringScope.value,g=++configImportGeneration
 const current=()=>epoch===getAuthEpoch()&&course===props.offeringId&&scope===authoringScope.value&&g===configImportGeneration&&!creating.value
 try{const text=await f.text();if(!current())return;const validated=validateImportedCodingDraft(text);if(!current())return;codingConfigText.value=JSON.stringify(validated,null,2);toast.success('Validated coding configuration loaded into the draft.')}
 catch(e){if(current())toast.error(e.message||'Unable to read coding configuration.')}
}
function applyAssignmentPreset(preset){Object.assign(createForm,{...preset,mode:'PRACTICE',component_id:'',due_date:''})}
async function reuseAssignment(row){
  if(creating.value||!props.canCreate||!props.isInstructor)return
  if(!window.confirm('Replace the current creation draft with a practice-only copy? No assignment will be published.'))return
  const epoch=getAuthEpoch(),oid=props.offeringId,prior=JSON.stringify(createForm)
  try{const copy=await api.assignments.reusePreview(row.assignment_id,oid)
    if(epoch!==getAuthEpoch()||oid!==props.offeringId||prior!==JSON.stringify(createForm)||creating.value)return
    const {target_offering_id,...fields}=copy
    if(Number(target_offering_id)!==Number(oid))return
    applyAssignmentPreset(fields);toast.success('Practice draft copied. Set a new deadline and review before creating.')
  }catch(e){if(epoch===getAuthEpoch()&&oid===props.offeringId)toast.error(e.message)}
}
async function create(){
  creating.value=true
  try{
    const isCoding=createForm.submission_mode==='CODE_ONLY'
    let coding_config=null
    if(isCoding){try{coding_config=JSON.parse(codingConfigText.value)}catch{throw new Error('Test-case configuration must be valid JSON.')}if(coding_config.assessment_mode&&coding_config.assessment_mode!=='console')validateStructuredDraft(coding_config)}
    await api.assignments.create({...createForm,web_project_mode:createForm.submission_mode==='WEB_PROJECT'?'Y':'N',submission_mode:createForm.submission_mode==='WEB_PROJECT'?'ANY':createForm.submission_mode,component_id:createForm.mode==='PRACTICE'?null:createForm.component_id,practice_max_marks:createForm.mode==='PRACTICE'?createForm.practice_max_marks:null,offering_id:props.offeringId,due_date:createForm.due_date?`${createForm.due_date}:00`:'',coding_config})
    toast.success('Assignment created. Submissions are stored in EduSphere.')
    Object.assign(createForm,{mode:'PRACTICE',component_id:'',assignment_title:'',assignment_description:'',due_date:'',allow_resubmission:'Y',practice_max_marks:10,submission_mode:'ANY'})
    emit('refresh')
  }catch(e){toast.error(e.message)}finally{creating.value=false}
}
async function submit(){
  confirmOpen.value=false
  if(!submitForm.assignment_id)return
  if(codeOnly.value&&(languageLoading.value||!visibleLanguages.value.some(x=>x.code===submitForm.source_language))){toast.error('Assignment languages are not ready. Please reselect the assignment.');return}
  submitting.value=true
  const submittedDraftKey=draftKeyNow.value
  try{
    let payload
    if(submitForm.submission_kind==='FILE'){
      if(!selectedFile.value)throw new Error('Select a file.')
      if(selectedFile.value.size>MAX_SUBMISSION_FILE_BYTES)throw new Error('File limit: 4 MiB.')
      payload=new FormData();payload.append('submission_kind','FILE');payload.append('file',selectedFile.value)
    }else{
      payload={submission_kind:submitForm.submission_kind,submission_text:submitForm.submission_kind==='CODE'?encodeProject(submitForm.source_language,submitForm.submission_text,submitForm.project_files_text):webOnly.value?encodeWebAssignment(webDraft.value):submitForm.submission_text,source_language:submitForm.submission_kind==='CODE'?submitForm.source_language:null}
    }
    const identity=submissionIdentity(submitForm.assignment_id,payload)
    // File metadata alone cannot prove byte identity; keep file retries in-page.
    // Text and code retry receipts survive a browser reload (no source stored).
    const account=String(auth.state.user?.username||'')
    const idempotencyKey=payload instanceof FormData
      ?retryKeyFor(retryRequest,identity)
      :await durableRetryKey(retryRequest,identity,account,Number(submitForm.assignment_id))
    if(payload instanceof FormData)payload.append('idempotency_key',idempotencyKey)
    else payload={...payload,idempotency_key:idempotencyKey}
    const response=await api.assignments.submit(Number(submitForm.assignment_id),payload)
    if(!(payload instanceof FormData))forgetDurableRetry(account,Number(submitForm.assignment_id))
    retryRequest.identity=null;retryRequest.key=null
    toast.success(`Submission stored as version ${response?.submission_version||'new'}.`)
    if(draftTimer)clearTimeout(draftTimer);draftTimer=null;pendingDraft=null
    deleteDraft(submittedDraftKey);restorableDraft.value=null;draftStatus.value='Submitted to EduSphere. Local draft cleared.'
    resetSubmission();emit('refresh')
  }catch(e){toast.error(`${e.message} If the connection timed out, check Submission Recovery before retrying.`)}finally{submitting.value=false}
}
async function runCustom(){
  if(running.value||!codeOnly.value||!submitForm.submission_text.trim()||languageLoading.value||!visibleLanguages.value.some(x=>x.code===submitForm.source_language))return
  running.value=true;runOutput.value=null;debugTrace.value=null
  const current=runContext()
  try{const output=await api.assignments.run(Number(submitForm.assignment_id),{language:submitForm.source_language,code:encodeProject(submitForm.source_language,submitForm.submission_text,submitForm.project_files_text),input:submitForm.custom_input});if(current())runOutput.value=output}
  catch(e){if(current())runOutput.value={status:'unavailable',stderr:e.message,stdout:''}}finally{running.value=false}
}
async function runPublicSample(index){
  const sample=selectedPublicSamples.value[index]
  if(!sample||!codeOnly.value||!submitForm.submission_text.trim()||sampleRunningIndex.value!==null)return
  sampleRunningIndex.value=index
  const current=runContext()
  const results={...sampleRunResults.value}
  delete results[index];sampleRunResults.value=results
  try{
    const result=await api.assignments.run(Number(submitForm.assignment_id),{
      language:submitForm.source_language,
      code:encodeProject(submitForm.source_language,submitForm.submission_text,submitForm.project_files_text),
      input:sample.input})
    if(current())sampleRunResults.value={...sampleRunResults.value,[index]:result}
  }catch(error){if(current())sampleRunResults.value={...sampleRunResults.value,[index]:{status:'unavailable',stdout:'',stderr:error.message}}}
  finally{sampleRunningIndex.value=null}
}
async function runStoredPublicSample(index){
  const sample=storedPublicSamples.value[index]
  const submission=displayedSubmission.value
  if(!sample||!submission||submission.submission_kind!=='CODE'||storedSampleRunningIndex.value!==null)return
  storedSampleRunningIndex.value=index
  const results={...storedSampleResults.value}
  delete results[index];storedSampleResults.value=results
  try{
    const result=await api.assignments.run(Number(storedSampleAssignmentId.value),{
      language:submission.source_language,code:submission.submission_text,input:sample.input})
    storedSampleResults.value={...storedSampleResults.value,[index]:result}
  }catch(error){storedSampleResults.value={...storedSampleResults.value,[index]:{status:'unavailable',stdout:'',stderr:error.message}}}
  finally{storedSampleRunningIndex.value=null}
}
async function debugCustom(breakpoints){
  if(!codeOnly.value||debugging.value||!submitForm.submission_text.trim())return
  debugging.value=true;debugTrace.value=null
  const current=runContext()
  try{
    const result=await api.assignments.run(Number(submitForm.assignment_id),{
      language:submitForm.source_language,
      code:encodeProject(submitForm.source_language,submitForm.submission_text,submitForm.project_files_text),
      input:submitForm.custom_input,debug:true,breakpoints})
    if(current()){runOutput.value=result;debugTrace.value=result}
  }catch(error){if(current())runOutput.value={status:'unavailable',stderr:error.message,stdout:''}}
  finally{debugging.value=false}
}
async function openSubmission(row){
  clearStoredContent();loadingContent.value=true;const generation=contentGeneration,epoch=getAuthEpoch()
  const current=()=>generation===contentGeneration&&epoch===getAuthEpoch()
  try{
    if(row.submission_kind==='LEGACY_URL'&&safeExternalUrl(row.file_url)){window.open(safeExternalUrl(row.file_url),'_blank','noopener,noreferrer');return}
    if(row.submission_kind==='FILE'){
      const blob=await api.assignments.download(Number(row.assignment_id),Number(row.submission_id))
      if(!current())return
      const url=URL.createObjectURL(blob),anchor=document.createElement('a');anchor.href=url;anchor.download=row.submission_file_name||'submission';anchor.click();setTimeout(()=>URL.revokeObjectURL(url),1000);return
    }
    const content=await api.assignments.submissionContent(Number(row.assignment_id),Number(row.submission_id))
    if(!current())return
    displayedSubmission.value=content
    if(displayedSubmission.value?.submission_kind==='CODE'){
      storedSampleAssignmentId.value=Number(row.assignment_id)
      try{await fetchPublicSamples(Number(row.assignment_id))}catch(error){if(current())storedSamplesError.value=error.message}
    }
  }catch(e){if(current())toast.error(e.message)}finally{if(current())loadingContent.value=false}
}
async function saveFeedback(row){
  if(savingRow.value!==null||bulkBusy.value||reviewConflict.value||!validReviewRevision(row.review_revision))return
  const points=row.practice_marks==null||row.practice_marks===''?null:Number(row.practice_marks)
  if(reviewPractice.value&&points!==null&&(!Number.isFinite(points)||points<0||points>Number(reviewMax.value)||Math.abs(points*100-Math.round(points*100))>1e-7)){
    toast.error(`Practice points must be between 0 and ${reviewMax.value}.`);return
  }
  savingRow.value=row.submission_id
  const feedback=String(row.feedback??''),epoch=getAuthEpoch(),generation=reviewGeneration
  const current=()=>epoch===getAuthEpoch()&&generation===reviewGeneration
  try{const result=await api.assignments.feedback(reviewAssignmentId.value,row.submission_id,feedback,points,reviewPractice.value,row.review_revision);if(current()){if(!validReviewRevision(result?.review_revision))throw Error('Review revision unavailable.');row.review_revision=result.review_revision;row.saved_feedback=feedback;toast.success('Course feedback saved. Official marks unchanged.')}}
  catch(e){if(current())handleReviewFailure(e)}finally{if(current())savingRow.value=null}
}
function parseRubricScores(raw){try{const obj=typeof raw==='string'?JSON.parse(raw):(raw||{});return obj&&typeof obj==='object'?obj:{}}catch{return {}}}
function newRubricCriterion(){if(rubricDraft.value.criteria.length>=10)return;const id=nextCriterionId(rubricDraft.value.criteria);rubricDraft.value.criteria.push({id,name:`Criterion ${id.split('_')[1]}`,max_points:1,description:''})}
function closeRubric(){rubricGeneration++;rubricEditing.value=null;rubricDraft.value={criteria:[]};rubricBusy.value=false}
async function configureRubric(assignment){
  if(rubricBusy.value)return
  const g=++rubricGeneration,epoch=getAuthEpoch(),current=()=>g===rubricGeneration&&epoch===getAuthEpoch()
  rubricEditing.value=assignment;rubricSourceId.value='';rubricDraft.value={criteria:[]};rubricBusy.value=true
  try{
    const result=await api.assignments.rubric(assignment.assignment_id)
    if(!current())return
    const max=Number(rubricTargetMax.value||0)
    rubricDraft.value=result?.rubric||{criteria:[{id:'correctness',name:'Correctness',description:'Quality of the submitted solution',max_points:max}]}
  }catch(e){if(current()){rubricEditing.value=null;toast.error(e.message)}}finally{if(current())rubricBusy.value=false}
}
async function copyRubricDraft(){
 if(rubricBusy.value||!rubricEditing.value)return
 const source=reusableSources.value.find(a=>String(a.assignment_id)===String(rubricSourceId.value))
 if(!source)return
 if(!window.confirm('Replace the current rubric draft with criteria from this assignment? Nothing is saved yet.'))return
 const g=++rubricGeneration,epoch=getAuthEpoch(),current=()=>g===rubricGeneration&&epoch===getAuthEpoch()
 rubricBusy.value=true
 try{
  const target=rubricEditing.value.assignment_id
  const result=await api.assignments.rubricReusePreview(source.assignment_id,target)
  if(!current()||rubricEditing.value?.assignment_id!==target||Number(result.target_assignment_id)!==Number(target))return
  rubricDraft.value={criteria:result.rubric.criteria.map(c=>({...c}))}
  toast.success('Rubric criteria copied into draft. Review before saving.')
 }catch(e){if(current())toast.error(e.message)}finally{if(current())rubricBusy.value=false}
}
async function saveRubric(){
  if(!rubricEditing.value||rubricBusy.value||!rubricDraft.value.criteria.length)return
  const id=rubricEditing.value.assignment_id,g=rubricGeneration,epoch=getAuthEpoch(),current=()=>g===rubricGeneration&&epoch===getAuthEpoch()
  const criteria=rubricDraft.value.criteria.map(c=>({...c}))
  rubricBusy.value=true
  try{
    const response=await api.assignments.saveRubric(id,{criteria})
    if(!current())return
    rubricDraft.value=response.rubric
    toast.success('Rubric saved. Criteria are visible to students.');emit('refresh')
  }catch(e){if(current())toast.error(e.message)}finally{if(current())rubricBusy.value=false}
}
async function gradeWithRubric(row){
  if(!reviewRubric.value||savingRow.value!==null||bulkBusy.value||reviewConflict.value||!validReviewRevision(row.review_revision))return
  const preview=rubricScorePreview(reviewRubric.value.criteria,row.rubric_draft)
  if(!preview.valid){toast.error('Enter valid points for every criterion.');return}
  const scores={};for(const c of reviewRubric.value.criteria)scores[c.id]=row.rubric_draft?.[c.id]
  const feedback=String(row.feedback??''),epoch=getAuthEpoch(),generation=reviewGeneration
  savingRow.value=row.submission_id
  try{
    const result=await api.assignments.gradeRubric(reviewAssignmentId.value,row.submission_id,{scores,feedback,expected_revision:row.review_revision})
    if(epoch!==getAuthEpoch()||generation!==reviewGeneration)return
    if(!validReviewRevision(result?.review_revision))throw Error('Review revision unavailable.')
    row.review_revision=result.review_revision;row.saved_feedback=feedback;row.rubric_total=result.rubric_total;row.rubric_scores=JSON.stringify(result.rubric_scores)
    if(reviewPractice.value)row.practice_marks=result.rubric_total
    toast.success('Rubric grade stored in this course; official gradebook unchanged.')
  }catch(e){if(epoch===getAuthEpoch()&&generation===reviewGeneration)handleReviewFailure(e)}finally{if(epoch===getAuthEpoch()&&generation===reviewGeneration)savingRow.value=null}
}
function handleReviewFailure(e){
  if(e.status===409||!e.status||e.status===408||e.status>=500)reviewConflict.value=e.status===409?'Review changed on the server. Your edits are retained. Reload the review before saving again.':'Write outcome may be uncertain. Your edits are retained; reload before another write.'
  toast.error(e.message)
}
async function reloadReview(){
  const row=props.assignments.find(a=>String(a.assignment_id)===String(reviewAssignmentId.value))
  if(row&&window.confirm('Reload current submission reviews? Unsaved edits will be discarded.'))await review(row,true)
}
async function exportReviews(){
 if(!reviewAssignmentId.value||bulkBusy.value||savingRow.value!==null)return
 const id=reviewAssignmentId.value,epoch=getAuthEpoch(),generation=reviewGeneration
 const current=()=>id===reviewAssignmentId.value&&epoch===getAuthEpoch()&&generation===reviewGeneration
 bulkBusy.value=true
 try{const blob=await api.assignments.exportFeedbackCsv(id);if(!current())return;const url=URL.createObjectURL(blob);const a=document.createElement('a');a.href=url;a.download=`assignment-${id}-review.csv`;a.click();setTimeout(()=>URL.revokeObjectURL(url),1000)}catch(e){if(current())toast.error(e.message)}finally{if(current())bulkBusy.value=false}
}
async function importReviews(e){const file=e.target.files?.[0];e.target.value='';if(!file||bulkBusy.value||savingRow.value!==null||!reviewAssignmentId.value||reviewConflict.value)return
  const id=reviewAssignmentId.value,epoch=getAuthEpoch(),generation=reviewGeneration
  const current=()=>id===reviewAssignmentId.value&&epoch===getAuthEpoch()&&generation===reviewGeneration
  if(file.size>65536){toast.error('Review CSV must be at most 64 KiB.');return}
  if(!window.confirm('Apply CSV feedback using the exported review revisions? Older CSV files must be exported again. Nonblank practice_marks may also update practice points when permitted. Official grades will not change. Unsaved review edits will be discarded after a successful import.'))return
  bulkBusy.value=true
  try{const text=await file.text();if(!current())return;const result=await api.assignments.importFeedbackCsv(id,text);if(!current())return;toast.success(`${result.updated} submission feedback row(s) saved.`);const row=props.assignments.find(a=>String(a.assignment_id)===String(id));if(row){bulkBusy.value=false;await review(row,true)}else{reviewConflict.value='CSV applied. Reload the assignment before further writes.'}}catch(e){if(current())handleReviewFailure(e)}finally{if(current())bulkBusy.value=false}
}
const visibleFeedbackCount=computed(()=>reviewDisplayRows.value.filter(r=>String(r.feedback??'')!==String(r.saved_feedback??'')).length)
async function bulkSaveFeedback(){
 if(bulkBusy.value||savingRow.value!==null||!reviewAssignmentId.value||reviewConflict.value)return
 let rows
 try{rows=feedbackChanges(reviewDisplayRows.value,reviewAssignmentId.value)}catch(e){toast.error(e.message);return}
 if(!rows.length||rows.length>100)return
 if(!window.confirm(`Save changed feedback for ${rows.length} submission versions matching your filters (all pages)? No marks will change.`))return
 const id=reviewAssignmentId.value,epoch=getAuthEpoch(),generation=reviewGeneration
 const current=()=>id===reviewAssignmentId.value&&epoch===getAuthEpoch()&&generation===reviewGeneration
 bulkBusy.value=true
 try{
  const result=await api.assignments.bulkFeedback(id,rows)
  if(!current())return
  const saved=new Map(rows.map(r=>[r.submission_id,r.feedback]))
  if(rows.some(r=>!validReviewRevision(result?.review_revisions?.[String(r.submission_id)])))throw Error('Review revisions unavailable.')
  for(const row of reviewRows.value)if(saved.has(Number(row.submission_id))){row.saved_feedback=saved.get(Number(row.submission_id));row.review_revision=result.review_revisions[String(row.submission_id)]}
  toast.success(`${result.updated} feedback rows saved. Marks unchanged.`)
 }catch(e){if(current())handleReviewFailure(e)}finally{if(current())bulkBusy.value=false}
}
async function viewMyHistory(row){
  const generation=++historyGeneration,epoch=getAuthEpoch(),current=()=>generation===historyGeneration&&epoch===getAuthEpoch()
  clearStoredContent();historyLoading.value=true;historyError.value=''
  myHistory.value=[];myHistoryTitle.value='';myHistoryRubric.value=null;myHistoryAssignmentId.value=null;historySampleError.value=''
  try{
    const [data,rubricData]=await Promise.all([api.assignments.submissions(row.assignment_id),api.assignments.rubric(row.assignment_id)])
    if(!current())return
    myHistory.value=Array.isArray(data)?data:(data?.results||data?.items||[])
    myHistoryRubric.value=rubricData?.rubric||null
    myHistoryTitle.value=row.assignment_title||'Assignment';myHistoryPractice.value=row.is_practice==='Y'
    if(row.submission_mode==='CODE_ONLY'){
      myHistoryAssignmentId.value=Number(row.assignment_id)
      try{await fetchPublicSamples(Number(row.assignment_id))}catch(error){if(current())historySampleError.value=error.message}
    }
  }catch(e){if(current())historyError.value=e.message}finally{if(current())historyLoading.value=false}
}
async function review(row,refreshAfterImport=false){
  if((bulkBusy.value&&!refreshAfterImport)||savingRow.value!==null)return
  if(!refreshAfterImport&&reviewConflict.value&&!window.confirm('Leave this review and discard retained edits?'))return
  const generation=++reviewGeneration,epoch=getAuthEpoch(),current=()=>generation===reviewGeneration&&epoch===getAuthEpoch()
  clearStoredContent();reviewLoading.value=true;reviewConflict.value='';reviewError.value='';reviewVersionScope.value='LATEST';reviewSearch.value='';reviewStatus.value='ALL'
  reviewRows.value=[];reviewTitle.value='';reviewRubric.value=null
  reviewAssignmentId.value=row.assignment_id;reviewPractice.value=row.is_practice==='Y';reviewMax.value=row.practice_max_marks
  try{
    const [data,rubricData]=await Promise.all([api.assignments.review(row.assignment_id),api.assignments.rubric(row.assignment_id)])
    if(!current())return
    const rows=Array.isArray(data)?data:(data?.results||data?.items||[])
    if(rows.some(r=>!validReviewRevision(r.review_revision)))throw Error('Review revisions unavailable; refresh the application and backend together.')
    reviewRows.value=rows.map(r=>({...r,saved_feedback:String(r.feedback??''),rubric_draft:parseRubricScores(r.rubric_scores),student_name:rosterByStudentId.value.get(String(r.student_id))?.student_name||'Student name unavailable',admission_no:rosterByStudentId.value.get(String(r.student_id))?.admission_no||'—'}))
    reviewRubric.value=rubricData?.rubric||null
    reviewTitle.value=row.assignment_title||'Assignment'
  }catch(e){if(current())reviewError.value=e.message}finally{if(current())reviewLoading.value=false}
}
let lastReviewLink=''
watch(()=>[props.offeringId,props.assignments,route.query.review_assignment,props.isInstructor],()=>{
 if(!props.isInstructor||auth.state.user?.role!=='INSTRUCTOR')return
 const raw=route.query.review_assignment
 if(!academicId(raw))return
 const row=props.assignments.find(a=>String(a.assignment_id)===raw)
 const key=`${props.offeringId}:${raw}`
 if(!row||key===lastReviewLink||bulkBusy.value||savingRow.value!==null)return
 lastReviewLink=key;review(row)
},{immediate:true})
async function loadInsights(){loadingInsights.value=true;try{const data=await api.assignments.insights(props.offeringId);insights.value=Array.isArray(data)?data:[]}catch(e){toast.error(e.message)}finally{loadingInsights.value=false}}
</script>
<template>
  <div class="atlas-assignments">
    <div class="notice notice-info">Assignments are now submitted and versioned inside EduSphere. Earlier URL-based submissions remain available as historical records. New uploaded files download as attachments.</div>
    <div v-if="isInstructor&&!canCreate&&createBlockedMessage" class="notice notice-info">{{createBlockedMessage}}</div>
    <SectionCard v-if="isInstructor&&canCreate" title="Create an assignment" subtitle="Course-only practice points never enter My Performance; official grading stays separate.">
      <form class="form-grid" @submit.prevent="create">
      <InstructorPresetBar kind="assignment" :value="createForm" @apply="applyAssignmentPreset" />
        <div class="field"><label>Assessment type</label><select v-model="createForm.mode" class="select"><option value="PRACTICE">Practice · course-only points</option><option value="GRADED">Graded · assessment component</option></select></div>
        <div class="field"><label>Submission format</label><select v-model="createForm.submission_mode" class="select"><option value="ANY">Written text or file</option><option value="CODE_ONLY">Coding exercise · suggested marks</option><option value="WEB_PROJECT">Frontend web project · HTML/CSS/JS (manual grading)</option></select></div>
        <div v-if="createForm.mode==='GRADED'" class="field"><label>Assessment component</label><select v-model="createForm.component_id" class="select" required><option disabled value="">Select assessment</option><option v-for="c in assignmentComponents" :key="c.component_id" :value="c.component_id">{{c.component_name}} · {{c.max_marks}} marks</option></select></div>
        <div v-if="createForm.mode==='PRACTICE'" class="field"><label>Practice maximum points</label><input v-model.number="createForm.practice_max_marks" type="number" min="0.01" max="999999.99" step="0.01" class="input" required/></div>
        <div class="field"><label>Due date &amp; time</label><input v-model="createForm.due_date" type="datetime-local" class="input" required/></div>
        <div class="field"><label>Assignment title</label><input v-model="createForm.assignment_title" maxlength="200" class="input" required/></div>
        <div class="field"><label>Resubmissions</label><select v-model="createForm.allow_resubmission" class="select"><option value="Y">Allowed</option><option value="N">Not allowed</option></select></div>
        <div class="field full"><label>Instructions</label><textarea v-model="createForm.assignment_description" class="textarea" rows="3" /></div>
        <div v-if="createForm.submission_mode==='CODE_ONLY'" class="field full coding-template">
          <div class="template-head"><label for="coding-tests">Programming languages and weighted test cases (JSON)</label><div class="toolbar"><button type="button" class="btn btn-soft btn-sm" @click="downloadConfig">Export template</button><button type="button" class="btn btn-soft btn-sm" @click="enableAllCodingLanguages">Enable all 10 languages</button><label class="btn btn-soft btn-sm" for="import-coding-tests">Import JSON</label><input id="import-coding-tests" type="file" accept=".json,application/json" class="visually-hidden" @change="importConfig"/></div></div>
          <StructuredAssessmentWizard :key="authoringScope" v-model="codingConfigText"/><p class="help">Experimental structured modes can be configured in JSON: assessment_mode python_function with function_signature (name, parameters), or sqlite_select. Select Python only and use exact JSON cases. Do not publish until native acceptance and operator activation.</p><textarea id="coding-tests" v-model="codingConfigText" rows="10" spellcheck="false" class="textarea code-box" required />
          <small>All ten Docker judge languages are enabled by default for new coding assignments. You can remove languages from JSON to restrict an assignment. Existing assignments retain their saved allowed-language configuration. Hidden tests are saved server-side and never returned to student APIs. Add optional accepted_outputs (array of strings) or comparison: tokens, unordered_tokens or numeric (absolute_tolerance and relative_tolerance) for flexible output validation. Official marks remain instructor-reviewed. Updating test cases is blocked after submissions begin.</small>
        </div>
        <div class="field full"><button type="submit" class="btn btn-primary" :disabled="creating">{{creating?'Creating…':'Create assignment'}}</button></div>
      </form>
    </SectionCard>

    <div v-if="isStudent&&!canSubmit&&submitBlockedMessage" class="notice notice-info">{{submitBlockedMessage}}</div>
    <SectionCard v-if="isStudent&&canSubmit&&assignments.length" title="Submit your work" subtitle="Your work is saved in Oracle. Each resubmission creates a separate version.">
      <form class="form-grid" @submit.prevent="confirmOpen=true">
        <div class="field full"><label>Assignment</label><select v-model="submitForm.assignment_id" class="select" required :disabled="submitting" @change="chooseAssignment"><option disabled value="">Select assignment</option><option v-for="a in assignments" :key="a.assignment_id" :value="a.assignment_id">{{a.assignment_title}} · {{a.web_project_mode==='Y'?'Web project':a.submission_mode==='CODE_ONLY'?'Coding':'Written / File'}}</option></select></div>
        <div v-if="studentRubric&&!codeOnly" class="field full rubric-panel"><strong>Grading rubric · {{studentRubric.max_points}} points</strong><ul><li v-for="c in studentRubric.criteria" :key="c.id">{{c.name}} · {{c.max_points}} pts <small>{{c.description}}</small></li></ul></div>
        <div v-if="selectedAssignment" class="field full"><div class="submission-format" v-if="!codeOnly&&!webOnly"><label><input v-model="submitForm.submission_kind" type="radio" value="TEXT"/> Write in EduSphere</label><label><input v-model="submitForm.submission_kind" type="radio" value="FILE"/> Upload a file</label></div><div v-else-if="codeOnly" class="notice notice-info">Coding assignment · choose a supported language and run your code with custom input before submitting.</div><div v-else class="notice notice-info">HTML/CSS/JavaScript project · manually reviewed with course rubric. TypeScript/React source can be submitted separately through the file-upload workflow of a written/file assignment.</div></div>
        <div v-if="selectedAssignment&&submitForm.submission_kind==='FILE'" class="field full"><label>Upload file · 4 MiB maximum</label><input ref="fileInput" type="file" accept=".pdf,.txt,.md,.csv,.json,.docx,.odt,.py,.c,.h,.cpp,.hpp,.java,.js,.mjs,.html,.htm,.css,.ts,.tsx,.jsx,.zip,.go,.rb,.php,.pl,.ipynb" class="input" required @change="chooseFile"/><small>Files are stored in Oracle, never executed by the LMS. Supported web project files include HTML, CSS, JavaScript, TypeScript, JSX, TSX and ZIP (4 MiB per file). Frontend project files are reviewed manually, not automatically graded.</small><RouterLink class="btn btn-soft btn-sm" to="/web-studio">Open Web Studio to create an HTML/CSS/JS project</RouterLink></div>
        <section v-if="isStudent&&selectedAssignment&&submitForm.submission_kind!=='FILE'" class="assignment-draft-tools field full" aria-label="Browser draft recovery">
          <div class="toolbar"><strong>Unsubmitted browser draft</strong><span class="muted" role="status" aria-live="polite">{{draftStatus||'Changes save after you type.'}}</span></div>
          <div class="toolbar"><button type="button" class="btn btn-soft btn-sm" @click="saveDraftNow">Save draft now</button><button v-if="restorableDraft" type="button" class="btn btn-primary btn-sm" @click="restoreAssignmentDraft">Restore saved draft</button><button v-if="restorableDraft" type="button" class="btn btn-soft btn-sm" @click="discardAssignmentDraft">Discard saved copy</button><label class="assignment-device-opt"><input v-model="draftDevice" type="checkbox"/> Keep on this device after closing the browser</label></div>
          <small>By default, drafts last for this browser tab/session; device saving is optional. Drafts are stored locally, not submitted or graded. Avoid device saving on shared computers.</small>
        </section>
        <template v-if="selectedAssignment&&submitForm.submission_kind!=='FILE'">
          <div v-if="codeOnly" class="coding-assignment-workspace field full" aria-label="Coding assignment question and editor">
            <aside class="coding-question-pane" aria-label="Coding assignment question">
              <div class="coding-pane-heading"><strong>QUESTION · {{selectedAssignment.assignment_title}}</strong><small>{{selectedAssignment.is_practice==='Y'?'Practice assignment':'Graded assignment'}}</small></div>
              <p class="coding-question-description">{{selectedAssignment.assignment_description?.trim()||'No written instructions were added. Review the published sample tests and assignment title.'}}</p>
              <div class="coding-question-meta"><strong>Due</strong><span>{{selectedAssignment.due_date||'Not set'}}</span><strong>Resubmissions</strong><span>{{selectedAssignment.allow_resubmission==='Y'?'Allowed':'Not allowed'}}</span></div>
              <div v-if="studentRubric" class="rubric-panel"><strong>Grading rubric · {{studentRubric.max_points}} points</strong><ul><li v-for="c in studentRubric.criteria" :key="c.id">{{c.name}} · {{c.max_points}} pts <small>{{c.description}}</small></li></ul></div>
              <section class="public-sample-section" aria-label="Published examples">
                <strong>Public sample test cases</strong>
                <p class="muted">Hidden grading tests are never shown. Running an example does not submit or change your marks. Only instructor-published examples appear here.</p>
                <p v-if="sampleLoadError" role="alert" class="notice notice-error">{{sampleLoadError}}</p>
                <p v-else-if="!selectedPublicSamples.length" class="muted">No public sample cases were published.</p>
                <div v-for="(sample,index) in selectedPublicSamples" :key="index" class="sample-case">
                  <strong>Example {{index+1}}</strong>
                  <div class="sample-columns"><div><label>Input</label><pre class="sample-output">{{sample.input||'(empty input)'}}</pre></div><div><label>Expected output</label><pre class="sample-output">{{sample.expected_output||'(empty output)'}}</pre><details v-if="sample.accepted_outputs?.length"><summary>Other accepted outputs</summary><pre v-for="(output,i) in sample.accepted_outputs" :key="i" class="sample-output">{{output||'(empty output)'}}</pre></details><small v-if="sample.comparison">{{comparisonLabels[sample.comparison]}}<template v-if="sample.comparison==='numeric'"> · absolute {{sample.absolute_tolerance??0.000001}}, relative {{sample.relative_tolerance??0.000001}}</template></small></div></div>
                  <button type="button" class="btn btn-soft btn-sm" :disabled="sampleRunningIndex!==null||!submitForm.submission_text.trim()||languageLoading" @click="runPublicSample(index)">{{sampleRunningIndex===index?'Running…':'Run my code on sample'}}</button>
                  <template v-if="sampleRunResults[index]"><div class="sample-columns"><div><label>My code output</label><pre class="sample-output">{{sampleRunResults[index].stdout||'(no output)'}}</pre></div><div><label>Result</label><div class="notice" :class="samplePasses(sampleRunResults[index],sample)?'notice-success':'notice-error'">{{sampleVerdict(sampleRunResults[index],sample)}}</div><pre v-if="sampleRunResults[index].stderr" class="sample-output">{{sampleRunResults[index].stderr}}</pre></div></div></template>
                </div>
              </section>
            </aside>
            <section class="coding-editor-pane" aria-label="Coding assignment source editor">
              <div class="coding-pane-heading"><strong>CODE EDITOR</strong><small>{{assessmentMode==='sqlite_select'?'SQL assessment · one read-only query':['python_function','ruby_function'].includes(assessmentMode)?'Function assessment · one source file':'Instructor controls which programming languages are allowed here.'}}</small></div>
              <div class="field"><label for="assignment-programming-language">Programming language</label><select id="assignment-programming-language" v-model="submitForm.source_language" class="select" :disabled="languageLoading||!visibleLanguages.length"><option v-for="l in visibleLanguages" :key="l.code" :value="l.code">{{l.label||l.code}}</option></select><small v-if="languageLoading">Loading languages enabled for this assignment…</small><small v-if="languageError" role="alert">{{languageError}}</small><small v-if="!languageLoading&&visibleLanguages.length">{{visibleLanguages.length}} language(s) enabled for this assignment.</small><div class="toolbar"><button type="button" class="btn btn-soft btn-sm" @click="insertStarter">Insert starter</button><button type="button" class="btn btn-soft btn-sm" @click="showSyntaxPreview=!showSyntaxPreview">{{showSyntaxPreview?'Hide':'Show'}} syntax preview</button></div></div>
              <div v-if="['python_function','ruby_function'].includes(assessmentMode)" class="notice">Implement {{functionSignature?.name}}({{functionSignature?.parameters?.join(', ')}}), returning a JSON-compatible value. Use one source file.</div><div v-if="assessmentMode==='sqlite_select'" class="notice">Enter one SQLite SELECT query (Python carrier). Use one source file and a JSON table fixture for custom input.</div><div class="field"><label>Project source files</label>
                <template v-if="assessmentMode!=='console'"><label for="structured-assignment-source">{{assessmentMode==='sqlite_select'?'SQLite SELECT query':'Function source'}}</label><textarea id="structured-assignment-source" v-model="submitForm.submission_text" class="textarea code-box" rows="12" maxlength="12000" spellcheck="false" :disabled="languageLoading||!visibleLanguages.length"/><p v-if="submitForm.project_files_text.trim()!=='{}'" role="alert">Structured assessments cannot include helper files. <button type="button" class="btn btn-soft btn-sm" @click="windowConfirmRemoveHelpers">Remove helper files</button></p><button type="button" class="btn btn-secondary" :disabled="running||languageLoading||!visibleLanguages.length" @click="runCustom">Run custom example</button></template><StudioProjectEditor v-else fullscreen-status="Coding assignment: exiting editor does not submit your answer. Return to assignment form to submit." :diagnostics="compilerMessages" v-model="submitForm.submission_text" v-model:files-text="submitForm.project_files_text"
                  :language="submitForm.source_language" :trace="debugTrace" :busy="running" :debug-busy="debugging"
                  :disabled="languageLoading||!visibleLanguages.length" @run="runCustom" @debug="debugCustom"/>
              </div>
              <div v-if="showSyntaxPreview&&assessmentMode==='console'" class="field"><label>Read-only syntax preview (first 4,000 characters)</label><pre class="output-panel highlighted-source"><span v-for="(token,i) in syntaxTokens" :key="i" :class="`token-${token.kind}`">{{token.text}}</span></pre></div>
              <div class="field"><label for="assignment-stdin">{{assessmentMode==='sqlite_select'?'Custom table fixture (JSON)':['python_function','ruby_function'].includes(assessmentMode)?'Custom positional arguments (JSON)':'Custom standard input'}}</label><textarea id="assignment-stdin" v-model="submitForm.custom_input" class="textarea code-box" rows="3" maxlength="4096"/><SqlFixtureBuilder v-if="assessmentMode==='sqlite_select'" v-model="submitForm.custom_input"/><small>A test run doesn't submit your work.</small></div>
              <div v-if="runOutput" class="field" aria-live="polite">
                <strong>Execution: {{runOutput.status}}</strong><small v-if="runOutput.execution_time_ms!=null"> · {{runOutput.execution_time_ms}} ms</small>
                <label>Standard output</label><pre class="output-panel">{{runOutput.stdout||'(no output)'}}</pre>
                <div v-if="runOutput.plot_png_b64" class="output-panel"><strong>Saved plot.png</strong><img :src="`data:image/png;base64,${runOutput.plot_png_b64}`" alt="Generated Python chart" style="max-width:100%;max-height:520px;display:block;margin-top:8px" /></div>
                <template v-if="runOutput.stderr"><label>Compiler/runtime diagnostics</label><pre class="output-panel" role="status">{{runOutput.stderr}}</pre><ul v-if="compilerMessages.length" class="compiler-message-list"><li v-for="(message,i) in compilerMessages" :key="i"><strong>{{message.line?`Line ${message.line}`:'Diagnostic'}}</strong> · {{message.message}}</li></ul></template>
              </div>
            </section>
          </div>
          <div v-else-if="webOnly" class="field full"><WebAssignmentEditor v-model="webDraft"/></div>
          <div v-else class="field full"><label>Written answer</label><textarea v-model="submitForm.submission_text" class="textarea code-box" rows="8" maxlength="40000" spellcheck="false" required/><small>Saved in Oracle</small></div>
        </template>
        <div v-if="isStudent&&selectedAssignment" class="field full"><RouterLink class="btn btn-soft btn-sm" :to="`/student/recovery?kind=assignment&id=${submitForm.assignment_id}`">Check previous server submission receipt</RouterLink><small class="help">If an upload times out, check the server record before retrying. Browser drafts are not submission receipts.</small></div>
        <div v-if="selectedAssignment" class="field full"><button class="btn btn-primary" type="submit" :disabled="submitting||(codeOnly&&(languageLoading||!visibleLanguages.length))">{{submitting?'Saving…':'Review & submit to EduSphere'}}</button></div>
      </form>
    </SectionCard>

    <SectionCard title="Assignments"><div class="form-grid form-grid-3"><label class="field">Find assignment<input v-model="activitySearch" type="search" class="input" /></label><label class="field">Assessment type<select v-model="activityKind" class="select"><option value="ALL">All</option><option value="PRACTICE">Practice</option><option value="GRADED">Graded</option></select></label><label class="field">Format<select v-model="activityFormat" class="select"><option value="ALL">All</option><option value="ANY">Text / file</option><option value="CODE_ONLY">Coding</option><option value="WEB_PROJECT">Web project</option></select></label></div><p class="help" role="status">{{filteredAssignments.length}} of {{assignments.length}} assignments</p><DataTable :rows="filteredAssignments" :searchable="false" :columns="[{key:'assignment_title',label:'Assignment'},{key:'is_practice',label:'Type'},{key:'submission_mode',label:'Submission'},{key:'due_date',label:'Due',type:'datetime'},{key:'allow_resubmission',label:'Resubmission'}]"><template #cell-is_practice="{value}">{{value==='Y'?'Practice':'Graded'}}</template><template #cell-submission_mode="{row}">{{row.web_project_mode==='Y'?'Frontend web project':row.submission_mode==='CODE_ONLY'?'Coding':'Text / file'}}</template><template #cell-allow_resubmission="{value}"><StatusBadge :value="value"/></template><template #actions="{row}"><template v-if="isInstructor"><button v-if="canCreate&&row.submission_mode!=='CODE_ONLY'" class="btn btn-soft btn-sm" type="button" @click="reuseAssignment(row)">Reuse as practice draft</button><button class="btn btn-soft btn-sm" @click="review(row)">Review</button><button class="btn btn-soft btn-sm" @click="configureRubric(row)">Rubric</button><button v-if="row.submission_mode==='CODE_ONLY'" class="btn btn-soft btn-sm" @click="editCodingAssignment(row)">Coding languages / tests</button><button v-if="row.submission_mode==='CODE_ONLY'" class="btn btn-soft btn-sm" @click="openReferencePreflight(row)">Verify coding tests</button></template><button v-else-if="isStudent" class="btn btn-soft btn-sm" @click="viewMyHistory(row)">My submissions</button></template></DataTable></SectionCard>
    <SectionCard v-if="isInstructor&&managingCodingAssignment" :title="`Configure coding assignment — ${managingCodingAssignment.assignment_title}`" subtitle="Only instructors assigned to this course can change allowed languages or tests. The backend blocks changes after the first submission.">
      <div class="field"><label for="manage-assignment-languages">Allowed languages and hidden grading tests (JSON)</label><textarea id="manage-assignment-languages" v-model="codingUpdateText" rows="12" class="textarea code-box" spellcheck="false" maxlength="128000" /></div>
      <div class="toolbar"><button type="button" class="btn btn-soft" :disabled="codingUpdateBusy" @click="enableAllExistingCodingLanguages">Enable all ten languages</button><button type="button" class="btn btn-primary" :disabled="codingUpdateBusy" @click="saveExistingCodingLanguages">{{codingUpdateBusy?'Saving…':'Save configuration'}}</button><button type="button" class="btn btn-soft" @click="managingCodingAssignment=null">Cancel</button></div>
      <p class="muted">New language options are visible to students only after this server-approved update. Existing submissions and official marks are not changed here. Do not remove any test cases accidentally.</p>
    </SectionCard>
    <SectionCard v-if="isInstructor&&referenceAssignment" :title="`Verify coding tests — ${referenceAssignment.assignment_title}`" subtitle="Dry-run your own reference solution against every configured test case. Source is not saved and no student marks are changed.">
      <div class="field"><label>Language</label><select v-model="referenceLanguage" class="select"><option v-for="language in referenceLanguages" :key="language" :value="language">{{language}}</option></select></div>
      <div class="field"><label>Instructor reference source code</label><textarea v-model="referenceCode" rows="12" class="textarea code-box" spellcheck="false" maxlength="40000" /></div>
      <div class="toolbar"><button class="btn btn-primary" type="button" :disabled="referenceBusy||!referenceCode.trim()" @click="checkReference">{{referenceBusy?'Checking…':'Run complete test suite'}}</button><button type="button" class="btn btn-soft" @click="closeReference">Close</button></div>
      <div v-if="referenceResult" class="notice" :class="referenceResult.all_passed?'notice-success':'notice-error'" role="status"><strong>{{referenceResult.all_passed?'All tests passed':'Reference solution failed some tests'}}</strong> · {{referenceResult.weighted_percent}}% · {{referenceResult.summary}} <small>No submissions or marks were modified.</small></div><p v-if="referenceResult?.configuration_readiness?.conflicting_exact_case_groups?.length" role="alert" class="notice notice-error">Some cases repeat an input with conflicting exact expected results. Review the private configuration before publication.</p><p v-if="referenceResult?.configuration_readiness?.dominant_case" role="status" class="help">One test contributes more than half of the total grading weight. Review the intended partial-credit policy.</p><p v-if="referenceResult?.configuration_readiness" class="help">Distinct inputs: {{referenceResult.configuration_readiness.distinct_input_count}} · Public weight: {{referenceResult.configuration_readiness.public_weight}} · Hidden weight: {{referenceResult.configuration_readiness.hidden_weight}}</p><p v-if="referenceResult?.configuration_readiness?.public_cases===0" class="help">No public examples are configured.</p><div v-if="referenceResult?.diagnostics_available" class="table-wrap" tabindex="0" aria-label="Private reference case diagnostics"><table class="table"><caption>Instructor-only reference test diagnostics</caption><thead><tr><th>Case</th><th>Visibility</th><th>Outcome</th><th>Earned weight</th></tr></thead><tbody><tr v-for="row in referenceResult.case_results" :key="row.case_number"><td>{{row.case_number}}</td><td>{{row.hidden?'Hidden':'Public'}}</td><td>{{row.outcome}}</td><td>{{row.earned_weight}} / {{row.weight}}</td></tr></tbody></table></div>
    </SectionCard>
    <SectionCard v-if="isInstructor&&rubricEditing" :title="`Rubric editor — ${rubricEditing.assignment_title}`" subtitle="Define transparent criteria before the first submission. Criteria must sum to the assignment maximum; rubric scoring never changes official grades automatically.">
      <div v-if="reusableSources.length" class="toolbar"><label>Reuse an existing course rubric<select v-model="rubricSourceId" class="select" :disabled="rubricBusy"><option value="">Choose assignment</option><option v-for="a in reusableSources" :key="a.assignment_id" :value="String(a.assignment_id)">{{a.assignment_title}}</option></select></label><button class="btn btn-soft" type="button" :disabled="rubricBusy||!rubricSourceId" @click="copyRubricDraft">Copy criteria to draft</button><small>Only matching total points are supported. Saving still requires the normal pre-submission checks.</small></div>
      <div v-for="(criterion,i) in rubricDraft.criteria" :key="i" class="rubric-field">
        <label>Criterion ID<input v-model="criterion.id" :disabled="rubricBusy" class="input" maxlength="32" placeholder="correctness" /></label>
        <label>Criterion name<input v-model="criterion.name" :disabled="rubricBusy" class="input" maxlength="80" placeholder="Correctness" /></label>
        <label>Maximum points<input v-model.number="criterion.max_points" :disabled="rubricBusy" class="input" type="number" min="0.01" max="1000" step="0.01" /></label>
        <label>Description<input v-model="criterion.description" :disabled="rubricBusy" class="input" maxlength="300" placeholder="What earns full marks" /></label>
        <button class="btn btn-soft btn-sm" type="button" :disabled="rubricBusy||rubricDraft.criteria.length<=1" @click="rubricDraft.criteria.splice(i,1)">Remove</button>
      </div>
      <div class="toolbar"><span>Current rubric total: <strong>{{rubricMaximum}}</strong> / {{rubricTargetMax??'Unavailable'}}</span><button type="button" class="btn btn-soft" :disabled="rubricBusy||rubricDraft.criteria.length>=10" @click="newRubricCriterion">Add criterion</button><button type="button" class="btn btn-primary" :disabled="rubricBusy||!rubricDraft.criteria.length" @click="saveRubric">{{rubricBusy?'Saving…':'Save rubric'}}</button><button type="button" class="btn btn-soft" :disabled="rubricBusy" @click="closeRubric">Close</button></div>
    </SectionCard>
    <SectionCard v-if="isInstructor" title="Assignment analytics" subtitle="Live course-only counts and auto-grading summaries; no extra schema tables."><button class="btn btn-soft" :disabled="loadingInsights" @click="loadInsights">{{loadingInsights?'Loading…':'Refresh course insights'}}</button><DataTable v-if="insights.length" :rows="insights" :columns="[{key:'assignment_title',label:'Assignment'},{key:'students_submitted',label:'Students'},{key:'submission_versions',label:'Versions'},{key:'code_versions',label:'Coding'},{key:'auto_graded',label:'Auto graded'},{key:'avg_auto_marks',label:'Average auto mark'}]"/></SectionCard>
    <p v-if="historyLoading" role="status">Loading submission history…</p><p v-if="historyError" role="alert" class="notice notice-error">{{historyError}}</p>
    <SectionCard v-if="isStudent&&myHistoryTitle" :title="`My submissions — ${myHistoryTitle}`" subtitle="Practice points remain in this course and do not affect My Performance or GPA."><DataTable :rows="myHistory" :columns="[{key:'submission_id',label:'Submission ID'},{key:'submission_version',label:'Version'},{key:'submitted_at',label:'Submitted',type:'datetime'},{key:'submission_kind',label:'Format'},{key:'submission_status',label:'Status'},...(myHistoryPractice?[{key:'practice_marks',label:'Practice points'},{key:'auto_feedback',label:'Automatic verdicts'}]:[]),{key:'rubric_total',label:'Rubric score'},{key:'feedback',label:'Feedback'}]"><template #cell-auto_feedback="{value}"><VerdictBreakdown :note="value"/></template><template #cell-practice_marks="{row}">{{row.practice_marks==null?'Not marked':`${row.practice_marks} / ${row.practice_max_marks}`}}</template><template #cell-rubric_total="{row}"><span v-if="row.rubric_total==null">Not graded</span><details v-else><summary>{{row.rubric_total}} / {{myHistoryRubric?.max_points||'?'}}</summary><ul><li v-for="criterion in myHistoryRubric?.criteria||[]" :key="criterion.id">{{criterion.name}}: {{parseRubricScores(row.rubric_scores)[criterion.id]??'—'}} / {{criterion.max_points}}</li></ul></details></template><template #actions="{row}"><button class="btn btn-soft btn-sm" :disabled="loadingContent" @click="openSubmission(row)">{{row.submission_kind==='FILE'?'Download':'View work'}}</button></template></DataTable><AssignmentVersionCompare :rows="myHistory" :assignment-id="myHistory[0]?.assignment_id" /></SectionCard>
    <SectionCard v-if="isStudent&&myHistoryTitle&&myHistoryAssignmentId" title="Public examples for this coding assignment" subtitle="Only published sample inputs and expected outputs are visible. Open a submission and run its saved code to see actual output.">
      <p v-if="historySampleError" role="alert" class="notice notice-error">{{historySampleError}}</p>
      <p v-else-if="!historyPublicSamples.length" class="muted">No public sample tests are available.</p>
      <div v-for="(sample,index) in historyPublicSamples" :key="index" class="sample-case"><strong>Sample {{index+1}}</strong><div class="sample-columns"><div><label>Input</label><pre class="sample-output">{{sample.input||'(empty input)'}}</pre></div><div><label>Expected output</label><pre class="sample-output">{{sample.expected_output||'(empty output)'}}</pre><details v-if="sample.accepted_outputs?.length"><summary>Other accepted outputs</summary><pre v-for="(output,i) in sample.accepted_outputs" :key="i" class="sample-output">{{output||'(empty output)'}}</pre></details><small v-if="sample.comparison">{{comparisonLabels[sample.comparison]}}<template v-if="sample.comparison==='numeric'"> · absolute {{sample.absolute_tolerance??0.000001}}, relative {{sample.relative_tolerance??0.000001}}</template></small></div></div></div>
    </SectionCard>
    <p v-if="reviewLoading" role="status">Loading assignment review…</p><p v-if="reviewError" role="alert" class="notice notice-error">{{reviewError}}</p>
    <SectionCard v-if="isInstructor&&(reviewRows.length||reviewTitle)" :title="`Submissions — ${reviewTitle}`" subtitle="Feedback and rubric scores stay in the course; official marks are not updated here. CSV imports require a current exported review revision.">
      <p v-if="reviewConflict" role="alert" class="notice notice-error">{{reviewConflict}}</p><div class="toolbar" style="margin-bottom:.8rem"><button class="btn btn-soft" :disabled="bulkBusy||savingRow!==null" @click="reloadReview">Reload reviews</button><button class="btn btn-soft" :disabled="bulkBusy||savingRow!==null" @click="exportReviews">Export review CSV</button><label class="btn btn-soft" :class="{'disabled':bulkBusy}">Import edited CSV<input class="visually-hidden" type="file" accept=".csv,text/csv" :disabled="bulkBusy||savingRow!==null||!!reviewConflict" @change="importReviews" /></label><button class="btn btn-primary" :disabled="bulkBusy||savingRow!==null||!!reviewConflict||!visibleFeedbackCount||visibleFeedbackCount>100" @click="bulkSaveFeedback">Save {{visibleFeedbackCount}} changed matching feedback rows</button><small v-if="visibleFeedbackCount>100">Filter to at most 100 changed rows.</small></div>
      <div class="form-grid form-grid-3" style="margin-bottom:12px">
        <div class="field"><label for="phase14-review-search">Find student or submission</label><input id="phase14-review-search" v-model="reviewSearch" class="input" placeholder="Search student or submission ID" /></div>
        <div class="field"><label for="phase14-review-state">Submission status</label><select id="phase14-review-state" v-model="reviewStatus" class="select"><option value="ALL">All statuses</option><option v-for="state in reviewStatuses" :key="state" :value="state">{{state.replaceAll('_',' ')}}</option></select></div>
        <div class="field"><label for="phase52-version-scope">Version scope</label><select id="phase52-version-scope" v-model="reviewVersionScope" class="select"><option value="ALL">All saved versions</option><option value="LATEST">Latest version per student</option></select></div>
        <div class="field"><label>Visible submissions</label><p class="help">{{reviewDisplayRows.length}} of {{reviewRows.length}} saved versions · {{reviewLatest.length}} students. Bulk save applies only to changed feedback matching these filters across all table pages. Practice points and rubric scores must be saved individually.</p></div>
      </div>
      <DataTable :rows="reviewDisplayRows" :searchable="false" :columns="[{key:'student_name',label:'Student'},{key:'submission_version',label:'Version'},{key:'submission_kind',label:'Format'},{key:'auto_marks',label:'Suggested marks'},{key:'auto_feedback',label:'Automatic verdicts'},{key:'submission_status',label:'Status'},...(reviewRubric?[{key:'rubric_scores',label:'Rubric grading'}]:reviewPractice?[{key:'practice_marks',label:'Practice points'}]:[]),{key:'feedback',label:'Feedback'}]">
        <template #cell-auto_feedback="{value}"><VerdictBreakdown :note="value"/></template><template #cell-submission_status="{value}"><StatusBadge :value="value"/></template>
        <template #cell-practice_marks="{row}"><div class="field"><label :for="`practice-mark-${row.submission_id}`">Out of {{reviewMax}}</label><input :id="`practice-mark-${row.submission_id}`" v-model="row.practice_marks" :disabled="bulkBusy||savingRow!==null" type="number" min="0" :max="reviewMax" step="0.01" class="input" placeholder="Not marked"/></div></template>
        <template #cell-rubric_scores="{row}"><div class="rubric-score"><label v-for="criterion in reviewRubric?.criteria||[]" :key="criterion.id">{{criterion.name}} / {{criterion.max_points}}<input v-model.number="row.rubric_draft[criterion.id]" :disabled="bulkBusy||savingRow!==null" type="number" min="0" :max="criterion.max_points" step="0.01" class="input" /></label><strong v-if="row.rubric_total!=null">Current: {{row.rubric_total}} / {{reviewRubric?.max_points}}</strong><small v-if="rubricScorePreview(reviewRubric.criteria,row.rubric_draft).valid">Draft total: {{rubricScorePreview(reviewRubric.criteria,row.rubric_draft).total}} / {{reviewRubric.max_points}}</small><small v-else>Enter valid points for every criterion.</small></div></template>
        <template #cell-feedback="{row}"><div class="field"><input v-model="row.feedback" :disabled="bulkBusy||savingRow!==null" class="input" maxlength="1000" placeholder="Feedback to student"/><select class="select" aria-label="Add feedback suggestion" :disabled="bulkBusy||savingRow!==null" @change="appendReviewSuggestion(row,$event.target.value);$event.target.value=''" ><option value="">Insert feedback starter</option><option v-for="suggestion in reviewSuggestions" :key="suggestion" :value="suggestion">{{suggestion}}</option></select><button class="btn btn-soft btn-sm" :disabled="savingRow!==null||bulkBusy||!!reviewConflict||!validReviewRevision(row.review_revision)" @click="reviewRubric?gradeWithRubric(row):saveFeedback(row)">{{savingRow===row.submission_id?'Saving…':reviewRubric?'Save rubric grade':'Save feedback'}}</button></div></template>
        <template #actions="{row}"><button class="btn btn-soft btn-sm" @click="openSubmission(row)">{{row.submission_kind==='FILE'?'Download':'View work'}}</button></template>
      </DataTable>
      <LatePenaltyPreview :rows="reviewRows" :assignment-id="reviewAssignmentId" /><AssignmentVersionCompare :rows="reviewRows" :assignment-id="reviewAssignmentId" is-instructor />
    </SectionCard>
    <SectionCard v-if="displayedSubmission" title="Stored submission"><p>{{displayedSubmission.submission_kind}} · {{displayedSubmission.source_language||'Written answer'}}</p><WebAssignmentEditor v-if="storedWebProject" :key="displayedSubmission.submission_id" :model-value="storedWebProject" readonly/><pre v-else class="output-panel long-output">{{displayedProject?.main??displayedSubmission.submission_text}}</pre><div v-if="displayedHelperFiles.length" class="project-file-review"><strong>Helper files saved with this version</strong><div v-for="[filename,source] in displayedHelperFiles" :key="filename"><strong>{{filename}}</strong><pre class="output-panel long-output">{{source}}</pre></div></div>
      <div v-if="isStudent&&displayedSubmission.submission_kind==='CODE'" class="stored-samples">
        <h3>Check your submitted code against public samples</h3>
        <p class="muted">The saved code is executed again when you click Run. This is a preview, not the original grading log, and it never reveals hidden tests or changes marks.</p>
        <p v-if="storedSamplesError" role="alert" class="notice notice-error">{{storedSamplesError}}</p>
        <p v-else-if="!storedPublicSamples.length" class="muted">No public sample tests have been published.</p>
        <div v-for="(sample,index) in storedPublicSamples" :key="index" class="sample-case">
          <strong>Sample {{index+1}}</strong>
          <div class="sample-columns"><div><label>Sample input</label><pre class="sample-output">{{sample.input||'(empty input)'}}</pre></div><div><label>Expected output</label><pre class="sample-output">{{sample.expected_output||'(empty output)'}}</pre><details v-if="sample.accepted_outputs?.length"><summary>Other accepted outputs</summary><pre v-for="(output,i) in sample.accepted_outputs" :key="i" class="sample-output">{{output||'(empty output)'}}</pre></details><small v-if="sample.comparison">{{comparisonLabels[sample.comparison]}}<template v-if="sample.comparison==='numeric'"> · absolute {{sample.absolute_tolerance??0.000001}}, relative {{sample.relative_tolerance??0.000001}}</template></small></div></div>
          <button type="button" class="btn btn-soft btn-sm" :disabled="storedSampleRunningIndex!==null" @click="runStoredPublicSample(index)">{{storedSampleRunningIndex===index?'Running…':'Run saved code on sample'}}</button>
          <div v-if="storedSampleResults[index]" class="sample-columns"><div><label>My submitted code output</label><pre class="sample-output">{{storedSampleResults[index].stdout||'(no output)'}}</pre></div><div><label>Execution result</label><div class="notice" :class="samplePasses(storedSampleResults[index],sample)?'notice-success':'notice-error'">{{sampleVerdict(storedSampleResults[index],sample)}}</div><pre v-if="storedSampleResults[index].stderr" class="sample-output">{{storedSampleResults[index].stderr}}</pre></div></div>
        </div>
      </div>
      <button class="btn btn-soft btn-sm" @click="clearStoredContent">Close</button></SectionCard>
    <ConfirmDialog :open="confirmOpen" title="Submit assignment?" message="Your text, source code or uploaded file will be stored as a new version in EduSphere's database." confirm-label="Save submission" :busy="submitting" @cancel="confirmOpen=false" @confirm="submit"/>
  </div>
</template>
<style scoped>
.public-sample-section,.stored-samples{margin:1rem 0}.public-sample-section>p,.stored-samples>p{margin:.4rem 0 .8rem}.sample-case{border:1px solid var(--border-color,#cbd5e1);border-radius:.7rem;padding:.85rem;margin:.7rem 0;display:grid;gap:.7rem}.sample-columns{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:.75rem}.sample-columns>div{min-width:0}.sample-output{background:#111c2b;color:#d3e8df;padding:.85rem;border-radius:.55rem;white-space:pre-wrap;overflow-wrap:anywhere;max-height:12rem;overflow:auto;font-family:ui-monospace,SFMono-Regular,Consolas,monospace;font-size:.88rem;margin:.4rem 0}.sample-case .btn{justify-self:start}@media(max-width:650px){.sample-columns{grid-template-columns:1fr}}
.compiler-message-list{padding-left:1.25rem;line-height:1.5;overflow-wrap:anywhere}.atlas-assignments{display:grid;gap:1.3rem}.rubric-field{display:grid;grid-template-columns:1fr 1.5fr .8fr 2fr auto;gap:.65rem;align-items:end;margin-bottom:.6rem}.rubric-field label,.rubric-score label{display:grid;gap:.2rem;font-size:.86rem}.rubric-score{display:grid;gap:.4rem;min-width:11rem}.rubric-panel{border:1px solid var(--border-color,#cbd5e1);border-radius:.6rem;padding:.8rem}.rubric-panel ul{margin:.5rem 0 0;padding-left:1.3rem}@media(max-width:880px){.rubric-field{grid-template-columns:1fr 1fr}}.submission-format,.toolbar,.template-head{display:flex;align-items:center;gap:.75rem;flex-wrap:wrap}.template-head{justify-content:space-between}.submission-format label{display:flex;align-items:center;gap:.4rem}.code-box,.output-panel{font-family:ui-monospace,SFMono-Regular,Consolas,monospace;tab-size:2;white-space:pre;overflow:auto}.code-box{line-height:1.55}.output-panel{padding:1rem;background:#111c2b;color:#d3e8df;border-radius:.65rem;max-height:18rem;overflow:auto}.long-output{max-height:30rem;white-space:pre-wrap;overflow-wrap:anywhere}.muted,small{color:var(--text-muted,#64748b)}.visually-hidden{position:absolute;width:1px;height:1px;opacity:0;overflow:hidden}
.highlighted-source .token-keyword{color:#8bc4ff}.highlighted-source .token-string{color:#efc18b}.highlighted-source .token-number{color:#b5ebba}.highlighted-source .token-comment{color:#829a96}

.assignment-draft-tools{padding:.85rem;border:1px solid var(--border-color,#cbd5e1);border-radius:.75rem;background:var(--surface,#fff);display:grid;gap:.6rem;min-width:0}.assignment-device-opt{display:flex;align-items:center;gap:.4rem;font-size:.85rem;cursor:pointer}.assignment-draft-tools .muted{font-size:.82rem}
/* Phase 11F: coding assignments keep the question visible alongside the editor. */
.coding-assignment-workspace{display:grid;grid-template-columns:minmax(290px,.82fr) minmax(0,1.35fr);gap:1rem;align-items:start;min-width:0}
.coding-question-pane,.coding-editor-pane{min-width:0;border:1px solid var(--border-color,#cbd5e1);border-radius:.8rem;padding:1rem;background:var(--surface,#fff);color:var(--text-color,#17233a)}
.coding-question-pane{position:sticky;top:1rem;max-height:calc(100vh - 3rem);overflow:auto}
.coding-pane-heading{display:flex;justify-content:space-between;align-items:center;gap:.6rem;flex-wrap:wrap;margin-bottom:1rem;padding-bottom:.65rem;border-bottom:1px solid var(--border-color,#cbd5e1)}
.coding-pane-heading small{font-size:.78rem}.coding-question-description{white-space:pre-wrap;overflow-wrap:anywhere;line-height:1.55;min-height:5rem}
.coding-question-meta{display:grid;grid-template-columns:max-content minmax(0,1fr);gap:.35rem .7rem;overflow-wrap:anywhere;font-size:.88rem;margin:1rem 0}
.coding-editor-pane{display:grid;gap:.8rem}.coding-editor-pane>.field{min-width:0}.coding-editor-pane .atlas-editor{min-width:0}
.coding-question-pane .sample-columns{grid-template-columns:1fr}.coding-question-pane .sample-output{max-height:7rem}
@media(max-width:1020px){.coding-assignment-workspace{grid-template-columns:1fr}.coding-question-pane{position:static;max-height:none}.coding-question-pane .sample-columns{grid-template-columns:repeat(2,minmax(0,1fr))}}
@media(max-width:600px){.coding-question-pane .sample-columns{grid-template-columns:1fr}}
</style>
