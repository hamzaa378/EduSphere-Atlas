<script setup>
import { computed, reactive, ref, watch, onUnmounted } from 'vue'
import { filterActivities } from '../../utils/lmsActivityFilters.js'
import SectionCard from '../SectionCard.vue'
import QuizAuthoringLayout from './QuizAuthoringLayout.vue'
import QuizReadinessReport from './QuizReadinessReport.vue'
import { getAuthEpoch } from '../../services/http.js'
import { auth } from '../../stores/auth.js'
import InstructorPresetBar from '../InstructorPresetBar.vue'
import DataTable from '../DataTable.vue'
import StatusBadge from '../StatusBadge.vue'
import ConfirmDialog from '../ConfirmDialog.vue'
import { api } from '../../services/api.js'
import { toast } from '../../stores/toast.js'
const props=defineProps({quizzes:{type:Array,default:()=>[]},quizComponents:{type:Array,default:()=>[]},offeringId:{type:Number,required:true},isInstructor:Boolean,isStudent:Boolean,canCreate:{type:Boolean,default:true},createBlockedMessage:{type:String,default:''}})
const activityKind=ref('ALL'),activitySearch=ref('')
const filteredQuizzes=computed(()=>filterActivities(props.quizzes,{kind:activityKind.value,query:activitySearch.value,titleKey:'quiz_title'}))
const emit=defineEmits(['refresh'])
const creating=ref(false), visibilityBusy=ref(false), confirm=reactive({open:false,quiz:null,field:''})
const practiceResults=ref([]), practiceError=ref('')
const previewQuiz=ref(null)
const auditReport=ref(null),auditError=ref(''),auditBusy=ref(false)
let auditGeneration=0
function clearAudit(){previewQuiz.value=null;auditGeneration++;auditReport.value=null;auditError.value='';auditBusy.value=false}
async function inspectQuiz(q){
  clearAudit();const ticket=auditGeneration,epoch=getAuthEpoch(),offering=props.offeringId
  const current=()=>ticket===auditGeneration&&epoch===getAuthEpoch()&&offering===props.offeringId
  auditBusy.value=true
  try{const result=await api.quizzes.assessmentReadiness(q.quiz_id);if(current()){
    if(Number(result?.quiz_id)!==Number(q.quiz_id)||!Array.isArray(result?.question_findings))throw Error('Incomplete assessment report.')
    auditReport.value=result
  }}catch(e){if(current())auditError.value=e.message||'Assessment readiness unavailable.'}
  finally{if(current())auditBusy.value=false}
}
watch(()=>[props.offeringId,props.isStudent,auth.state.user?.username,auth.state.user?.role],clearAudit)
onUnmounted(clearAudit)

const poolState=ref(null),poolBusy=ref(false),poolError=ref(''),poolDraw=ref('')
async function openPool(q){
  poolBusy.value=true;poolError.value='';poolState.value=null
  try { poolState.value=await api.quizzes.pool(q.quiz_id);poolDraw.value=poolState.value.draw_count??'' }
  catch(e){poolError.value=e.message}
  finally{poolBusy.value=false}
}
async function savePool(){
  if(!poolState.value||poolBusy.value)return
  const count=poolDraw.value===''||poolDraw.value===null?null:Number(poolDraw.value)
  if(count!==null&&(!Number.isSafeInteger(count)||count<1||count>500)){
    toast.error('Choose 1–500 questions, or leave blank to include the entire pool.');return
  }
  poolBusy.value=true
  try {
    await api.quizzes.setPoolDraw(poolState.value.quiz_id,count)
    await openPool({quiz_id:poolState.value.quiz_id})
    toast.success('Pool selection saved.');emit('refresh')
  } catch(e){poolError.value=e.message;toast.error(e.message)}finally{poolBusy.value=false}
}
async function removePoolQuestion(q){
  if(!poolState.value||poolBusy.value)return
  if(!window.confirm(`Detach question ${q.question_id} from this practice quiz? This is available only before the first attempt.`))return
  poolBusy.value=true
  try{await api.quizzes.detachPoolQuestion(poolState.value.quiz_id,q.question_id)
    await openPool({quiz_id:poolState.value.quiz_id});emit('refresh');toast.success('Question detached.')}
  catch(e){poolError.value=e.message;toast.error(e.message)}finally{poolBusy.value=false}
}

