<script setup>
import { computed, onMounted, onUnmounted, ref, watch } from 'vue'
import StudentActionPlan from '../../components/StudentActionPlan.vue'
import CourseAssistant from '../../components/CourseAssistant.vue'
import AppShell from '../../components/AppShell.vue'
import AcademicActionCenter from '../../components/AcademicActionCenter.vue'
import StatCard from '../../components/StatCard.vue'
import StudioCourseCard from '../../components/StudioCourseCard.vue'
import StudioDeadlineRadar from '../../components/StudioDeadlineRadar.vue'
import StudioPracticeRecommendations from '../../components/StudioPracticeRecommendations.vue'
import StudioTopicTrajectory from '../../components/StudioTopicTrajectory.vue'
import StudioReminderSettings from '../../components/StudioReminderSettings.vue'
import StudioStudyPlanner from '../../components/StudioStudyPlanner.vue'
import StudioLearningPulse from '../../components/StudioLearningPulse.vue'
import LoadingState from '../../components/LoadingState.vue'
import { attendanceOverview } from '../../utils/phase53Attendance.js'
import { getAuthEpoch } from '../../services/http.js'
import { api } from '../../services/api.js'
import { auth } from '../../stores/auth.js'
import { compactNumber, percent } from '../../utils/format.js'
import { loadWorkspace, togglePinned } from '../../utils/learningWorkspace.js'
const examAvailable=ref(false)
const dashboard = ref(null), exams = ref([]), gpa = ref(null), error = ref(''), loading = ref(true)
const search = ref(''), filter = ref('all'), preferences = ref(loadWorkspace(auth.state.user?.username))
const activeCourses = computed(() => (dashboard.value?.courses || []).filter(c => c.enrollment_status === 'ENROLLED'))
const visibleCourses = computed(() => {
  const needle = search.value.trim().toLowerCase()
  return [...activeCourses.value].filter(c => (!needle || `${c.course_code} ${c.course_name} ${c.section_code}`.toLowerCase().includes(needle)) && (filter.value !== 'pinned' || preferences.value.pins.includes(String(c.offering_id))))
    .sort((a, b) => Number(preferences.value.pins.includes(String(b.offering_id))) - Number(preferences.value.pins.includes(String(a.offering_id))) || String(a.course_code).localeCompare(String(b.course_code)))
})
const recentCourse=computed(()=>activeCourses.value.find(c=>Number(c.offering_id)===Number(preferences.value.recent?.offering_id)))
const attendanceSummary=computed(()=>attendanceOverview(activeCourses.value))
const avgAttendance=computed(()=>attendanceSummary.value.average)
let generation=0,alive=true
function refresh() { preferences.value = loadWorkspace(auth.state.user?.username) }
function pin(id) { togglePinned(auth.state.user?.username, id); refresh() }
async function load(){
  const g=++generation,epoch=getAuthEpoch()
  dashboard.value=null;exams.value=[];gpa.value=null;examAvailable.value=false;error.value='';loading.value=true
  if(auth.state.user?.role!=='STUDENT'){loading.value=false;return}
  const r=await Promise.allSettled([api.academics.studentDashboard(),api.exams.upcoming(),api.gpa.my()])
  if(!alive||g!==generation||epoch!==getAuthEpoch())return
  if(r[0].status==='fulfilled'&&Array.isArray(r[0].value?.courses))dashboard.value=r[0].value
  else error.value=r[0].reason?.message||'Unable to load your classes.'
  if(r[1].status==='fulfilled'&&Array.isArray(r[1].value)){exams.value=r[1].value;examAvailable.value=true}
  if(r[2].status==='fulfilled')gpa.value=r[2].value
  loading.value=false
}
onMounted(()=>{window.addEventListener('edusphere:workspace-changed',refresh);load()})
watch(()=>auth.state.user,()=>{refresh();search.value='';filter.value='all';load()},{flush:'sync'})
onUnmounted(()=>{alive=false;generation++;window.removeEventListener('edusphere:workspace-changed',refresh)})
</script>
<template>
  <AppShell><template #title>My learning</template>
    <div v-if="error" class="notice notice-error">{{ error }} <button type="button" class="btn btn-soft" @click="load">Retry</button></div>
    <LoadingState v-if="loading" message="Building your learning space…" />
    <template v-else-if="dashboard">
      <section class="studio-hero student-hero"><div class="studio-hero-copy"><span class="studio-hero-eyebrow">YOUR LEARNING SPACE <span class="studio-hero-spark">✦</span></span><h1>Make room for<br><em>what's next.</em></h1><p>Everything you're learning, working on, and moving toward. All in one place.</p><div class="studio-hero-buttons"><RouterLink class="studio-hero-action" to="/catalog">Explore courses <span>↗</span></RouterLink><RouterLink class="studio-hero-secondary" to="/student/quiz-attempts">My attempts →</RouterLink></div></div><div class="studio-hero-graphic" aria-hidden="true"><div class="studio-orbit studio-orbit-outer"></div><div class="studio-orbit studio-orbit-inner"></div><div class="studio-hero-central">✳</div><div class="studio-float-label studio-float-one">LEARN</div><div class="studio-float-label studio-float-two">GROW</div></div></section>
      <AcademicActionCenter role="STUDENT" :course-count="activeCourses.length" :exam-count="examAvailable?exams.length:undefined"/>
      <section class="p24-today-panel studio-panel" aria-label="Continue learning"><div><span class="studio-section-kicker">YOUR NEXT STEP</span><h2>Pick up where you left off</h2><p v-if="recentCourse">Return to {{recentCourse.course_code}} · {{recentCourse.course_name}}.</p><p v-else>Open an enrolled class to set up your course resume shortcut.</p></div><RouterLink v-if="recentCourse" class="btn btn-primary" :to="`/offerings/${recentCourse.offering_id}?tab=path`">Continue learning ↗</RouterLink><RouterLink v-else class="btn btn-secondary" to="/catalog">View courses</RouterLink><RouterLink class="btn btn-soft" to="/search">Search workspace</RouterLink></section>
      <div class="stats-grid studio-stats"><StatCard label="My CGPA" :value="compactNumber(dashboard.profile?.cgpa ?? gpa?.cgpa)" icon="↗" hint="Published academic results"/><StatCard label="Current classes" :value="activeCourses.length" icon="▦" hint="Actively enrolled"/><StatCard label="Attendance" :value="percent(avgAttendance)" icon="◉" hint="Unweighted mean of classes with recorded attendance"/><StatCard label="Exams ahead" :value="examAvailable?exams.length:'Unavailable'" icon="◷" hint="Scheduled by instructors"/></div>
      <section class="studio-panel" aria-label="Attendance progress"><div class="studio-section-heading"><div><span class="studio-section-kicker">ATTENDANCE REVIEW</span><h2>Check your attendance</h2></div><RouterLink to="/student/attendance" class="studio-small-link">Attendance details →</RouterLink></div><p>{{attendanceSummary.recorded}} classes with a recorded rate · {{attendanceSummary.unknown}} without a rate · {{attendanceSummary.below}} below a planning target of 75%.</p><p class="muted">Planning only; this is not an institutional eligibility decision. A class without attendance is not treated as 0%.</p></section>
      <div class="studio-dashboard-columns"><div class="studio-main-column">
        <section class="studio-panel studio-course-panel"><div class="studio-section-heading"><div><span class="studio-section-kicker">YOUR CAMPUS</span><h2>Courses in motion</h2></div><RouterLink to="/catalog" class="studio-small-link">Course catalog ↗</RouterLink></div><p class="studio-section-desc">Pin the subjects you want closest and jump straight back in.</p>
        <div class="studio-course-toolbar"><label class="studio-course-search"><span aria-hidden="true">⌕</span><input v-model="search" placeholder="Find a course or course code…" aria-label="Filter my courses"></label><div class="studio-filter-group"><button type="button" :class="{active:filter==='all'}" @click="filter='all'">All</button><button type="button" :class="{active:filter==='pinned'}" @click="filter='pinned'">★ Pinned</button></div></div>
        <div v-if="visibleCourses.length" class="studio-course-grid"><StudioCourseCard v-for="c in visibleCourses" :key="c.offering_id" :course="c" :pinned="preferences.pins.includes(String(c.offering_id))" @toggle-pin="pin"/></div><div v-else class="studio-soft-empty">{{ activeCourses.length ? 'No courses match your filters.' : 'You have no active classes. Explore the catalog to get started.' }}</div></section>
        <StudentActionPlan/><CourseAssistant/>
        <StudioPracticeRecommendations/>
        <StudioTopicTrajectory :courses="activeCourses"/>
        <StudioReminderSettings/>
        <StudioLearningPulse />
      <StudioStudyPlanner :username="auth.state.user?.username || 'guest'"/>
      </div><div class="studio-side-column"><StudioDeadlineRadar :courses="activeCourses" :exams="exams"/><section class="studio-panel studio-shortcuts"><div class="studio-section-heading"><div><span class="studio-section-kicker">QUICK LINKS</span><h2>Keep moving</h2></div></div><RouterLink class="studio-shortcut" to="/student/performance"><span>↗</span><strong>Academic performance</strong><b>→</b></RouterLink><RouterLink class="studio-shortcut" to="/student/attendance"><span>◉</span><strong>Attendance & insights</strong><b>→</b></RouterLink><RouterLink class="studio-shortcut" to="/student/quiz-attempts"><span>✓</span><strong>Quiz history</strong><b>→</b></RouterLink><RouterLink class="studio-shortcut" to="/catalog"><span>▦</span><strong>Course catalog</strong><b>→</b></RouterLink><RouterLink class="studio-shortcut" to="/drafts"><span>✎</span><strong>Saved drafts & recovery</strong><b>→</b></RouterLink><RouterLink class="studio-shortcut" to="/student/focus"><span>◷</span><strong>Focus studio & notes</strong><b>→</b></RouterLink></section></div></div>
    </template>
  </AppShell>
</template>
