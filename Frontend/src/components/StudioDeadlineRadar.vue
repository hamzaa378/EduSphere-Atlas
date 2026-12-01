<script setup>
import { computed, onMounted, onUnmounted, ref, watch } from 'vue'
import { api } from '../services/api.js'
import { getAuthEpoch } from '../services/http.js'
import { needsAttention, offeringKey } from '../utils/preview5aWorkspace.js'
import { taskRows, progressLabel } from '../utils/phase55Tasks.js'
import { auth } from '../stores/auth.js'
import { dueLabel } from '../utils/deadlineRadar.js'
import { buildIcs, workloadByDay } from '../utils/studioExtras.js'
import { normalizeSchedule, dueSoon, reminderKey, reminderCandidates } from '../utils/deadlineReminders.js'

const emit=defineEmits(['plan'])
const props = defineProps({ planning:Boolean,courses: { type:Array, default:()=>[] }, exams: { type:Array, default:()=>[] } })
const items = ref([]), busy = ref(false), failed = ref(''), enabled = ref(false)
const kind=ref('ALL'), progress=ref('ALL'), timing=ref('ALL'), search=ref(''), timezone=ref('UTC'), showAll=ref(false), courseFilter=ref('ALL'), attentionOnly=ref(false), now=ref(Date.now())
const availableCourses=computed(()=>[...new Map(items.value.map(e=>[offeringKey(e.offeringId),e.course])).entries()].filter(([id])=>id).sort((a,b)=>a[1].localeCompare(b[1])||Number(a[0])-Number(b[0])))
const attentionCount=computed(()=>items.value.filter(e=>needsAttention(e,now.value)).length)
const filtered=computed(()=>taskRows(items.value.filter(e=>(courseFilter.value==='ALL'||offeringKey(e.offeringId)===courseFilter.value)&&(!attentionOnly.value||needsAttention(e,now.value))),{kind:kind.value,progress:progress.value,timing:timing.value,search:search.value,timezone:timezone.value,now:now.value}))
watch([courseFilter,attentionOnly,kind,progress,timing,search],()=>{showAll.value=false})
function focusAttention(){courseFilter.value='ALL';kind.value='ALL';progress.value='ALL';timing.value='ALL';search.value='';attentionOnly.value=true}
const next = computed(() => showAll.value?filtered.value:filtered.value.slice(0, 5))
const urgent = computed(() => dueSoon(items.value).slice(0, 5))
const week = computed(() => workloadByDay(items.value,new Date(now.value),7,timezone.value))
const maxLoad = computed(() => Math.max(1, ...week.value.map(d => d.count)))
const prefsKey = computed(() => `edusphere:reminders:${auth.state.user?.user_id || auth.state.user?.username || 'guest'}`)
const seenKey = computed(() => `${prefsKey.value}:seen`)
let timer, ticket = 0