watch(() => [props.offeringId, props.isStudent], async ([offeringId,isStudent]) => {
  practiceResults.value=[];practiceError.value=''
  if (!isStudent || !offeringId) return
  try { const res=await api.quizzes.practiceAttempts(offeringId);practiceResults.value=res?.attempts||[] }
  catch(e) { practiceError.value=e.message }
}, {immediate:true})
const form=reactive({mode:'PRACTICE',component_id:'',quiz_title:'',open_at:'',close_at:'',duration_minutes:30,max_attempts:3,randomize_questions:'N',question_draw_count:null})
function applyQuizPreset(preset){Object.assign(form,{...preset,mode:'PRACTICE',component_id:'',open_at:'',close_at:''})}
async function create(){if(form.open_at&&form.close_at&&form.close_at<=form.open_at){toast.error('Quiz close time must be after open time.');return}creating.value=true;try{await api.quizzes.create({...form,question_draw_count:form.mode==='PRACTICE'?form.question_draw_count:null,component_id:form.mode==='PRACTICE'?null:form.component_id,offering_id:props.offeringId,open_at:form.open_at?`${form.open_at}:00`:null,close_at:form.close_at?`${form.close_at}:00`:null});toast.success('Quiz created.');Object.assign(form,{mode:'PRACTICE',component_id:'',quiz_title:'',open_at:'',close_at:'',duration_minutes:30,max_attempts:3,randomize_questions:'N',question_draw_count:null});emit('refresh')}catch(e){toast.error(e.message)}finally{creating.value=false}}
async function toggleRandomization(q){
  if(!window.confirm(`Change question randomization for ${q.quiz_title}? This is blocked after attempts begin.`))return
  try{await api.quizzes.randomization(q.quiz_id,q.randomize_questions==='Y'?'N':'Y');toast.success('Question order preference saved.');emit('refresh')}
  catch(e){toast.error(e.message)}
}
function askVisibility(q,field){Object.assign(confirm,{open:true,quiz:q,field})}
async function applyVisibility(){const q=confirm.quiz,field=confirm.field;confirm.open=false;visibilityBusy.value=true;try{await api.quizzes.visibility(q.quiz_id,{allow_mark_view:field==='mark'?(q.allow_mark_view==='Y'?'N':'Y'):q.allow_mark_view,allow_answer_review:field==='review'?(q.allow_answer_review==='Y'?'N':'Y'):q.allow_answer_review});toast.success('Quiz visibility updated.');emit('refresh')}catch(e){toast.error(e.message)}finally{visibilityBusy.value=false}}
</script>
<template>
  <div v-if="isInstructor && !canCreate && createBlockedMessage" class="notice notice-info">{{ createBlockedMessage }}</div>
  <SectionCard v-if="isInstructor && canCreate" title="Create quiz">
    <form class="form-grid form-grid-3" @submit.prevent="create">
      <div class="field"><label>Quiz type</label><select v-model="form.mode" class="select"><option value="PRACTICE">Practice · no course marks</option><option value="GRADED">Graded · assessment component</option></select></div>
      <div v-if="form.mode==='GRADED'" class="field"><label>Assessment</label><select v-model="form.component_id" class="select" required><option value="" disabled>Select assessment</option><option v-for="c in quizComponents" :key="c.component_id" :value="c.component_id">{{c.component_name}} · {{c.max_marks}} marks</option></select><small v-if="!quizComponents.length">No unused quiz assessment components</small></div>
      <div class="field"><label>Title</label><input v-model="form.quiz_title" class="input" required /></div>
      <div class="field"><label>Max attempts</label><input v-model.number="form.max_attempts" type="number" min="1" class="input" /></div>
      <div class="field"><label>Open at</label><input v-model="form.open_at" type="datetime-local" class="input" /></div>
      <div class="field"><label>Close at</label><input v-model="form.close_at" type="datetime-local" class="input" /></div>
      <div class="field"><label>Question order</label><select v-model="form.randomize_questions" class="select"><option value="N">Instructor order</option><option value="Y">Randomized for each attempt</option></select></div>
      <div v-if="form.mode==='PRACTICE'" class="field"><label>Questions per attempt (optional)</label><input v-model.number="form.question_draw_count" type="number" min="1" max="500" class="input" placeholder="Leave blank to use all attached questions"/><small>You choose the pool size by attaching questions (up to 500), and the independently drawn count can be changed until the first attempt. All pooled MCQs need equal points.</small></div>
      <div class="field"><label>Duration (minutes)</label><input v-model.number="form.duration_minutes" type="number" min="1" class="input" /></div>
      <InstructorPresetBar kind="quiz" :value="form" @apply="applyQuizPreset" />
      <div class="field full" style="display:flex;gap:8px"><button class="btn btn-primary" type="submit" :disabled="creating">{{creating?'Creating…':'Create quiz'}}</button><RouterLink class="btn btn-secondary" to="/question-bank">Open question bank</RouterLink></div>
    </form>
  </SectionCard>

  <SectionCard title="Quizzes">
    <div class="form-grid form-grid-3"><label class="field">Find quiz<input v-model="activitySearch" type="search" class="input" /></label><label class="field">Assessment type<select v-model="activityKind" class="select"><option value="ALL">All</option><option value="PRACTICE">Practice</option><option value="GRADED">Graded</option></select></label></div><p class="help" role="status">{{filteredQuizzes.length}} of {{quizzes.length}} quizzes</p>
    <DataTable :rows="filteredQuizzes" :searchable="false" :columns="[{key:'quiz_title',label:'Quiz'},{key:'is_practice',label:'Type'},{key:'open_at',label:'Open'},{key:'close_at',label:'Close'},{key:'duration_minutes',label:'Minutes'},{key:'max_attempts',label:'Attempts'},{key:'randomize_questions',label:'Random order'},{key:'question_draw_count',label:'Draw count'},{key:'allow_mark_view',label:'Marks visible'},{key:'allow_answer_review',label:'Review visible'}]">
      <template #cell-randomize_questions="{value}">{{value==='Y'?'Per attempt':'Instructor order'}}</template>
      <template #cell-is_practice="{value}">{{value==='Y'?'Practice':'Graded'}}</template>
      <template #cell-allow_mark_view="{value}"><StatusBadge :value="value" /></template><template #cell-allow_answer_review="{value}"><StatusBadge :value="value" /></template>
      <template #actions="{row}"><RouterLink v-if="isStudent" class="btn btn-primary btn-sm" :to="`/student/quizzes/${row.quiz_id}`">Take quiz</RouterLink><template v-else><button class="btn btn-soft btn-sm" type="button" :disabled="auditBusy" @click="inspectQuiz(row)">Check readiness</button><button class="btn btn-soft btn-sm" type="button" @click="previewQuiz=row.quiz_id">Preview layout</button><RouterLink class="btn btn-soft btn-sm" :to="`/instructor/quizzes/${row.quiz_id}/grading`">Review auto grades</RouterLink><button v-if="row.is_practice==='Y'" class="btn btn-soft btn-sm" @click="openPool(row)">Manage pool</button><button class="btn btn-soft btn-sm" @click="toggleRandomization(row)">{{row.randomize_questions==='Y'?'Use fixed order':'Randomize questions'}}</button><button class="btn btn-soft btn-sm" :disabled="visibilityBusy" @click="askVisibility(row,'mark')">{{ row.allow_mark_view==='Y' ? 'Hide marks' : 'Show marks' }}</button><button class="btn btn-soft btn-sm" :disabled="visibilityBusy" @click="askVisibility(row,'review')">{{ row.allow_answer_review==='Y' ? 'Disable response review' : 'Allow response review' }}</button></template></template>
    </DataTable>
  </SectionCard>
  <p v-if="!isStudent && auditError" class="notice notice-error" role="alert">{{auditError}}</p>
  <p v-if="!isStudent && auditBusy" role="status">Checking assessment…</p>
  <template v-if="!isStudent && previewQuiz"><button class="btn btn-secondary" type="button" @click="previewQuiz=null">Close layout</button><QuizAuthoringLayout :key="previewQuiz" :quiz-id="previewQuiz"/></template>
  <QuizReadinessReport v-if="!isStudent && auditReport" :key="auditReport.quiz_id" :report="auditReport" />
  <SectionCard v-if="isInstructor && (poolState || poolError || poolBusy)" title="Practice question pool manager" subtitle="The pool size is the number of attached questions. You choose how many each attempt receives; the server draws a fresh set and freezes it for that attempt.">
    <p v-if="poolError" class="notice notice-error" role="alert">{{poolError}}</p>
    <p v-if="poolBusy" class="help" role="status">Loading or saving pool…</p>
    <template v-if="poolState">
      <div class="metric-list"><div class="metric-pair"><span>Quiz</span><strong>{{poolState.quiz_title}}</strong></div><div class="metric-pair"><span>Attached questions</span><strong>{{poolState.pool_size}} / {{poolState.max_pool_size}}</strong></div><div class="metric-pair"><span>Status</span><strong>{{poolState.has_attempts?'Locked after attempt':'Editable before first attempt'}}</strong></div></div>
      <div v-if="poolState.issues?.length" class="notice notice-info"><strong>Before students can start:</strong><ul><li v-for="(issue,i) in poolState.issues" :key="i">{{issue}}</li></ul></div>
      <form class="form-grid" @submit.prevent="savePool">
        <div class="field"><label>Randomly draw per student attempt (1–500)</label><input v-model="poolDraw" type="number" min="1" max="500" step="1" class="input" placeholder="Blank = all attached questions" :disabled="poolState.has_attempts"/><small>Pool size can be increased or decreased using the Question Bank. Setting a draw count does not automatically create questions.</small></div>
        <div class="field" style="align-self:end"><button class="btn btn-primary" type="submit" :disabled="poolBusy||poolState.has_attempts">Save draw count</button></div>
        <div class="field"><RouterLink class="btn btn-secondary" to="/question-bank">Add questions from bank</RouterLink></div>
      </form>
      <DataTable :rows="poolState.questions" :columns="[{key:'question_order',label:'Order'},{key:'question_text',label:'Question'},{key:'question_marks',label:'Marks'},{key:'question_type',label:'Type'}]" empty="No questions attached yet.">
        <template #actions="{row}"><button class="btn btn-soft btn-sm" type="button" :disabled="poolBusy||poolState.has_attempts" @click="removePoolQuestion(row)">Detach</button></template>
      </DataTable>
    </template>
  </SectionCard>
  <SectionCard v-if="isStudent" title="My course practice quiz results" subtitle="Practice scores belong to this course only. They do not appear in My Performance, GPA or the official gradebook.">
    <div v-if="practiceError" class="notice notice-error">{{practiceError}}</div>
    <div v-else-if="!practiceResults.length" class="notice notice-info">No submitted practice attempts in this course yet.</div>
    <DataTable v-else :rows="practiceResults" :columns="[{key:'quiz_title',label:'Quiz'},{key:'attempt_no',label:'Attempt'},{key:'submitted_at',label:'Submitted',type:'datetime'},{key:'marks_obtained',label:'Practice points'},{key:'grading_status',label:'Status'}]">
      <template #cell-marks_obtained="{row}">{{row.marks_visible?`${row.marks_obtained} / ${row.max_marks}`:'Not available yet'}}</template>
    </DataTable>
  </SectionCard>
  <ConfirmDialog :open="confirm.open" title="Change quiz visibility?" :message="`This will ${confirm.field==='mark'?'change mark visibility (after closure or all attempts submitted)':'change submitted-response visibility'} for ${confirm.quiz?.quiz_title||'this quiz'}.`" confirm-label="Apply change" :busy="visibilityBusy" @cancel="confirm.open=false" @confirm="applyVisibility" />
</template>
