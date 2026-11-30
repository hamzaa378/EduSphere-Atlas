<script setup>
import { computed, onMounted, reactive, ref } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import AppShell from '../../components/AppShell.vue'
import SectionCard from '../../components/SectionCard.vue'
import DataTable from '../../components/DataTable.vue'
import StatusBadge from '../../components/StatusBadge.vue'
import LoadingState from '../../components/LoadingState.vue'
import ConfirmDialog from '../../components/ConfirmDialog.vue'
import { api } from '../../services/api.js'
import { toast } from '../../stores/toast.js'
import { canCloseAppeal, isReasonedReview } from '../../utils/gradeAppealRules.js'
import { appealStates, appealCounts, filterAppeals, exportAppealsCsv } from '../../utils/gradeAppealQueue.js'
import { canReleaseReviewedGrade, gradeReleasePrompt } from '../../utils/phase28Assessment.js'

const route=useRoute(), router=useRouter()
const quizId=computed(()=>Number(route.params.quizId))
const rows=ref([]), detail=ref(null), integrity=ref(null), integrityError=ref(''), loading=ref(true), error=ref('')
const form=reactive({final_marks:'',notes:''})
const busy=ref(false), releaseBusy=ref(false), retryBusy=ref(false), releaseConfirm=ref(false)
const appeals=ref([]), appealsError=ref(''), selectedAppeal=ref(null), appealNote=ref(''), appealDecision=ref('IN_REVIEW'), appealBusy=ref(false)
const appealSearch=ref(''), appealStatus=ref('ALL')
const appealSummary=computed(()=>appealCounts(appeals.value))
const visibleAppeals=computed(()=>filterAppeals(appeals.value,{state:appealStatus.value,query:appealSearch.value}))
function downloadAppeals(){
  if(!visibleAppeals.value.length)return
  if(!confirm('Download the visible grade review records? The CSV contains private student information. Store and share it only through approved institutional channels.'))return
  const url=URL.createObjectURL(new Blob([exportAppealsCsv(visibleAppeals.value)],{type:'text/csv;charset=utf-8'}))
  const link=document.createElement('a');link.href=url;link.download=`grade-appeals-quiz-${quizId.value}.csv`;document.body.appendChild(link);link.click();link.remove();setTimeout(()=>URL.revokeObjectURL(url),1000)
}
async function loadAppeals(){
  appealsError.value=''
  try{appeals.value=await api.gradeAppeals.forQuiz(quizId.value)}
  catch(e){appealsError.value=e.message||'Grade review inbox unavailable.'}
}
function selectAppeal(appeal){selectedAppeal.value=appeal;appealNote.value='';appealDecision.value=appeal.appeal_status==='OPEN'?'IN_REVIEW':'UPHELD'}
async function decideAppeal(){
  if(!selectedAppeal.value)return
  appealBusy.value=true;appealsError.value=''
  try{
    const result=await api.gradeAppeals.decide(selectedAppeal.value.appeal_id,appealDecision.value,appealNote.value)
    toast.success(result.requires_separate_amendment?'Review upheld. Official marks remain unchanged pending a separate authorized correction.':'Review decision saved.')
    selectedAppeal.value=null
    await loadAppeals()
  }catch(e){appealsError.value=e.message||'Review decision was not saved.'}
  finally{appealBusy.value=false}
}
// Phase 14: triage and feedback shortcuts. They do not auto-modify marks or release grades.
const studentSearch=ref(''),statusFilter=ref('ALL')
const statusCounts=computed(()=>rows.value.reduce((out,r)=>{const state=String(r.grading_status||'NOT_GRADED');out[state]=(out[state]||0)+1;return out},{}))
const visibleRows=computed(()=>rows.value.filter(r=>{
 const text=`${r.student_name||''} ${r.admission_no||''} ${r.attempt_no||''}`.toLowerCase()
 return (statusFilter.value==='ALL'||String(r.grading_status||'NOT_GRADED')===statusFilter.value)&&text.includes(studentSearch.value.trim().toLowerCase())
}))
const noteSuggestions=[
 'Good progress. Review the questions where marks were lost and try another practice example.',
 'Please explain your reasoning more clearly and refer to the relevant course concept.',
 'The solution is partially correct. Check the missing steps and resubmit if your instructor permits it.',
]
function addNoteSuggestion(value){
 const note=String(value||'').trim()
 if(!note)return
 const current=String(form.notes||'').trim()
 if(current.includes(note))return
 form.notes=(current?current+'\n':'')+note
}

