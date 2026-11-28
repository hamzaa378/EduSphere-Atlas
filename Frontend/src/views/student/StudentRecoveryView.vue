<script setup>
import { computed, nextTick, onMounted, ref, watch } from 'vue'
import { useRoute } from 'vue-router'
import AppShell from '../../components/AppShell.vue'
import { auth } from '../../stores/auth.js'
import { api } from '../../services/api.js'
import { formatRecoveryReceipt } from '../../utils/phase32Academic.js'
import { recoveryCatalog, recoveryChoices, findRecoverySelection, recoveryChoiceLabel } from '../../utils/phase33Recovery.js'

const route = useRoute()
const kind = ref(route.query.kind === 'assignment' ? 'assignment' : 'quiz')
const selectedId = ref('')
const courseFilter = ref('')
const search = ref('')
const catalog = ref({assignments:[],quizzes:[]})
const catalogBusy = ref(false)
const catalogError = ref('')
const receipt = ref(null)
const receiptError = ref('')
const receiptBusy = ref(false)
const checkedAt = ref('')
const copied = ref(false)
let catalogEpoch = 0
let receiptEpoch = 0

const available = computed(() => recoveryChoices(catalog.value,kind.value,courseFilter.value,search.value))
const selected = computed(() => findRecoverySelection(catalog.value,kind.value,selectedId.value))
const courses = computed(() => {
  const rows = kind.value === 'assignment' ? catalog.value.assignments : catalog.value.quizzes
  const seen = new Map()
  for (const row of rows) seen.set(String(row.offering_id),{id:row.offering_id,label:`${row.course_code} · ${row.course_name}`})
  return [...seen.values()].sort((a,b)=>a.label.localeCompare(b.label))
})
const receiptText = computed(() => receipt.value ? formatRecoveryReceipt(kind.value,receipt.value) : '')
const activityName = computed(() => recoveryChoiceLabel(kind.value,selected.value))
const activityUrl = computed(() => selected.value ? (kind.value === 'quiz'
  ? `/student/quizzes/${selected.value.quiz_id}`
  : `/offerings/${selected.value.offering_id}?tab=assignments&assignment=${selected.value.id}`) : '')

function resetReceipt() {
  receiptEpoch += 1
  receipt.value = null
  receiptError.value = ''
  receiptBusy.value = false
  checkedAt.value = ''
  copied.value = false
}
function selectDeepLink() {
  const fromUrl = String(route.query.id || '')
  const match = findRecoverySelection(catalog.value,kind.value,fromUrl)
  selectedId.value = match ? String(match.id) : ''
}
async function loadActivities() {
  const current = ++catalogEpoch
  resetReceipt()
  catalogBusy.value = true
  catalogError.value = ''
  catalog.value = {assignments:[],quizzes:[]}
  selectedId.value = ''
  try {
    const result = recoveryCatalog(await api.academicSuite.recoveryOptions())
    if (current !== catalogEpoch) return
    catalog.value = result
    selectDeepLink()
  } catch (err) {
    if (current === catalogEpoch) catalogError.value = err?.message || 'Unable to load your activities.'
  } finally { if (current === catalogEpoch) catalogBusy.value = false }
}
function changeKind() {
  selectedId.value = ''
  courseFilter.value = ''
  search.value = ''
  resetReceipt()
}
async function checkReceipt() {
  const item = selected.value
  if (!item || receiptBusy.value) return
  const current = ++receiptEpoch
  const activeKind = kind.value
  receiptBusy.value = true
  receiptError.value = ''
  receipt.value = null
  copied.value = false
  try {
    const response = activeKind === 'quiz' ? await api.academicSuite.quizReceipt(item.id)
      : await api.academicSuite.assignmentReceipt(item.id)
    if (current !== receiptEpoch) return
    receipt.value = response
    checkedAt.value = new Date().toLocaleString()
  } catch (err) {
    if (current === receiptEpoch) receiptError.value = err?.message || 'Unable to verify the server record.'
  } finally { if (current === receiptEpoch) receiptBusy.value = false }
}
async function copyReceipt() {
  if (!receiptText.value) return
  try { await navigator.clipboard.writeText(`${activityName.value}\n${receiptText.value}`); copied.value = true }
  catch { receiptError.value = 'Clipboard unavailable. Select the visible text to copy it.' }
}
watch(kind,changeKind)
watch(selectedId,resetReceipt)
watch([courseFilter,search],()=>{
  if (selectedId.value && !available.value.some(row => String(row.id) === selectedId.value)) selectedId.value = ''
  resetReceipt()
})
watch(() => route.fullPath, async () => {
  const next = route.query.kind === 'assignment' ? 'assignment' : 'quiz'
  if (next !== kind.value) { kind.value = next; await nextTick() }
  courseFilter.value = ''
  search.value = ''
  resetReceipt()
  selectDeepLink()
})
watch(() => `${auth.state.user?.username || ''}|${auth.state.user?.role || ''}`, () => {
  catalogEpoch++
  catalog.value = {assignments:[],quizzes:[]}
  selectedId.value = ''
  resetReceipt()
  if (auth.state.user?.role === 'STUDENT') loadActivities()
})
onMounted(loadActivities)
</script>

