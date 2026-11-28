<script setup>
import { computed, ref, watch } from 'vue'
import { api } from '../../services/api.js'
import SectionCard from '../SectionCard.vue'
import DataTable from '../DataTable.vue'

const props = defineProps({ offeringId: { type:Number, required:true } })
const summary = ref(null), events = ref([]), deadlines = ref([]), trends = ref(null), topics = ref(null), trajectory = ref(null)
const error = ref(''), auditError = ref(''), busy = ref(false), auditBusy = ref(false)
let requestId = 0
const percent = value => value == null ? 'No graded data' : `${Number(value).toFixed(1)}%`
const flagged = computed(() => events.value.filter(row => row.paste_blocked > 0 || row.tab_hidden >= 3))
const displayEvents = computed(() => [...flagged.value, ...events.value.filter(row => !flagged.value.includes(row))])
function formatDate(value) { if(!value)return 'In progress'; const date=new Date(value);return Number.isFinite(date.getTime())?date.toLocaleString():'Unknown' }
async function load() {
  const ticket = ++requestId
  summary.value = null; deadlines.value = []; events.value = []; trends.value = null; topics.value = null; trajectory.value = null
  busy.value = true; auditBusy.value = true; error.value = ''; auditError.value = ''
  const [metrics,audit,calendar,history,mastery,progress] = await Promise.allSettled([
    api.insights.offering(props.offeringId),
    api.insights.integrity(props.offeringId),
    api.insights.schedule(props.offeringId),
    api.insights.trends(props.offeringId),
    api.insights.topics(props.offeringId),
    api.insights.topicTrajectory(props.offeringId),
  ])
  if(ticket!==requestId)return
  if(metrics.status==='fulfilled')summary.value=metrics.value
  else error.value=metrics.reason?.message||'Course analytics unavailable.'
  if(audit.status==='fulfilled')events.value=audit.value.attempts||[]
  else auditError.value=audit.reason?.message||'Audit records unavailable.'
  if(calendar.status==='fulfilled')deadlines.value=(calendar.value.events||[]).slice(0,8)
  else error.value += (error.value?' · ':'')+(calendar.reason?.message||'Course schedule unavailable.')
  if(history.status==='fulfilled')trends.value=history.value
  else error.value += (error.value?' · ' : '')+(history.reason?.message||'Trends unavailable.')
  if(mastery.status==='fulfilled')topics.value=mastery.value
  else error.value+=(error.value?' · ':'')+(mastery.reason?.message||'Topic reports unavailable.')
  if(progress.status==='fulfilled')trajectory.value=progress.value
  else error.value+=(error.value?' · ':'')+(progress.reason?.message||'Topic progression unavailable.')
  busy.value=false; auditBusy.value=false
}
watch(() => props.offeringId, load, {immediate:true})
</script>
<template>
  <div class="atlas-insights-page">
    <div class="studio-section-heading"><div><span class="studio-section-kicker">INSTRUCTOR TOOLS</span><h2>Course intelligence</h2></div><button class="btn btn-soft btn-sm" type="button" :disabled="busy" @click="load">{{busy?'Loading…':'Refresh reports'}}</button></div>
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
        <div><small>Graded attempts</small><strong>{{summary.graded_quiz_attempts}}</strong></div>
        <div><small>Mean quiz attempt score</small><strong>{{percent(summary.average_quiz_attempt_percent)}}</strong></div>
        <div><small>Recorded attendance</small><strong>{{percent(summary.attendance_present_or_late_percent)}}</strong></div>
      </div>
      <p class="studio-radar-note">{{summary.definitions.average_quiz_attempt_percent}} {{summary.definitions.attendance_present_or_late_percent}}</p>
    </template>
    <SectionCard v-if="trends" title="Learning trends · last 12 weeks" subtitle="Practice and graded quizzes remain separate. Retakes count as separate attempts; formats are not academic topics.">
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
      <p v-if="!trajectory.rows?.length" class="muted">No released or graded topic evidence within the last 84 days.</p>
      <DataTable v-else :rows="trajectory.rows" :columns="[{key:'week',label:'ISO week'},{key:'topic',label:'Topic'},{key:'kind',label:'Assessment'},{key:'responses',label:'Responses'},{key:'mean_percent',label:'Average'},{key:'suppressed',label:'Privacy'}]">
        <template #cell-mean_percent="{value}">{{percent(value)}}</template>
        <template #cell-suppressed="{value}">{{value?'Small cohort hidden':'—'}}</template>
      </DataTable>
      <small class="studio-radar-note">{{trajectory.note}}</small>
    </SectionCard>
    <div class="atlas-insights-columns">
      <SectionCard title="Upcoming course schedule" subtitle="Only published dates are listed; undated quizzes will not appear.">
        <div v-if="!deadlines.length" class="studio-soft-empty">No deadlines in the next 90 days.</div>
        <div v-else class="atlas-insights-list"><div v-for="event in deadlines" :key="event.id" class="atlas-insights-schedule-row"><strong>{{event.title}}</strong><small>{{event.kind.replace('_',' ')}} · {{event.all_day?`${String(event.at).slice(0,10)} (date only)`:formatDate(event.at)}}{{event.individual_extension?' · Individual extension':''}}</small></div></div>
      </SectionCard>
      <SectionCard title="Assessment integrity observations" subtitle="Browser activity is an imperfect signal, not proof of misconduct.">
        <p v-if="auditError" class="notice notice-error" role="alert">{{auditError}}</p>
        <p v-else-if="auditBusy" class="studio-soft-empty">Loading activity counts…</p>
        <template v-else><p class="studio-section-desc">{{events.length}} attempts in the last 90 days · {{flagged.length}} suggested for manual review.</p>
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