function readSeen() {
  try { const data = JSON.parse(localStorage.getItem(seenKey.value) || '[]'); return new Set(Array.isArray(data) ? data.slice(-200) : []) }
  catch { return new Set() }
}
function sendReminders() {
  if (!enabled.value || typeof Notification === 'undefined' || Notification.permission !== 'granted') return
  const seen = readSeen(), upcoming = reminderCandidates(items.value, seen)
  for (const event of upcoming.slice(0, 3)) {
    try {
      new Notification(`EduSphere: ${event.course || 'Course'} deadline`, { body: `${event.name} · ${dueLabel(event.at)}`, tag: `edu-${event.id}` })
      seen.add(reminderKey(event))
    } catch { break }
  }
  try { localStorage.setItem(seenKey.value, JSON.stringify([...seen].slice(-200))) } catch { /* nonessential preference */ }
}
async function enableDesktop() {
  if (typeof Notification === 'undefined' || !globalThis.isSecureContext) { failed.value = 'Desktop notifications require a supported secure browser context.'; return }
  const epoch=getAuthEpoch(), key=prefsKey.value
  try {
    const permission = await Notification.requestPermission() // only after user click
    if (epoch!==getAuthEpoch() || key!==prefsKey.value) return
    if (permission !== 'granted') { failed.value = 'Notification permission was not granted.'; return }
    enabled.value = true
    localStorage.setItem(key, 'on')
    sendReminders()
  } catch { failed.value = 'Unable to enable desktop notifications.' }
}
function disableDesktop() {
  enabled.value = false
  try { localStorage.removeItem(prefsKey.value) } catch { /* nonessential preference */ }
}
async function load() {
  const current = ++ticket, epoch=getAuthEpoch()
  items.value=[]; showAll.value=false;now.value=Date.now()
  busy.value = true; failed.value = ''
  try {
    if(auth.state.user?.role!=='STUDENT')return
    const result = await api.insights.schedule()
    if (current !== ticket || epoch!==getAuthEpoch()) return
    const zone=result.timezone||'UTC'
    // Reject unsupported institutional timezone rather than silently switching calendars.
    new Intl.DateTimeFormat('en',{timeZone:zone}).format(new Date(now.value))
    timezone.value=zone
    if(!Array.isArray(result?.events))throw Error('Invalid schedule response.')
    items.value = normalizeSchedule(result.events)
    if(courseFilter.value!=='ALL'&&!availableCourses.value.some(([id])=>id===courseFilter.value))courseFilter.value='ALL'
    if (result.truncated) failed.value = 'Schedule is incomplete because a preview limit was reached.'
    sendReminders()
  } catch (e) {
    if (current !== ticket || epoch!==getAuthEpoch()) return
    items.value = []
    failed.value = e.message || 'The schedule could not be loaded.'
  } finally { if (current === ticket && epoch===getAuthEpoch()) busy.value = false }
}
function exportCalendar() {
  if (!items.value.length) return
  const data = new Blob([buildIcs(items.value, 'EduSphere deadlines', {reminders:true})], { type:'text/calendar;charset=utf-8' })
  const url = URL.createObjectURL(data)
  const a = document.createElement('a'); a.href = url; a.download = 'edusphere-deadlines.ics'
  document.body.appendChild(a); a.click(); a.remove()
  setTimeout(() => URL.revokeObjectURL(url), 1000)
}
function refreshWhenVisible() { if (document.visibilityState === 'visible') load() }
const activeIds = computed(() => props.courses.filter(c => c.enrollment_status==='ENROLLED').map(c => String(c.offering_id)).sort().join(','))
watch(activeIds, load)
watch(()=>auth.state.user,()=>{items.value=[];enabled.value=false;courseFilter.value='ALL';attentionOnly.value=false;kind.value='ALL';progress.value='ALL';timing.value='ALL';search.value='';load()},{flush:'sync'})
onMounted(() => {
  try { enabled.value = localStorage.getItem(prefsKey.value) === 'on' } catch { enabled.value = false }
  load()
  timer = setInterval(load, 5 * 60 * 1000) // only while the page is mounted
  document.addEventListener('visibilitychange', refreshWhenVisible)
})
onUnmounted(() => { ++ticket; clearInterval(timer); document.removeEventListener('visibilitychange', refreshWhenVisible) })
</script>
<template>
  <section class="studio-panel studio-radar">
    <div class="studio-section-heading"><div><span class="studio-section-kicker">UP NEXT</span><h2>Academic task center</h2></div><span class="studio-count-tag">{{busy?'Loading':failed?'Partial / unavailable':`${items.length} scheduled`}}</span></div>
    <p class="studio-section-desc">Dates from your enrolled courses. Refreshed while this page is open; the weekly calendar uses the institution's timezone. Relative timed labels use your current browser clock.</p>
    <div class="studio-radar-actions">
      <button type="button" class="btn btn-secondary btn-sm" :disabled="!items.length||busy" @click="exportCalendar">Export with calendar alerts (.ics)</button>
      <button v-if="!enabled" type="button" class="btn btn-soft btn-sm" @click="enableDesktop">Enable reminders</button>
      <button v-else type="button" class="btn btn-soft btn-sm" @click="disableDesktop">Disable reminders</button>
      <button type="button" class="btn btn-soft btn-sm" :disabled="busy" @click="load">Refresh</button>
    </div>
    <p v-if="urgent.length" class="atlas-reminder-banner" role="status">{{urgent.length}} scheduled activity{{urgent.length===1?'':'ies'}} within 24 hours.</p>
    <div class="studio-week-overview" aria-label="Next seven days workload"><div class="studio-week-title">NEXT SEVEN DAYS <small>Scheduled activities per institution day ({{timezone}})</small></div><div class="studio-week-grid"><div v-for="day in week" :key="day.key" class="studio-week-day" :title="`${day.count} activities on ${day.key}`"><div class="studio-week-meter"><span :style="{height:`${day.count?Math.max(15,(day.count/maxLoad)*100):6}%`}" :class="{empty:!day.count}"></span></div><strong>{{day.label}}</strong><small>{{day.count}}</small></div></div></div>
    <div v-if="!busy&&items.length" class="studio-radar-actions"><button type="button" class="btn btn-soft btn-sm" :aria-pressed="attentionOnly" @click="attentionOnly?attentionOnly=false:focusAttention()">{{attentionOnly?'Show all activity types':`Upcoming work without recorded submission (${attentionCount})`}}</button></div>
    <p v-if="attentionOnly" class="muted">Future assignment deadlines and quiz closing dates with explicit no-submission or started/draft evidence. Not a determination of missing or overdue work.</p>
    <div class="phase55-filters" aria-label="Filter scheduled activities">
      <label>Search<input v-model="search" class="input" type="search" placeholder="Activity or course"/></label>
      <label>Class<select v-model="courseFilter" class="select"><option value="ALL">All classes</option><option v-for="[id,code] in availableCourses" :key="id" :value="id">{{code}} · Class {{id}}</option></select></label>
      <label>Activity<select v-model="kind" class="select"><option value="ALL">All types</option><option value="ASSIGNMENT">Assignments</option><option value="QUIZ">Quiz dates</option><option value="EXAM">Exams</option></select></label>
      <label>Submission evidence<select v-model="progress" class="select"><option value="ALL">All statuses</option><option v-for="(label,key) in progressLabel" :key="key" :value="key">{{label}}</option></select></label>
      <label>Timing<select v-model="timing" class="select"><option value="ALL">All dates</option><option value="PAST">Recently past</option><option value="TODAY">Today / next 24 hours</option><option value="UPCOMING">Later</option></select></label>
    </div>
    <p class="muted">{{filtered.length}} matching scheduled events. The window is one day back and 90 days ahead; a submitted attempt is not a completion or grade decision.</p>
    <div v-if="busy" class="studio-soft-empty">Loading your authorized schedule…</div>
    <div v-else-if="next.length" class="studio-deadline-list">
      <div v-for="event in next" :key="event.id"><RouterLink :to="event.to" class="studio-deadline">
        <span class="studio-deadline-marker">{{ event.kind==='ASSIGNMENT'?'A':event.kind==='EXAM'?'E':'Q' }}</span>
        <span class="studio-deadline-details"><strong>{{event.name}}</strong><small>{{event.course}} · {{event.kind.replace('_',' ')}} · {{progressLabel[event.progress]}} · {{event.is_practice?'Practice':'Scheduled'}}{{event.individual_extension?' · Individual extension':''}}</small></span>
        <span class="studio-deadline-date">{{ event.all_day ? `${String(event.at).slice(0,10)} (date only)` : dueLabel(event.at,new Date(now)) }}</span>
      </RouterLink><button v-if="planning" type="button" class="btn btn-soft btn-sm" @click="emit('plan',event,timezone)">Add to study checklist</button></div>
    </div>
    <div v-else class="studio-soft-empty">{{failed ? 'Schedule unavailable or incomplete.' : 'No scheduled activities match these filters.'}}</div>
    <button v-if="!busy&&filtered.length>5" type="button" class="btn btn-soft btn-sm" @click="showAll=!showAll">{{showAll?'Show first five':'Show all matching'}}</button>
    <p v-if="failed" class="studio-partial-warning" role="alert">{{failed}}</p>
    <small class="studio-radar-note">Desktop notifications work only while EduSphere is open. Exported calendar events include 24-hour and 1-hour alerts, subject to the calendar app honoring imported alarms. Official course announcements remain authoritative.</small>
  </section>
</template>

<style scoped>
.phase55-filters{display:grid;grid-template-columns:repeat(auto-fit,minmax(135px,1fr));gap:.5rem;margin:.7rem 0}.phase55-filters label{display:grid;gap:.2rem;font-size:.8rem}.phase55-filters input,.phase55-filters select{min-width:0;width:100%}
</style>
