<script setup>
import {comparisonLabels} from '../../utils/outputComparison.js'
import { computed, onMounted, onUnmounted, reactive, ref, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import AppShell from '../../components/AppShell.vue'
import SectionCard from '../../components/SectionCard.vue'
import StatusBadge from '../../components/StatusBadge.vue'
import LoadingState from '../../components/LoadingState.vue'
import ConfirmDialog from '../../components/ConfirmDialog.vue'
import ErrorState from '../../components/ErrorState.vue'
import {getAuthEpoch} from '../../services/http.js'
import { api } from '../../services/api.js'
import { toast } from '../../stores/toast.js'
import { errorPresentation, isQuizAttemptRequired } from '../../utils/errors.js'
import { displayLabel } from '../../utils/format.js'
import { createQuestionClipboardGuard } from '../../utils/quizClipboard.js'
import { encodeProject, decodeProject } from '../../utils/projectBundle.js'
import SqlFixtureBuilder from '../../components/SqlFixtureBuilder.vue'
import StudioProjectEditor from '../../components/StudioProjectEditor.vue'
import { useWorkspaceFullscreen } from '../../utils/workspaceFullscreen.js'
import {parseCompilerDiagnostics,outputsMatch} from '../../utils/compilerDiagnostics.js'

const route=useRoute(), router=useRouter()
const quizId=computed(()=>Number(route.params.quizId))
const content=ref(null), attemptId=ref(null), submitted=ref(false), result=ref(null), review=ref(null), loading=ref(true), error=ref(null)
const answers=reactive({}), transmitted=reactive({})
const customInputs=reactive({}), runResults=reactive({}), running=reactive({})
const debugTraces=reactive({}),debugRunning=reactive({})
const expectedOutputs=reactive({})
function diagnosticsFor(questionId){return parseCompilerDiagnostics(runResults[questionId]?.stderr)}
function localVerdict(questionId){
 const result=runResults[questionId],expected=expectedOutputs[questionId]
 if(!result||typeof expected!=='string'||expected==='')return null
 if(result.status!=='success')return 'Code did not complete successfully; comparison unavailable.'
 return outputsMatch(result.stdout,expected)?'Your expected output matches.':'Your expected output differs.'
}
// Flags are browser-only navigation aids, never part of scored answers.
const flagged=ref([]), focusMode=ref(false)
const {fullscreenTarget,fullscreenActive,toggleFullscreen}=useWorkspaceFullscreen()
const expandedCoding=ref([])
function toggleCodeHeight(questionId){
 const id=String(questionId)
 expandedCoding.value=expandedCoding.value.includes(id)?expandedCoding.value.filter(value=>value!==id):[...expandedCoding.value,id]
}
function codeTall(questionId){return expandedCoding.value.includes(String(questionId))}
// Visible warnings and reported counts are informational, never automatic penalties.
const clipboardGuard = createQuestionClipboardGuard()
const integrityCounts = reactive({tab_hidden:0,paste_blocked:0})
const integrityStatus = ref('')
const availableLanguageLabels=reactive({python:'Python 3',c:'C (C11)',cpp:'C++ (C++17)',javascript:'JavaScript (Node.js)',typescript:'TypeScript (Node.js)',java:'Java (JDK 17)',go:'Go',ruby:'Ruby',php:'PHP',perl:'Perl 5'})
let integritySending = false
let integrityTimer = null
let integrityQueue = []
const integrityStorageKey = () => attemptId.value ? `edusphere:integrity:${attemptId.value}` : ''
function restoreIntegrityQueue() {
  try {
    const v = JSON.parse(sessionStorage.getItem(integrityStorageKey()) || '[]')
    integrityQueue = Array.isArray(v) ? v.slice(0, 30) : []
  } catch { integrityQueue = [] }
}
function storeIntegrityQueue() {
  try { sessionStorage.setItem(integrityStorageKey(), JSON.stringify(integrityQueue.slice(0, 30))) } catch {}
}
async function flushIntegrityQueue() {
  if (integritySending || !attemptId.value || !integrityQueue.length) return
  integritySending = true
  try {
    while (integrityQueue.length && !submitted.value) {
      const event = integrityQueue[0]
      const counts = await api.quizzes.integrityEvent(attemptId.value, event)
      Object.assign(integrityCounts, counts)
      integrityQueue.shift()
      storeIntegrityQueue()
      integrityStatus.value = ''
    }
  } catch {
    integrityStatus.value = 'Activity reporting is temporarily unavailable. Your quiz answers can still be submitted.'
  } finally { integritySending = false }
}
function reportIntegrity(kind, questionId = null) {
  if (!attemptId.value || submitted.value || !content.value) return
  if (integrityQueue.length >= 30) integrityQueue.shift()
  integrityQueue.push({ kind, question_id: questionId, event_id: crypto.randomUUID() })
  storeIntegrityQueue()
  void flushIntegrityQueue()
}
function selectedTextInQuestion(event) {
  const target = event.target
  if (target && typeof target.selectionStart === 'number' && typeof target.selectionEnd === 'number') {
    return String(target.value || '').slice(target.selectionStart, target.selectionEnd)
  }
  return window.getSelection()?.toString() || ''
}
function captureQuestionCopy(event, question) {
  if (!event.clipboardData) return
  const text = selectedTextInQuestion(event)
  if (!clipboardGuard.copyFromQuestion(question.question_id, text)) return
  event.clipboardData.setData('text/plain', text)
  event.preventDefault()
}
function captureQuestionCut(event, question) {
  const text = selectedTextInQuestion(event)
  clipboardGuard.copyFromQuestion(question.question_id, text)
  // Allow the browser to perform the actual cut in the editor.
}
function blockExternalPaste(event, question) {
  const target = event.target
  if (!target?.matches?.('input, textarea, [contenteditable="true"]')) return
  const pasted = event.clipboardData?.getData('text/plain')
  if (pasted !== undefined && clipboardGuard.canPasteIntoQuestion(question.question_id, pasted)) return
  event.preventDefault()
  toast.info('Paste blocked. You may copy and paste text only within this question.')
  reportIntegrity('PASTE_BLOCKED', question.question_id)
}
function blockExternalDrop(event, question) {
  if (!event.target?.matches?.('input, textarea, [contenteditable="true"]')) return
  event.preventDefault()
  toast.info('Text drag-and-drop is disabled during quiz attempts.')
  reportIntegrity('PASTE_BLOCKED', question.question_id)
}
function onQuizVisibilityChange() {
  if (!content.value || !attemptId.value || submitted.value || loading.value) return
  if (document.visibilityState === 'hidden') {
    integrityCounts.tab_hidden += 1
    reportIntegrity('TAB_HIDDEN')
  } else {
    void flushIntegrityQueue()
  }
}

const flagKey=computed(()=>attemptId.value?`edusphere:flags:${attemptId.value}`:'')
function isFlagged(id){return flagged.value.includes(String(id))}
function toggleFlag(id){const k=String(id);flagged.value=isFlagged(k)?flagged.value.filter(x=>x!==k):[...flagged.value,k];try{sessionStorage.setItem(flagKey.value,JSON.stringify(flagged.value))}catch{}}
let executionContext=0
function currentRun(q){const generation=executionContext,epoch=getAuthEpoch(),id=quizId.value,attempt=attemptId.value,snapshot=JSON.stringify([answers[q.question_id],customInputs[q.question_id]]);return ()=>generation===executionContext&&epoch===getAuthEpoch()&&id===quizId.value&&attempt===attemptId.value&&snapshot===JSON.stringify([answers[q.question_id],customInputs[q.question_id]])&&!submitted.value}
function removeStructuredHelpers(q){if(window.confirm('Remove helper files from this local answer?'))answers[q.question_id].files_text='{}'}
async function runCoding(q){
  if(running[q.question_id]) return
  const answer=answers[q.question_id]
  const current=currentRun(q)
  running[q.question_id]=true
  runResults[q.question_id]=null;debugTraces[q.question_id]=null
  try {
    const response=await api.quizzes.runCoding(quizId.value,q.question_id,{
      language:answer.language,code:encodeProject(answer.language,answer.code,answer.files_text||'{}'),input:customInputs[q.question_id]||''});if(current())runResults[q.question_id]=response
  } catch(e) { if(current())runResults[q.question_id]={status:'error',stdout:e.message} }
  finally { running[q.question_id]=false }
}

async function debugCoding(q,breakpoints){
  if(q.question_type!=='CODING'||debugRunning[q.question_id])return
  const answer=answers[q.question_id]
  if(answer?.language!=='python'||q.assessment_mode&&q.assessment_mode!=='console')return
  const current=currentRun(q)
  debugRunning[q.question_id]=true;debugTraces[q.question_id]=null
  try{
    const result=await api.quizzes.runCoding(quizId.value,q.question_id,{
      language:answer.language,code:encodeProject(answer.language,answer.code,answer.files_text||'{}'),
      input:customInputs[q.question_id]||'',debug:true,breakpoints})
    if(current()){debugTraces[q.question_id]=result;runResults[q.question_id]=result}
  }catch(error){if(current())runResults[q.question_id]={status:'unavailable',stderr:error.message,stdout:''}}
  finally{debugRunning[q.question_id]=false}
}

const submitting=ref(false), confirmSubmit=ref(false), remaining=ref(0)
const pendingAttempt=ref(null), pendingError=ref('')
let timer=null, autosaveTimer=null
let saveQueue=Promise.resolve()
const lastSaved=reactive({})
const saveError=ref('')

const questions=computed(()=>content.value?.questions||[])
function answered(q){const v=answers[q.question_id];if(q.question_type==='CODING')return Boolean(v?.code?.trim());if(q.question_type==='FILL_BLANK')return Array.isArray(v)&&v.length>0&&v.every(x=>String(x??'').trim().length>0);return Array.isArray(v)?v.length>0:String(v??'').trim().length>0}
const answeredCount=computed(()=>questions.value.filter(answered).length)
const unansweredCount=computed(()=>Math.max(0,questions.value.length-answeredCount.value))
const progressPercent=computed(()=>questions.value.length?Math.round((answeredCount.value/questions.value.length)*100):0)
const draftKey=computed(()=>attemptId.value?`edusphere_quiz_draft_${attemptId.value}`:'')
const timerKey=computed(()=>attemptId.value?`edusphere_quiz_started_${attemptId.value}`:'')
const timeLabel=computed(()=>{const s=Math.max(0,remaining.value);return `${String(Math.floor(s/60)).padStart(2,'0')}:${String(s%60).padStart(2,'0')}`})
const timerTone=computed(()=>remaining.value<=60?'danger':remaining.value<=300?'warning':'normal')

function initializeAnswers(){
  for(const q of questions.value) {
    if(q.question_id in answers) continue
    if(q.question_type==='MCQ_MULTI') answers[q.question_id]=[]
    // ORDERING options arrive in an attempt-specific shuffled order and use
    // opaque handles, never the actual Oracle option IDs or answer order.
    else if(q.question_type==='ORDERING') answers[q.question_id]=q.options?.map(o=>String(o.option_id))||[]
    else if(q.question_type==='MATCHING') answers[q.question_id]=(q.options||[]).filter(o=>o.match_side==='L').map(o=>({left_option_id:String(o.option_id),right_option_id:''}))
    else if(q.question_type==='FILL_BLANK') answers[q.question_id]=Array.from({length:q.keywords?.length||0},()=> '')
    else if(q.question_type==='CODING') answers[q.question_id]={language:q.coding_languages?.[0]||'python',code:'',files_text:'{}'}
    else answers[q.question_id]=''
  }
  // Restore the authoritative saved state before applying any newer local draft.
  for(const q of questions.value){
    if(content.value?.saved_responses?.[q.question_id]!==undefined){
      const saved=content.value.saved_responses[q.question_id]
      if(q.question_type==='CODING' && saved && typeof saved==='object') {
        const decoded=decodeProject(saved.code)
        answers[q.question_id]={language:saved.language,code:decoded.main,files_text:decoded.filesText}
      }else answers[q.question_id]=saved
      lastSaved[q.question_id]=JSON.stringify(answers[q.question_id])
      transmitted[q.question_id]=true
    }
  }
  if(draftKey.value){try{const saved=JSON.parse(sessionStorage.getItem(draftKey.value)||'{}');for(const q of questions.value)if(saved[q.question_id]!==undefined)answers[q.question_id]=saved[q.question_id]}catch{}}
}
function startTimer(isNew=false){
  clearInterval(timer)
  const duration=Number(content.value?.quiz?.duration_minutes||0)*60
  if(!duration){remaining.value=0;return}
  const oracleStarted=content.value?.attempt_started_at
  const oracleMs=oracleStarted ? new Date(oracleStarted).getTime() : NaN
  let started=Number.isFinite(oracleMs) ? oracleMs : Number(sessionStorage.getItem(timerKey.value))
  if(!started){started=Date.now()}
  sessionStorage.setItem(timerKey.value,String(started))
  const tick=()=>{remaining.value=Math.max(0,duration-Math.floor((Date.now()-started)/1000));if(remaining.value<=0&&!submitted.value&&!submitting.value){clearInterval(timer);toast.error('Time is up. Finalizing answers saved before the deadline.');submitQuiz(true)}}
  tick();if(remaining.value>0)timer=setInterval(tick,1000)
}
let initializationGeneration=0
async function initialize(){
  const ticket=++initializationGeneration,epoch=getAuthEpoch(),id=quizId.value
  const current=()=>ticket===initializationGeneration&&epoch===getAuthEpoch()&&id===quizId.value
  clearInterval(timer);clearTimeout(autosaveTimer)
  loading.value=true;error.value=null;pendingAttempt.value=null;pendingError.value=''
  let startedNow=false
  try{
    try {
      const loaded=await api.quizzes.content(id);if(!current())return
      content.value=loaded;attemptId.value=content.value.attempt_id
    } catch(e) {
      if(!current())return
      if (!isQuizAttemptRequired(e)) throw e
      const pending=await api.quizzes.pendingAttempt(id);if(!current())return
      if (pending?.attempt_id) {
        pendingAttempt.value=pending
        return
      }
      const started=await api.quizzes.startAttempt(id);if(!current())return
      attemptId.value=started.attempt_id
      startedNow=!started.recovered
      const loaded=await api.quizzes.content(id);if(!current())return
      if(Number(loaded.attempt_id)!==Number(started.attempt_id))throw new Error('Attempt changed. Reload before answering.')
      content.value=loaded
    }
    initializeAnswers()
    restoreIntegrityQueue()
    void flushIntegrityQueue()
    try { const saved=JSON.parse(sessionStorage.getItem(flagKey.value)||'[]');flagged.value=Array.isArray(saved)?saved:[] } catch { flagged.value=[] }
    startTimer(startedNow)
  } catch(e) {
    if(current())error.value=errorPresentation(e,'quiz')
  } finally { if(current())loading.value=false }
}
async function finalizePending(){
  const id=pendingAttempt.value?.attempt_id
  if(!id||submitting.value)return
  pendingError.value='';submitting.value=true
  try{
    // Server enforces ownership and the expiry/close rules. This operation
    // DOES NOT autosave drafts or disclose quiz content/answer keys.
    await api.quizzes.submitAttempt(id)
    sessionStorage.removeItem(`edusphere_quiz_draft_${id}`)
    sessionStorage.removeItem(`edusphere_quiz_started_${id}`)
    sessionStorage.removeItem(`edusphere:flags:${id}`)
    toast.success('Saved answers submitted. Your attempt is now finalized.')
    await router.push('/student/quiz-attempts')
  }catch(e){
    pendingError.value=e.message||'Unable to finalize this attempt.'
    try {
      const receipt=await api.academicSuite.quizReceipt(id)
      if(receipt.status==='SUBMITTED'){
        pendingError.value=''
        toast.success('Oracle confirms your attempt was submitted.')
        await router.push('/student/quiz-attempts')
      } else pendingError.value+=' Verify the server state in Submission recovery.'
    } catch {pendingError.value+=' Check Submission recovery before trying again.'}
  }
  finally{submitting.value=false}
}
async function transmitQuestion(q){
  const selected=answers[q.question_id]
  const snapshot=JSON.stringify(selected)
  if(lastSaved[q.question_id]===snapshot)return
  const text=q.question_type==='CODING'?{language:selected.language,code:encodeProject(selected.language,selected.code,selected.files_text||'{}')}:(q.question_type==='FILL_BLANK'?(Array.isArray(selected)?selected:null):(['SHORT_TEXT','LONG_TEXT','NUMERICAL'].includes(q.question_type)?String(selected??''):null))
  const payload={question_id:q.question_id,response_text:text}
  if(q.question_type==='ORDERING') payload.ordered_option_ids=(selected||[]).map(String)
  if(q.question_type==='MATCHING') payload.matching_pairs=(selected||[]).filter(x=>x.right_option_id).map(x=>({left_option_id:String(x.left_option_id),right_option_id:String(x.right_option_id)}))
  if(q.question_type==='MCQ_MULTI')payload.selected_option_ids=(selected||[]).map(Number)
  else if(['MCQ_SINGLE','TRUE_FALSE'].includes(q.question_type))payload.selected_option_ids=selected?[Number(selected)]:[]
  await api.quizzes.response(attemptId.value,payload)
  lastSaved[q.question_id]=snapshot
  transmitted[q.question_id]=true
  saveError.value=''
}
function queueAutosave(){
  if(!attemptId.value||submitted.value||submitting.value||loading.value)return
  clearTimeout(autosaveTimer)
  autosaveTimer=setTimeout(()=>{
    if(remaining.value===0 && Number(content.value?.quiz?.duration_minutes||0)>0)return
    const pendingQuestions=questions.value.filter(q=>lastSaved[q.question_id]!==JSON.stringify(answers[q.question_id]))
    saveQueue=saveQueue.catch(()=>{}).then(async()=>{
      for(const q of pendingQuestions)try{await transmitQuestion(q)}catch(e){saveError.value=e.message}
    })
  },650)
}
async function submitQuiz(auto=false){
  confirmSubmit.value=false;submitting.value=true
  clearTimeout(autosaveTimer)
  try{
    // Finish queued autosaves. After time expires, do NOT send late answers:
    // the Oracle server locks them and permits only finalization.
    await saveQueue.catch(()=>{})
    if(!auto && !(remaining.value===0 && Number(content.value?.quiz?.duration_minutes||0)>0)){for(const q of questions.value)await transmitQuestion(q)}
    await api.quizzes.submitAttempt(attemptId.value)
    submitted.value=true;clearInterval(timer);sessionStorage.removeItem(draftKey.value);sessionStorage.removeItem(timerKey.value);sessionStorage.removeItem(flagKey.value)
    clipboardGuard.clear()
    integrityQueue = []
    storeIntegrityQueue()
    toast.success(auto?'Quiz auto-submitted.':'Quiz attempt submitted.')
    try{result.value=await api.quizzes.result(attemptId.value)}catch(e){if(e.status!==403)throw e}
    try{review.value=await api.quizzes.review(attemptId.value)}catch(e){if(e.status!==403)throw e}
  }catch(e){
    // Network timeouts are ambiguous: never auto-submit twice. Check Oracle's
    // owner-scoped receipt; only a confirmed SUBMITTED status clears the draft.
    try {
      const receipt=await api.academicSuite.quizReceipt(attemptId.value)
      if(receipt.status==='SUBMITTED') {
        submitted.value=true
        clearInterval(timer)
        sessionStorage.removeItem(draftKey.value)
        sessionStorage.removeItem(timerKey.value)
        sessionStorage.removeItem(flagKey.value)
        toast.success('The server confirms this attempt was submitted.')
      } else {
        toast.error(`${e.message || 'Submission uncertain.'} Check Submission recovery before retrying.`)
      }
    } catch { toast.error('Submission status is uncertain. Visit Submission recovery before retrying.') }
  }finally{submitting.value=false}
}
function formatCodingResponse(value){try{const data=JSON.parse(value);return `${data.language||'unknown'}: ${data.code||''}`}catch{return 'Coding response saved.'}}
function formatFillBlankResponse(value){try{const parsed=JSON.parse(value);return Array.isArray(parsed)?parsed.map((answer,index)=>`Blank ${index+1}: ${answer}`).join(' · '):String(value)}catch{return String(value)}}
function askSubmit(){confirmSubmit.value=true}
function jump(q){document.getElementById(`question-${q.question_id}`)?.scrollIntoView({behavior:'smooth',block:'start'})}

watch(answers,()=>{
  if(draftKey.value&&!submitted.value)sessionStorage.setItem(draftKey.value,JSON.stringify(answers))
  // Clear the saved badge whenever the answer differs from the last committed version.
  for(const q of questions.value)if(lastSaved[q.question_id]!==JSON.stringify(answers[q.question_id]))transmitted[q.question_id]=false
  queueAutosave()
},{deep:true})
onMounted(() => {
  document.addEventListener('visibilitychange', onQuizVisibilityChange)
  integrityTimer = setInterval(() => {
    if (content.value && attemptId.value && !submitted.value && !loading.value) {
      reportIntegrity('HEARTBEAT')
    }
  }, 60000)
  api.quizzes.languages().then(rows => {
    for(const lang of rows||[]) availableLanguageLabels[lang.code]=lang.label
  }).catch(() => {})
  void initialize()
})
onUnmounted(() => {
  initializationGeneration++;executionContext++
  document.removeEventListener('visibilitychange', onQuizVisibilityChange)
  clearInterval(timer)
  clearInterval(integrityTimer)
  clearTimeout(autosaveTimer)
  clipboardGuard.clear()
})
</script>

<template>
  <AppShell>
    <template #title>Quiz Attempt</template>
    <ErrorState v-if="error" :title="error.title" :message="error.message" :retryable="error.retryable" @retry="initialize" @back="router.back()" />
    <LoadingState v-else-if="loading" message="Preparing quiz attempt…" />
    <SectionCard v-else-if="pendingAttempt" title="Unfinished quiz attempt" subtitle="Finalize an existing attempt without starting a new one.">
      <div class="notice notice-warning" style="margin-bottom:16px">
        Your previous attempt #{{ pendingAttempt.attempt_id }} is still unsubmitted.
        <template v-if="pendingAttempt.submission_state !== 'READY'">
          Its time limit or quiz window has ended, so answers cannot be viewed or changed.
          Only answers already saved to EduSphere can be submitted.
        </template>
        <template v-else>
          An unfinished attempt exists. You can finalize its saved answers, but this action is permanent.
        </template>
      </div>
      <div v-if="pendingError" class="notice notice-error" style="margin-bottom:16px">{{ pendingError }} <RouterLink :to="`/student/recovery?kind=quiz&id=${pendingAttempt.attempt_id}`">Check recovery receipt</RouterLink></div>
      <button class="btn btn-primary" :disabled="submitting" @click="finalizePending">
        {{ submitting ? 'Finalizing…' : 'Finalize saved attempt' }}
      </button>
      <button class="btn btn-soft" style="margin-left:10px" @click="router.back()">Go back</button>
    </SectionCard>
    <div v-else-if="content" ref="fullscreenTarget" class="quiz-workspace" :class="{'quiz-immersive':fullscreenActive}">
      <div class="page-heading"><div><div class="eyebrow">YOUR ASSESSMENT</div><h1>{{content.quiz?.quiz_title}}</h1><p>{{content.question_count}} questions · {{content.quiz?.duration_minutes||'—'}} minutes · {{content.quiz?.max_marks||'—'}} marks</p></div><div class="nova-quiz-tools"><button type="button" class="btn btn-primary" :aria-pressed="fullscreenActive" @click="toggleFullscreen">{{fullscreenActive?'Exit fullscreen':'⛶ Fullscreen assessment'}}</button><button type="button" class="btn btn-secondary" :aria-pressed="focusMode" @click="focusMode=!focusMode">{{focusMode?'Exit focus mode':'◈ Focus mode'}}</button><button class="btn btn-soft" @click="router.back()">Back</button></div></div>

      <template v-if="!submitted">
        <RouterLink v-if="attemptId" class="btn btn-soft btn-sm" :to="`/student/recovery?kind=quiz&id=${attemptId}`">Check server autosave / recovery status</RouterLink>
        <div class="quiz-status-bar" aria-label="Current quiz progress and time remaining">
          <div><span class="quiz-status-label">Progress</span><strong>{{answeredCount}} / {{questions.length}} answered</strong><div class="progress-track" role="progressbar" :aria-valuenow="progressPercent" aria-valuemin="0" aria-valuemax="100" :aria-label="`${progressPercent}% of questions answered`"><div class="progress-fill" :style="{width:`${progressPercent}%`}"></div></div><span class="quiz-progress-caption">{{ progressPercent }}% complete</span></div>
          <div class="quiz-timer" :class="`timer-${timerTone}`"><span>Time remaining</span><strong>{{timeLabel}}</strong></div>
        </div>
        <div class="notice notice-info" style="margin-bottom:18px">
          Your answers autosave while the quiz is open. Copy and paste work only with text copied in the same question during this attempt. External paste and text drops are blocked in normal browser interactions.
          Page-hidden events reported: <strong>{{integrityCounts.tab_hidden}}</strong> · Blocked paste/drop attempts: <strong>{{integrityCounts.paste_blocked}}</strong>.
          Switching browser tabs, minimizing, or closing the page can generate a page-hidden event. These browser-reported counts are not proof of misconduct.
        </div><div v-if="integrityStatus" class="notice notice-warning" role="status">{{integrityStatus}}</div><div v-if="saveError" class="notice notice-error" role="alert">Autosave error: {{saveError}}. Review your network connection before submitting.</div>

        <div class="quiz-layout" :class="{'nova-focus-mode':focusMode}">
          <aside class="quiz-nav-panel"><strong>Questions</strong><div class="quiz-nav-grid"><button v-for="q in questions" :key="q.question_id" class="quiz-nav-button" :class="{answered:answered(q),sent:transmitted[q.question_id],'nova-question-flagged':isFlagged(q.question_id)}" :aria-label="`Go to question ${q.question_order}${answered(q) ? ' (answered)' : ' (unanswered)'}`" @click="jump(q)">{{q.question_order}}</button></div><div class="quiz-nav-legend"><span><i class="legend-dot answered"></i>Answered</span><span><i class="legend-dot"></i>Unanswered</span><span>★ {{flagged.length}} flagged</span></div><button v-if="flagged.length" type="button" class="btn btn-secondary btn-full" @click="jump(questions.find(q=>isFlagged(q.question_id)))">Review flagged questions</button></aside>
          <div>
            <article v-for="q in questions" :id="`question-${q.question_id}`" :key="q.question_id" class="quiz-question" :class="{'quiz-code-expanded':codeTall(q.question_id)}" @copy.capture="captureQuestionCopy($event,q)" @cut.capture="captureQuestionCut($event,q)" @paste.capture="blockExternalPaste($event,q)" @drop.capture="blockExternalDrop($event,q)">
              <div class="quiz-question-head"><div class="question-number">{{q.question_order}}</div><div><strong>{{q.question_text}}</strong><div class="course-meta">{{q.question_marks}} mark(s) · {{ displayLabel(q.question_type) }}</div></div><div class="nova-question-actions"><button type="button" class="nova-flag-button" :class="{active:isFlagged(q.question_id)}" :aria-pressed="isFlagged(q.question_id)" :aria-label="isFlagged(q.question_id)?`Unflag question ${q.question_order}`:`Flag question ${q.question_order} for review`" @click="toggleFlag(q.question_id)">{{isFlagged(q.question_id)?'★ Flagged':'☆ Review later'}}</button><StatusBadge v-if="transmitted[q.question_id]" value="SENT" /></div></div>
              <div v-if="['MCQ_SINGLE','TRUE_FALSE'].includes(q.question_type)" class="option-list"><label v-for="o in q.options" :key="o.option_id" class="option-row"><input v-model="answers[q.question_id]" type="radio" :name="`q${q.question_id}`" :value="String(o.option_id)"/><span>{{o.option_text}}</span></label></div>
              <div v-else-if="q.question_type==='MCQ_MULTI'" class="option-list"><label v-for="o in q.options" :key="o.option_id" class="option-row"><input v-model="answers[q.question_id]" type="checkbox" :value="String(o.option_id)"/><span>{{o.option_text}}</span></label></div>
              <div v-else-if="q.question_type==='ORDERING'" class="option-list">
                <div v-for="(option,index) in (answers[q.question_id]||[])" :key="option" class="option-row">
                  <strong>{{index+1}}</strong><span>{{q.options.find(o=>String(o.option_id)===String(option))?.option_text}}</span>
                  <div style="margin-left:auto;display:flex;gap:6px">
                    <button type="button" class="btn btn-soft btn-sm" :disabled="index===0||submitting||remaining===0" @click="answers[q.question_id].splice(index-1,0,answers[q.question_id].splice(index,1)[0])">↑</button>
                    <button type="button" class="btn btn-soft btn-sm" :disabled="index===answers[q.question_id].length-1||submitting||remaining===0" @click="answers[q.question_id].splice(index+1,0,answers[q.question_id].splice(index,1)[0])">↓</button>
                  </div>
                </div>
              </div>
              <div v-else-if="q.question_type==='FILL_BLANK'" class="option-list"><div v-for="(keyword,index) in (q.keywords||[])" :key="keyword.keyword_order" class="option-row"><strong>Blank {{index+1}}</strong><input v-model="answers[q.question_id][index]" class="input" :placeholder="`Answer for blank ${index+1}`" /></div></div>
              <div v-else-if="q.question_type==='MATCHING'" class="option-list">
                <div v-for="item in (answers[q.question_id]||[])" :key="item.left_option_id" class="option-row">
                  <span style="min-width:180px">{{q.options.find(o=>String(o.option_id)===String(item.left_option_id))?.option_text}}</span>
                  <select v-model="item.right_option_id" class="select" :aria-label="`Match for ${q.options.find(o=>String(o.option_id)===String(item.left_option_id))?.option_text || 'left item'}`">
                    <option value="" disabled>Select match</option>
                    <option v-for="o in q.options.filter(x=>x.match_side==='R')" :key="o.option_id" :value="String(o.option_id)">{{o.option_text}}</option>
                  </select>
                </div>
              </div>
              <div v-else-if="q.question_type==='CODING'" class="form-grid">
                <div v-if="q.sample_tests?.length" class="field full"><strong>Example test cases</strong>
                  <div v-for="(example,ix) in q.sample_tests" :key="ix" class="notice notice-info" style="white-space:pre-wrap;margin-top:6px">
                    <strong>Example {{ix+1}}</strong>
Input:
{{example.input||'(empty)'}}
Expected output:
{{example.expected_output||'(empty)'}}
                    <details v-if="example.accepted_outputs?.length"><summary>Other accepted outputs</summary><pre v-for="(output,i) in example.accepted_outputs" :key="i">{{output||'(empty)'}}</pre></details><small v-if="example.comparison">{{comparisonLabels[example.comparison]}}<template v-if="example.comparison==='numeric'"> · absolute {{example.absolute_tolerance??0.000001}}, relative {{example.relative_tolerance??0.000001}}</template></small>
                  </div>
                </div>
                <div v-if="['python_function','ruby_function'].includes(q.assessment_mode)" class="field full notice">Implement {{q.function_signature?.name}}({{q.function_signature?.parameters?.join(', ')}}). Return a JSON-compatible value. Use one source file.</div><div v-if="q.assessment_mode==='sqlite_select'" class="field full notice">Submit one SQLite SELECT query. Python is the execution carrier; use one source file. Custom input is a declarative JSON table fixture.</div><div class="field"><label>Programming language</label>
                  <select v-model="answers[q.question_id].language" class="select">
                    <option v-for="lang in (q.coding_languages||[])" :key="lang" :value="lang">{{ availableLanguageLabels[lang]||lang }}</option>
                  </select></div>
                <div class="field full"><div class="quiz-coding-heading"><label>{{q.assessment_mode==='sqlite_select'?'SQLite SELECT query':['python_function','ruby_function'].includes(q.assessment_mode)?'Function source':'Source code (reads stdin, prints stdout)'}}</label><button type="button" class="btn btn-soft btn-sm" :aria-pressed="codeTall(q.question_id)" @click="toggleCodeHeight(q.question_id)">{{codeTall(q.question_id)?'Standard editor height':'Taller code editor'}}</button></div>
                  <template v-if="q.assessment_mode==='sqlite_select'||['python_function','ruby_function'].includes(q.assessment_mode)"><textarea v-model="answers[q.question_id].code" class="textarea code-box" :aria-label="q.assessment_mode==='sqlite_select'?'SQLite SELECT query':'Function source'" :rows="codeTall(q.question_id)?20:10" maxlength="12000" spellcheck="false" :disabled="submitting||submitted"/><p v-if="answers[q.question_id].files_text!=='{}'" role="alert">Structured assessments cannot include helper files. <button type="button" class="btn btn-soft btn-sm" :disabled="submitting||submitted" @click="removeStructuredHelpers(q)">Remove helper files</button></p><button type="button" class="btn btn-secondary" :disabled="submitting||submitted||!!running[q.question_id]" @click="runCoding(q)">Run custom example</button></template><StudioProjectEditor v-else :fullscreen-status="`Quiz timer: ${timeLabel} remaining · answers autosave separately`" :diagnostics="diagnosticsFor(q.question_id)" v-model="answers[q.question_id].code" v-model:files-text="answers[q.question_id].files_text"
                    :language="answers[q.question_id].language" :trace="debugTraces[q.question_id]"
                    :busy="!!running[q.question_id]" :debug-busy="!!debugRunning[q.question_id]"
                    :disabled="submitting||submitted" @run="runCoding(q)" @debug="bp=>debugCoding(q,bp)"/>
                  <span class="help">Code is graded inside the isolated judge after submission. This editor never loads hidden test cases.</span>
                  <div class="field" style="margin-top:12px"><label>{{q.assessment_mode==='sqlite_select'?'Custom table fixture (JSON)':['python_function','ruby_function'].includes(q.assessment_mode)?'Custom positional arguments (JSON)':'Custom input (stdin)'}}</label>
                    <textarea v-model="customInputs[q.question_id]" class="textarea" rows="4" maxlength="4096" placeholder="Enter input for your test run"></textarea><SqlFixtureBuilder v-if="q.assessment_mode==='sqlite_select'" v-model="customInputs[q.question_id]"/>
                  </div>
                  
                  <div v-if="runResults[q.question_id]" class="notice notice-info" style="white-space:pre-wrap;margin-top:10px"><strong>Status: {{runResults[q.question_id].status}}</strong>
Output:
{{runResults[q.question_id].stdout || '(no output)'}}
{{runResults[q.question_id].stderr ? 'Compiler diagnostics:\n'+runResults[q.question_id].stderr : ''}}
                  </div>
                  <div class="field" style="margin-top:10px"><label :for="`quiz-expected-${q.question_id}`">My expected output (optional, local comparison)</label><textarea :id="`quiz-expected-${q.question_id}`" v-model="expectedOutputs[q.question_id]" class="textarea" rows="2" maxlength="4096" placeholder="Paste what you expect this custom run to print. Nothing is submitted." spellcheck="false"></textarea><p v-if="localVerdict(q.question_id)" class="help" role="status">{{localVerdict(q.question_id)}}</p></div>
                  <span class="help">Custom runs and comparisons never submit your answer or affect marks. Instructor hidden tests and correct answers are not used here.</span>
                </div>
              </div>
              <textarea v-else v-model="answers[q.question_id]" class="textarea" placeholder="Type your answer"></textarea>
              <div class="draft-indicator">{{transmitted[q.question_id]?'Saved to Oracle.':'Unsaved draft · autosaving'}}</div>
            </article>
            <div class="section-card quiz-submit-bar"><div><strong>{{unansweredCount ? `${unansweredCount} unanswered question(s)` : 'All questions answered'}}</strong><span>Review your answers before final submission.<span v-if="flagged.length"> {{flagged.length}} flagged for review.</span></span></div><button class="btn btn-primary" :disabled="submitting" @click="askSubmit">{{submitting?'Submitting…':'Submit quiz attempt'}}</button></div>
          </div>
        </div>
      </template>

      <template v-else>
        <SectionCard title="Attempt submitted" subtitle="Marks and your own responses become available only after quiz closure or completion of all allowed attempts, subject to instructor controls. Answer keys stay private."><div v-if="result" class="stats-grid" style="margin-bottom:0"><div class="stat-card"><div><div class="stat-label">Marks obtained</div><div class="stat-value">{{result.marks_obtained??'—'}}</div></div></div><div class="stat-card"><div><div class="stat-label">Maximum marks</div><div class="stat-value">{{result.max_marks??'—'}}</div></div></div></div><div v-else class="notice notice-info">Marks are unavailable until all allowed attempts are submitted or the quiz closes, and the instructor permits viewing.</div></SectionCard>
        <SectionCard title="Your submitted responses" subtitle="Instructors control access to your own responses; correct answers remain private.">
          <div v-if="review?.questions?.length">
            <article v-for="q in review.questions" :key="q.question_id" class="quiz-question">
              <strong>{{ q.question_order }}. {{ q.question_text }}</strong>
              <div v-if="q.response_text" class="notice notice-info" style="margin-top:10px">
                Your response: {{ q.question_type==='FILL_BLANK' ? formatFillBlankResponse(q.response_text) : q.question_type==='CODING' ? formatCodingResponse(q.response_text) : q.response_text }}
              </div>
              <div v-if="q.options?.length" class="option-list" style="margin-top:10px">
                <div v-for="(o,index) in q.options" :key="index" class="option-row">Your selected option: {{ o.option_text }}</div>
              </div>
              <div v-if="q.response_order?.length" class="notice notice-info" style="margin-top:10px">Your order: {{ q.response_order.map(o => o.option_text).join(' · ') }}</div>
              <div v-if="q.response_matches?.length" class="notice notice-info" style="margin-top:10px">Your matches: {{ q.response_matches.map(o => `${o.left_option_text} → ${o.right_option_text}`).join(' · ') }}</div>
            </article>
          </div>
          <div v-else class="notice notice-info">Response review is unavailable until permitted by the instructor.</div>
        </SectionCard>
      </template>
    </div>
    <ConfirmDialog :open="confirmSubmit" title="Submit quiz attempt?" :message="unansweredCount ? `${unansweredCount} question(s) are unanswered. They will be submitted without a selected/text answer. This action is final.` : 'All questions are answered. This action is final.'" confirm-label="Submit attempt" :busy="submitting" @cancel="confirmSubmit=false" @confirm="submitQuiz(false)" />
  </AppShell>
</template>

<style scoped>
/* Full assessment workspace keeps navigation, timer, save warnings, and submission reachable. */
.quiz-workspace{width:100%;min-width:0;}
.quiz-immersive{position:fixed;inset:0;z-index:3900;width:100vw;width:100dvw;height:100vh;height:100dvh;overflow-y:auto;padding:clamp(12px,2vw,32px);background:var(--surface,#f8faf9);color:var(--text,#152a25);overscroll-behavior:contain;}
.quiz-immersive .quiz-status-bar{position:sticky;top:0;z-index:5;border:2px solid #8ab9a6;}
.quiz-immersive .quiz-layout{grid-template-columns:minmax(180px,240px) minmax(0,1fr);}
.quiz-immersive .quiz-nav-panel{top:112px;}
.quiz-immersive .quiz-submit-bar{position:sticky;bottom:0;z-index:5;background:var(--surface,#fff);box-shadow:0 -4px 20px rgba(0,0,0,.1);}
.quiz-immersive .quiz-question{scroll-margin-top:140px;}
.quiz-coding-heading{display:flex;justify-content:space-between;align-items:center;gap:12px;flex-wrap:wrap;margin-bottom:8px;}
.quiz-code-expanded :deep(.atlas-editor-edit-layer){height:min(67dvh,820px);}
.quiz-immersive :deep(.atlas-editor-edit-layer){height:clamp(400px,54dvh,800px);}
.quiz-immersive .quiz-code-expanded :deep(.atlas-editor-edit-layer){height:min(72dvh,980px);}
@media(max-width:850px){
  .quiz-immersive .quiz-layout{grid-template-columns:minmax(0,1fr);}
  .quiz-immersive .quiz-nav-panel{position:static;}
  .quiz-immersive .quiz-status-bar{top:0;}
  .quiz-immersive .quiz-submit-bar{position:static;}
}
</style>
