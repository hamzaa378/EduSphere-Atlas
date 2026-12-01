<script setup>
import { computed, ref, watch, onBeforeUnmount } from 'vue'
import { auth } from '../../stores/auth.js'
import { getAuthEpoch } from '../../services/http.js'
import ProgrammingAnalyticsPanel from './ProgrammingAnalyticsPanel.vue'
import AssessmentAnalyticsPanel from './AssessmentAnalyticsPanel.vue'
import { api } from '../../services/api.js'
import SectionCard from '../SectionCard.vue'
import DataTable from '../DataTable.vue'

const props = defineProps({ offeringId: { type:Number, required:true } })
const summary = ref(null), events = ref([]), deadlines = ref([]), trends = ref(null), topics = ref(null), trajectory = ref(null)
const error = ref(''), auditError = ref(''), busy = ref(false), auditBusy = ref(false)
const report=ref(null), auditLoaded=ref(false), calendarLoaded=ref(false)
const isFlagged=row=>row.paste_blocked>0 || row.tab_hidden>=3
let requestId = 0
const percent = value => value == null ? 'No graded data' : `${Number(value).toFixed(1)}%`
const flagged = computed(() => events.value.filter(isFlagged))
const displayEvents = computed(() => [...flagged.value, ...events.value.filter(row => !isFlagged(row))])
function formatDate(value) { if(!value)return 'In progress'; const date=new Date(value);return Number.isFinite(date.getTime())?date.toLocaleString():'Unknown' }
const context=()=>({ticket:requestId,offering:props.offeringId,user:auth.state.user,epoch:getAuthEpoch()})
const current=c=>c.ticket===requestId&&c.offering===props.offeringId&&c.user===auth.state.user&&c.epoch===getAuthEpoch()
async function load() {
  ++requestId
  const c=context()
  summary.value=null; deadlines.value=[]; events.value=[]; trends.value=null; topics.value=null; trajectory.value=null; report.value=null
  auditLoaded.value=false; calendarLoaded.value=false; auditBusy.value=false; error.value=''; auditError.value=''; busy.value=false
  if(!c.user || !['ADMIN','INSTRUCTOR'].includes(c.user.role))return
  busy.value=true
  // Each completed request renders immediately; audit is loaded only on explicit request.
  async function panel(fetch, accept, label){
    try{const result=await fetch(c.offering);if(current(c))accept(result)}
    catch(e){if(current(c))error.value+=(error.value?' · ':'')+(e?.message||`${label} unavailable.`)}
  }
  await Promise.allSettled([
    panel(api.insights.offering,v=>summary.value=v,'Course analytics'),
    panel(api.insights.schedule,v=>{deadlines.value=(v.events||[]).slice(0,8);calendarLoaded.value=true},'Schedule'),
    panel(api.insights.trends,v=>trends.value=v,'Trends'),
    panel(api.insights.topics,v=>topics.value=v,'Topics'),
    panel(api.insights.topicTrajectory,v=>trajectory.value=v,'Progression'),
    panel(api.insights.assessmentReport,v=>report.value=v,'Assessment report'),
  ])
  if(current(c))busy.value=false
}
async function loadAudit(){
  const c=context()
  if(auditBusy.value||!c.user||!['ADMIN','INSTRUCTOR'].includes(c.user.role))return
  auditBusy.value=true; auditError.value=''; auditLoaded.value=false; events.value=[]
  try{const result=await api.insights.integrity(c.offering);if(current(c)){events.value=result.attempts||[];auditLoaded.value=true}}
  catch(e){if(current(c))auditError.value=e?.message||'Audit records unavailable.'}
  finally{if(current(c))auditBusy.value=false}
}
watch(()=>[props.offeringId,auth.state.user],load,{immediate:true,flush:'sync'})
onBeforeUnmount(()=>{++requestId})
</script>
<template>
  <div class="atlas-insights-page">
    <div class="studio-section-heading"><div><span class="studio-section-kicker">INSTRUCTOR TOOLS</span><h2>Course intelligence</h2></div><button class="btn btn-soft btn-sm" type="button" :disabled="busy" @click="load">{{busy?'Loading…':'Refresh overview reports'}}</button></div>
    <p class="studio-section-desc">Course-only activity. The dashboard is read-only and does not modify grades, submissions, or GPA.</p>
    <p v-if="error" class="notice notice-error" role="alert">{{error}}</p>
    <div v-if="busy" class="studio-soft-empty">Loading your course analytics…</div>
    <template v-if="summary">
      <div class="atlas-insights-stats" aria-label="Course analytics">
        <div><small>Enrolled learners</small><strong>{{summary.enrolled_students}}</strong></div>
        <div><small>Assignments</small><strong>{{summary.assignments}}</strong></div>
        <div><small>Submission versions</small><strong>{{summary.submission_versions}}</strong></div>
        <div><small>Students with submissions</small><strong>{{summary.students_with_assignment_submissions}}</strong></div>
        <div><small>Quiz attempts submitted</small><strong>{{summary.submitted_quiz_attempts}}</strong></div>
        <div><small>Attempts with valid scores</small><strong>{{summary.graded_quiz_attempts}}</strong></div>
        <div><small>Mean quiz attempt score</small><strong>{{percent(summary.average_quiz_attempt_percent)}}</strong></div>
        <div><small>Recorded attendance</small><strong>{{percent(summary.attendance_present_or_late_percent)}}</strong></div>
      </div>
      <p class="studio-radar-note">{{summary.definitions.average_quiz_attempt_percent}} {{summary.definitions.attendance_present_or_late_percent}}</p>
    </template>
    <AssessmentAnalyticsPanel v-if="report" :report="report" />
    <ProgrammingAnalyticsPanel :key="offeringId" :offering-id="offeringId" />
    <SectionCard v-if="trends" title="Learning trends · last 12 weeks" subtitle="Weekly attempts separate practice and graded quizzes. Format summaries combine both scopes; retakes count separately.">
      <div class="atlas-insights-columns">
        <div><h3>Weekly quiz attempts</h3><p v-if="!trends.weekly_attempts.length" class="muted">No submitted attempts in this period.</p>
          <DataTable v-else :rows="trends.weekly_attempts" :columns="[{key:'week',label:'ISO week'},{key:'kind',label:'Assessment'},{key:'submitted_attempts',label:'Submitted'},{key:'scored_attempts',label:'Scored'},{key:'mean_percent',label:'Mean score'}]">
            <template #cell-mean_percent="{value}">{{percent(value)}}</template>
          </DataTable></div>
        <div><h3>Performance by question format</h3><p v-if="!trends.question_types.length" class="muted">No graded question-level responses in this period.</p>
          <DataTable v-else :rows="trends.question_types" :columns="[{key:'question_type',label:'Format'},{key:'graded_responses',label:'Responses'},{key:'mean_percent',label:'Mean score'}]">
            <template #cell-mean_percent="{value}">{{percent(value)}}</template>
          </DataTable></div>
      </div>
      <small class="studio-radar-note">{{trends.definitions.mean_percent}} {{trends.definitions.question_types}}</small>
    </SectionCard>
    <SectionCard v-if="topics" title="Mastery by academic topic" subtitle="Instructor-tagged learning topics; practice and graded marks remain separate. This is not a GPA calculation.">
      <p v-if="!topics.topics?.length" class="muted">Tag questions in the question bank to start collecting topic-level evidence.</p>
      <DataTable v-else :rows="topics.topics" :columns="[{key:'topic',label:'Topic'},{key:'kind',label:'Scope'},{key:'responses',label:'Scored answers'},{key:'students',label:'Students'},{key:'mean_percent',label:'Mean score'},{key:'guidance',label:'Interpretation'}]">
        <template #cell-mean_percent="{value}">{{percent(value)}}</template>
      </DataTable>
      <small class="studio-radar-note">{{topics.definitions.topics}} {{topics.definitions.samples}} Analysis is read-only.</small>
    </SectionCard>
    <SectionCard v-if="trajectory" title="Weekly topic progression · 12 weeks" subtitle="Graded and practice results are separate. Instructor averages for cohorts smaller than three students are suppressed.">
      <p v-if="trajectory.truncated" class="notice notice-info" role="status">Partial topic history: only the first 250 groups are included.</p>
      <p v-if="!trajectory.rows?.length" class="muted">No released or graded topic evidence within the last 84 days.</p>
      <DataTable v-else :rows="trajectory.rows" :columns="[{key:'week',label:'ISO week'},{key:'topic',label:'Topic'},{key:'kind',label:'Assessment'},{key:'responses',label:'Responses'},{key:'mean_percent',label:'Average'},{key:'suppressed',label:'Privacy'}]">
        <template #cell-mean_percent="{value}">{{percent(value)}}</template>
        <template #cell-suppressed="{value}">{{value?'Small cohort hidden':'—'}}</template>
      </DataTable>
      <small class="studio-radar-note">{{trajectory.note}}</small>
    </SectionCard>
    <div class="atlas-insights-columns">
      <SectionCard title="Upcoming course schedule" subtitle="Only published dates are listed; undated quizzes will not appear.">
        <div v-if="!calendarLoaded" class="studio-soft-empty">{{busy?'Loading schedule…':'Schedule unavailable.'}}</div>
        <div v-else-if="!deadlines.length" class="studio-soft-empty">No deadlines in the next 90 days.</div>
        <div v-else class="atlas-insights-list"><div v-for="event in deadlines" :key="event.id" class="atlas-insights-schedule-row"><strong>{{event.title}}</strong><small>{{event.kind.replace('_',' ')}} · {{event.all_day?`${String(event.at).slice(0,10)} (date only)`:formatDate(event.at)}}{{event.individual_extension?' · Individual extension':''}}</small></div></div>
      </SectionCard>
      <SectionCard title="Assessment integrity observations" subtitle="Browser activity is an imperfect signal, not proof of misconduct.">
        <p v-if="auditError" class="notice notice-error" role="alert">{{auditError}}</p>
        <button v-if="!auditBusy" type="button" class="btn btn-soft btn-sm" @click="loadAudit">{{auditLoaded?'Refresh activity observations':'Load activity observations'}}</button>
        <p v-else-if="auditBusy" class="studio-soft-empty">Loading activity counts…</p>
        <template v-if="auditLoaded"><p class="studio-section-desc">{{events.length}} recent attempts loaded (maximum 100, last 90 days) · {{flagged.length}} suggested for manual review.</p>
          <DataTable :rows="displayEvents" :columns="[
            {key:'student_username',label:'Student'}, {key:'quiz_title',label:'Quiz'},
            {key:'attempt_no',label:'Attempt'}, {key:'tab_hidden',label:'Tab hidden'},
            {key:'paste_blocked',label:'Paste blocked'}, {key:'heartbeats_received',label:'Heartbeats'},
            {key:'submitted_at',label:'Submitted'}]">
            <template #cell-submitted_at="{value}">{{formatDate(value)}}</template>
          </DataTable>
        </template>
        <small class="studio-radar-note">Events may be incomplete or manipulated, especially when the browser is offline or modified. Never automatically penalize a student from these counts.</small>
      </SectionCard>
    </div>
  </div>
</template>