<template>
<AppShell>
  <template #title>Submission recovery</template>
  <div class="page-heading"><div>
    <div class="eyebrow">Submission safety</div>
    <h1>Find and verify your submitted work</h1>
    <p>Select a course and activity by name. You never need to enter an assignment ID or attempt ID.</p>
  </div></div>
  <section class="card recovery-card">
    <div class="recovery-help"><strong>Unsure whether your submission was saved?</strong>
      <p>This page checks authoritative server state. Local drafts and browser notifications are not proof of submission.</p>
    </div>
    <div class="recovery-controls">
      <div class="field"><label for="rec-kind">Activity type</label>
        <select id="rec-kind" class="select" v-model="kind"><option value="assignment">Assignments</option><option value="quiz">Quiz attempts</option></select></div>
      <div class="field"><label for="rec-course">Course</label>
        <select id="rec-course" class="select" v-model="courseFilter" :disabled="catalogBusy">
          <option value="">All my courses</option><option v-for="course in courses" :key="course.id" :value="String(course.id)">{{course.label}}</option>
        </select></div>
      <div class="field"><label for="rec-search">Find an activity</label>
        <input id="rec-search" class="input" v-model="search" maxlength="120" placeholder="Search by title or course" :disabled="catalogBusy" /></div>
    </div>
    <div v-if="catalogBusy" role="status" class="notice notice-info">Finding the activities available to your account…</div>
    <div v-if="catalogError" role="alert" class="notice notice-error">{{catalogError}} <button type="button" class="btn btn-soft btn-sm" @click="loadActivities">Try again</button></div>
    <div v-if="!catalogBusy && !catalogError" class="field">
      <label for="rec-activity">{{kind==='quiz'?'Your quiz attempt':'Your assignment'}}</label>
      <select id="rec-activity" class="select" v-model="selectedId" :disabled="available.length===0">
        <option value="">Select by activity name</option>
        <option v-for="row in available" :key="row.id" :value="String(row.id)">{{recoveryChoiceLabel(kind,row)}}</option>
      </select>
      <p v-if="available.length===0" role="status" class="help">
        {{(kind==='assignment'?catalog.assignments:catalog.quizzes).length===0
          ? kind==='quiz' ? 'You have no recorded quiz attempts yet. Start a quiz from its course.' : 'No available assignments were found for your enrolled courses.'
          : 'No activities match those filters. Clear the search or choose another course.'}}
      </p>
    </div>
    <div class="recovery-actions">
      <button class="btn btn-primary" type="button" :disabled="!selected || receiptBusy || catalogBusy" @click="checkReceipt">{{receiptBusy?'Checking server…':'Check submission status'}}</button>
      <button class="btn btn-soft" type="button" :disabled="catalogBusy" @click="loadActivities">Refresh activity list</button>
      <RouterLink class="btn btn-soft" to="/student/quiz-attempts">My quiz history</RouterLink>
    </div>
    <div v-if="receiptError" class="notice notice-error" role="alert">{{receiptError}}</div>
    <div v-if="receipt" class="notice notice-info" role="status">
      <h2>{{activityName}}</h2>
      <template v-if="kind==='quiz'">
        <p><strong>Server status:</strong> {{receipt.status}} · {{receipt.saved_response_count}} saved response records.</p>
        <p v-if="receipt.status==='IN_PROGRESS'">You can return to your quiz, if its deadline has not passed.</p>
        <p v-else-if="receipt.status==='FINALIZATION_REQUIRED'">The answer window has closed. Open the quiz to finalize work if allowed.</p>
        <p v-else-if="receipt.status==='SUBMITTED'">Submission confirmed. Do not submit again.</p>
      </template>
      <template v-else>
        <p><strong>{{receipt.submissions?.length||0}}</strong> recent recorded submission{{receipt.submissions?.length===1?'':'s'}}.</p>
        <p v-for="row in receipt.submissions||[]" :key="row.submission_id">Version {{row.submission_version}} · {{row.submission_status}} <span v-if="row.submitted_at">· {{new Date(row.submitted_at).toLocaleString()}}</span></p>
        <p v-if="!receipt.submissions?.length">No server-confirmed submission found. Check the assignment and your local draft before retrying.</p>
      </template>
      <p class="help">{{receipt.message}}</p>
      <p v-if="checkedAt" class="help">Last checked: {{checkedAt}}</p>
      <div class="recovery-actions">
        <button class="btn btn-secondary" type="button" :disabled="receiptBusy" @click="checkReceipt">Recheck server state</button>
        <RouterLink v-if="activityUrl" class="btn btn-soft" :to="activityUrl">Open activity</RouterLink>
        <button type="button" class="btn btn-soft" @click="copyReceipt">{{copied?'Receipt copied':'Copy receipt summary'}}</button>
      </div>
      <p class="help">{{receiptText}}</p>
    </div>
  </section>
</AppShell>
</template>

<style scoped>
.recovery-card{padding:24px;max-width:1040px}
.recovery-help{padding:12px 16px;border-radius:10px;background:var(--surface-soft,#f3f7f8);margin-bottom:18px}
.recovery-help p{margin:6px 0 0}
.recovery-controls{display:grid;grid-template-columns:1fr 1fr 1.3fr;gap:14px;margin-bottom:16px}
.recovery-actions{display:flex;gap:10px;flex-wrap:wrap;margin:15px 0}
@media(max-width:850px){.recovery-controls{grid-template-columns:1fr 1fr}}
@media(max-width:550px){.recovery-controls{grid-template-columns:1fr}.recovery-card{padding:16px}.recovery-actions>*{width:100%;text-align:center}}
</style>