const hasLongText = computed(() => (detail.value?.question_grades || []).some(q => q.question_type === 'LONG_TEXT'))
const hasCoding = computed(() => (detail.value?.question_grades||[]).some(q=>q.question_type==='CODING'))
const isPractice = computed(() => detail.value?.grading?.component_id == null)
const proposedScore = computed(()=>isPractice.value?Number(form.final_marks||0):computedMarks.value)
const maxPoints = computed(()=>Number(detail.value?.grading?.max_marks||0))
const releaseEligible = computed(()=>canReleaseReviewedGrade(detail.value?.grading))
const releaseMessage = computed(()=>gradeReleasePrompt(detail.value?.grading))
const adjustedScore = computed(()=>isPractice.value && Math.abs(proposedScore.value-Number(detail.value?.grading?.auto_marks||0))>0.009)
const manualAnswers = reactive({})
const computedMarks = computed(() => (detail.value?.question_grades || []).reduce((total, q) => total + (
  (q.question_type === 'LONG_TEXT' || (q.question_type === 'CODING' && manualAnswers[q.question_id]?.override))
    ? Number(manualAnswers[q.question_id]?.marks_awarded || 0)
    : Number(q.marks_awarded || 0)
), 0))

async function load(){
  loading.value=true; error.value=''
  try { rows.value=await api.quizzes.grading(quizId.value) } catch(e){error.value=e.message} finally{loading.value=false}
}
async function open(row){
  try {
    const selected=await api.quizzes.gradingDetail(row.attempt_id)
    for(const key of Object.keys(manualAnswers))delete manualAnswers[key]
    for (const q of selected.question_grades || []) {
      if (['LONG_TEXT','CODING'].includes(q.question_type)) manualAnswers[q.question_id] = {
        marks_awarded: Number(q.marks_awarded || 0),
        feedback: q.grading_note?.startsWith('Manual') ? q.grading_note : '', override:false,
      }
    }
    form.final_marks=selected.grading.final_marks
    form.notes=selected.grading.instructor_notes||''
    detail.value=selected
    integrity.value=null
    integrityError.value=''
    try { integrity.value=await api.quizzes.integritySummary(row.attempt_id) }
    catch { integrityError.value='Quiz activity reporting is unavailable; grading is unaffected.' }
  } catch(e){toast.error(e.message)}
}
async function retry(row){
  retryBusy.value=true
  try{
    const result=await api.quizzes.retryAutoGrading(Number(row.attempt_id))
    toast.success(`Suggested grading completed: ${result.auto_marks} / ${result.max_marks}.` )
    await load()
    const updated=rows.value.find(x=>Number(x.attempt_id)===Number(row.attempt_id))
    if(updated) await open(updated)
  }catch(e){toast.error(e.message)}finally{retryBusy.value=false}
}
async function review(){
  if(!detail.value)return
  busy.value=true
  try{
    const question_reviews=(detail.value.question_grades||[])
      .filter(q=>q.question_type==='LONG_TEXT'||(q.question_type==='CODING'&&manualAnswers[q.question_id]?.override))
      .map(q=>({question_id:Number(q.question_id),marks_awarded:Number(manualAnswers[q.question_id]?.marks_awarded),feedback:manualAnswers[q.question_id]?.feedback}))
    await api.quizzes.reviewGrading(detail.value.grading.attempt_id,{final_marks:isPractice.value?Number(form.final_marks):computedMarks.value,notes:form.notes,question_reviews})
    toast.success(isPractice.value?'Practice result saved in this course only.':'Graded quiz result saved.')
    await load(); await open(rows.value.find(x=>Number(x.attempt_id)===Number(detail.value.grading.attempt_id)))
  }catch(e){toast.error(e.message)}finally{busy.value=false}
}
async function release(){
  if(!detail.value || !releaseEligible.value || releaseBusy.value)return
  releaseBusy.value=true
  try{await api.quizzes.releaseGrading(detail.value.grading.attempt_id);toast.success('Marks released. Student visibility still follows the quiz mark-view switch.');releaseConfirm.value=false;await load();await open(rows.value.find(x=>Number(x.attempt_id)===Number(detail.value.grading.attempt_id)))}catch(e){toast.error(e.message)}finally{releaseBusy.value=false}
}
onMounted(async()=>{await load();await loadAppeals()})
</script>

<template>
<AppShell>
  <template #title>Quiz Grading Review</template>
  <div class="page-heading"><div><div class="eyebrow">Instructor control</div><h1>Automatic grading review</h1><p>Practice results can be adjusted and shown only in their course. Official graded quizzes continue to use question-level totals.</p></div><button class="btn btn-soft" @click="router.back()">Back</button></div>
  <div v-if="error" class="notice notice-error">{{error}}</div>
  <LoadingState v-else-if="loading" message="Loading automatic grading…" />
  <template v-else>
    <SectionCard title="Submitted attempts">
      <div class="notice notice-info" style="margin-bottom:14px">Submitted attempts that have no grading record are shown as <strong>NOT_GRADED</strong>. Use <strong>Auto-grade</strong> to calculate and store the mark without asking the student to resubmit.</div>
      <div class="form-grid form-grid-3" style="margin-bottom:14px">
        <div class="field"><label for="phase14-student-filter">Find student or attempt</label><input id="phase14-student-filter" v-model="studentSearch" class="input" placeholder="Name, admission number or attempt"/></div>
        <div class="field"><label for="phase14-status-filter">Review status</label><select id="phase14-status-filter" v-model="statusFilter" class="select"><option value="ALL">All ({{rows.length}})</option><option v-for="(count,status) in statusCounts" :key="status" :value="status">{{status.replaceAll('_',' ')}} ({{count}})</option></select></div>
        <div class="field"><label>Current queue</label><p class="help">{{visibleRows.length}} visible attempts. Select one to review; no bulk grade or release occurs.</p></div>
      </div>
      <DataTable :rows="visibleRows" :columns="[{key:'student_name',label:'Student'},{key:'admission_no',label:'Admission'},{key:'attempt_no',label:'Attempt'},{key:'auto_marks',label:'Auto marks'},{key:'final_marks',label:'Final marks'},{key:'max_marks',label:'Maximum'},{key:'grading_status',label:'Status'},{key:'submitted_at',label:'Submitted'}]">
        <template #cell-grading_status="{value}"><StatusBadge :value="value"/></template>
        <template #actions="{row}"><div style="display:flex;gap:8px;flex-wrap:wrap"><button v-if="row.grading_status==='NOT_GRADED'" class="btn btn-primary btn-sm" :disabled="retryBusy" @click="retry(row)">{{retryBusy?'Grading…':'Auto-grade'}}</button><button v-if="row.grading_status!=='NOT_GRADED'" class="btn btn-soft btn-sm" @click="open(row)">Review</button></div></template>
      </DataTable>
    </SectionCard>

    <SectionCard title="Student grade appeals" subtitle="Appeals are auditable review requests. Resolving an appeal does not silently change a released grade.">
      <div class="form-grid form-grid-3" style="margin-bottom:14px">
        <div class="field"><label for="appeal-search">Find an appeal</label><input id="appeal-search" v-model="appealSearch" class="input" placeholder="Student, admission, attempt or reason" maxlength="160" /></div>
        <div class="field"><label for="appeal-filter">Appeal state</label><select id="appeal-filter" v-model="appealStatus" class="select"><option v-for="state in appealStates" :key="state" :value="state">{{state.replaceAll('_',' ')}} ({{appealSummary[state]}})</option></select></div>
        <div class="field"><label>Review actions</label><button class="btn btn-soft btn-sm" type="button" :disabled="!visibleAppeals.length" @click="downloadAppeals">Export visible appeals CSV</button></div>
      </div>
      <p class="help" role="status" aria-live="polite">{{visibleAppeals.length}} of {{appeals.length}} appeal records visible. Review decisions never automatically change official marks. Exports contain private student data.</p>
      <p v-if="appealsError" role="alert" class="notice notice-error">{{appealsError}}</p>
      <div v-if="!visibleAppeals.length" class="help">No grade appeals match this filter.</div>
      <div v-else class="table-wrap"><table class="data-table"><thead><tr><th>Student</th><th>Attempt</th><th>Reason</th><th>Status</th><th>Action</th></tr></thead><tbody>
        <tr v-for="appeal in visibleAppeals" :key="appeal.appeal_id"><td>{{appeal.student_name}}<div class="help">{{appeal.admission_no}}</div></td><td>#{{appeal.attempt_no}}</td><td style="white-space:pre-wrap">{{appeal.reason}}</td><td>{{appeal.appeal_status}}</td><td><button v-if="canCloseAppeal(appeal.appeal_status)" class="btn btn-soft btn-sm" @click="selectAppeal(appeal)">Review</button><span v-else class="help">{{appeal.review_note || 'Closed'}}</span></td></tr>
      </tbody></table></div>
      <form v-if="selectedAppeal" class="form-grid" style="margin-top:16px" @submit.prevent="decideAppeal">
        <strong>Reviewing appeal #{{selectedAppeal.appeal_id}}</strong>
        <div class="field"><label for="appeal-decision">Decision</label><select id="appeal-decision" v-model="appealDecision" class="select"><option value="IN_REVIEW">In review</option><option value="UPHELD">Upheld (marks unchanged)</option><option value="REJECTED">Rejected</option></select></div>
        <div class="field full"><label for="appeal-note">Reasoned decision / response</label><textarea id="appeal-note" v-model="appealNote" class="textarea" :minlength="appealDecision==='IN_REVIEW'?0:20" maxlength="2000" rows="4" required /></div>
        <div style="display:flex;gap:8px"><button type="submit" class="btn btn-primary" :disabled="appealBusy || !isReasonedReview(appealNote, appealDecision)">Save decision</button><button type="button" class="btn btn-soft" @click="selectedAppeal=null">Cancel</button></div>
      </form>
    </SectionCard>
    <SectionCard v-if="detail" title="Selected attempt review" subtitle="Review the automatic score and question-level notes. Long-text answers require instructor judgement.">
      <div class="notice notice-info" style="margin-bottom:14px" aria-live="polite">
        <strong>Browser-reported quiz activity</strong>
        <template v-if="integrity"> · Page hidden: <strong>{{integrity.tab_hidden}}</strong> · Paste/drop blocked: <strong>{{integrity.paste_blocked}}</strong> · Heartbeats received: <strong>{{integrity.heartbeats_received}}</strong>. Browser reports can be incomplete or manipulated; these counts alone are not proof.</template>
        <span v-else-if="integrityError"> · {{integrityError}}</span>
        <p style="margin:6px 0 0">Counts may be incomplete or affected by device/network behavior. Do not automatically penalize students or infer cheating from these events.</p>
      </div>
      <div v-if="isPractice" class="atlas-practice-explainer"><span aria-hidden="true">◇</span><div><strong>Practice grading · this course only</strong><p>Adjust the practice score without changing official assessment marks, GPA or My Performance. Explain any change from the auto score.</p></div></div>
      <div class="atlas-grade-metrics" aria-label="Selected attempt grading overview">
        <div><span>Auto-graded</span><strong>{{detail.grading.auto_marks}}</strong><small>out of {{detail.grading.max_marks}}</small></div>
        <div><span>Proposed final</span><strong>{{proposedScore.toFixed(2)}}</strong><small>{{maxPoints?Math.round(proposedScore/maxPoints*100):0}}% of quiz maximum</small></div>
        <div><span>Review status</span><strong class="atlas-grade-status">{{detail.grading.grading_status.replaceAll('_',' ')}}</strong><small>{{isPractice?'Course-only result':'Official assessment'}}</small></div>
      </div>
      <div v-if="hasCoding" class="notice notice-info">Coding marks are suggestions from weighted behavioral tests, not proof of correctness. Inspect the submitted code and accept or adjust the marks before review.</div>
      <div v-if="hasLongText" class="notice notice-warning" style="margin-bottom:14px"><strong>Manual review needed:</strong> this attempt contains a long-text response. Review the written response and set the final mark before releasing results.</div>
      <div class="grid grid-2">
        <div class="notice notice-info">Auto: <strong>{{detail.grading.auto_marks}}</strong> / {{detail.grading.max_marks}}</div>
        <div class="notice notice-info">Status: <strong>{{detail.grading.grading_status}}</strong></div>
      </div>
      <DataTable :rows="detail.question_grades" :columns="[{key:'question_order',label:'#'},{key:'question_type',label:'Type'},{key:'marks_awarded',label:'Auto marks'},{key:'max_marks',label:'Maximum'},{key:'grading_note',label:'Feedback'}]" />
      <div v-for="q in detail.question_grades.filter(q=>['LONG_TEXT','CODING'].includes(q.question_type))" :key="q.question_id" class="card" style="margin-top:14px;padding:16px">
        <strong>Question {{q.question_order}}: {{q.question_text}}</strong>
        <div class="field" style="margin-top:10px"><label>Student's submitted answer</label><p class="notice notice-info" style="white-space:pre-wrap">{{q.response_text || '(No answer submitted)'}}</p></div>
        <p v-if="q.question_type==='CODING'" class="help">Test-based suggested marks: {{q.marks_awarded}} / {{q.max_marks}} · {{q.grading_note}}. Review the algorithm, edge cases and legitimate alternative approaches.</p><label v-if="q.question_type==='CODING'"><input type="checkbox" v-model="manualAnswers[q.question_id].override"/> Adjust suggested marks</label>
        <div v-if="q.question_type==='LONG_TEXT'||manualAnswers[q.question_id].override" class="field"><label>Manual marks (max {{q.max_marks}})</label><input v-model.number="manualAnswers[q.question_id].marks_awarded" type="number" min="0" :max="q.max_marks" step="0.01" class="input" required /></div>
        <div v-if="q.question_type==='LONG_TEXT'||manualAnswers[q.question_id].override" class="field"><label>Rubric criteria / inline feedback</label><textarea v-model="manualAnswers[q.question_id].feedback" class="textarea" maxlength="1000" placeholder="State the criteria met, missing points and feedback" required /></div>
      </div>
      <form class="form-grid" style="margin-top:18px" @submit.prevent="review">
        <div class="field"><label>Final marks {{ isPractice ? '(editable practice points)' : '(question total)' }}</label><input v-if="isPractice" v-model.number="form.final_marks" type="number" min="0" :max="detail.grading.max_marks" step="0.01" class="input" required/><input v-else :value="computedMarks.toFixed(2)" type="number" min="0" :max="detail.grading.max_marks" step="0.01" class="input" readonly/></div>
        <div class="field full"><label for="phase14-feedback-snippet">Optional feedback starter</label><select id="phase14-feedback-snippet" class="select" @change="addNoteSuggestion($event.target.value);$event.target.value=''">
          <option value="">Choose a suggestion (does not save automatically)</option><option v-for="item in noteSuggestions" :key="item" :value="item">{{item}}</option></select><small>Review and edit the text to match this student's work before saving.</small></div>
        <div class="field full"><label for="atlas-instructor-notes">Instructor notes {{adjustedScore?'· required for score changes':''}}</label><textarea id="atlas-instructor-notes" v-model="form.notes" class="textarea" maxlength="1000" :required="adjustedScore" placeholder="Explain the result or how the learner can improve."/><small v-if="adjustedScore" class="atlas-score-warning">This score differs from automatic grading. Add your reason before saving.</small></div>
        <div class="field full" style="display:flex;gap:8px"><button class="btn btn-primary" :disabled="busy||detail.grading.grading_status==='RELEASED'||(adjustedScore&&!String(form.notes||'').trim())" type="submit">{{busy?'Saving…':'Review / finalize mark'}}</button><button class="btn btn-success" :disabled="releaseBusy||!releaseEligible" type="button" @click="releaseConfirm=true">{{releaseBusy?'Releasing…':'Review & release marks'}}</button></div>
      </form>
    </SectionCard>
  </template>
  <ConfirmDialog :open="releaseConfirm" title="Confirm grade publication" :message="releaseMessage" confirm-label="Release reviewed grade" tone="danger" :busy="releaseBusy" @confirm="release" @cancel="releaseConfirm=false" />
</AppShell>
</template>
