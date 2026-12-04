<script setup>
import { computed, onMounted, onUnmounted, ref, watch } from 'vue'
import AppShell from '../../components/AppShell.vue'
import AcademicActionCenter from '../../components/AcademicActionCenter.vue'
import TeachingOperations from '../../components/TeachingOperations.vue'
import StatCard from '../../components/StatCard.vue'
import StudioCourseCard from '../../components/StudioCourseCard.vue'
import LoadingState from '../../components/LoadingState.vue'
import { getAuthEpoch } from '../../services/http.js'
import { api } from '../../services/api.js'
import { auth } from '../../stores/auth.js'
import { loadWorkspace, togglePinned } from '../../utils/learningWorkspace.js'
const offerings = ref([]), questionCount = ref(null), error = ref(''), loading = ref(true)
const search = ref(''), status = ref('ALL'), preferences = ref(loadWorkspace(auth.state.user?.username))
const openCount = computed(() => offerings.value.filter(o => o.offering_status === 'OPEN').length)
const plannedCount = computed(() => offerings.value.filter(o => o.offering_status === 'PLANNED').length)
const visible = computed(() => [...offerings.value].filter(o => `${o.course_code} ${o.course_name} ${o.section_code}`.toLowerCase().includes(search.value.trim().toLowerCase()) && (status.value === 'ALL' || (status.value === 'PINNED' ? preferences.value.pins.includes(String(o.offering_id)) : o.offering_status === status.value))).sort((a,b) => Number(preferences.value.pins.includes(String(b.offering_id))) - Number(preferences.value.pins.includes(String(a.offering_id))) || String(a.course_code).localeCompare(String(b.course_code))))
function refresh(){ preferences.value=loadWorkspace(auth.state.user?.username) }
function pin(id) { togglePinned(auth.state.user?.username,id); refresh() }
let generation=0
async function load(){
  const g=++generation,epoch=getAuthEpoch(),current=()=>g===generation&&epoch===getAuthEpoch()
  offerings.value=[];questionCount.value=null;loading.value=true;error.value=''
  if(auth.state.user?.role!=='INSTRUCTOR'){loading.value=false;return}
  const [o,q]=await Promise.allSettled([api.academics.instructorOfferings(),api.quizzes.questions()])
  if(!current())return
  if(o.status==='fulfilled'&&Array.isArray(o.value))offerings.value=o.value
  else error.value=o.reason?.message||'Unable to load classes.'
  if(q.status==='fulfilled')questionCount.value=Array.isArray(q.value)?q.value.length:(q.value?.count??q.value?.results?.length??q.value?.items?.length??null)
  loading.value=false
}
onMounted(()=>{window.addEventListener('edusphere:workspace-changed',refresh);load()})
watch(()=>auth.state.user,()=>{refresh();load()},{flush:'sync'})
onUnmounted(()=>{generation++;window.removeEventListener('edusphere:workspace-changed',refresh)})
</script>
<template><AppShell><template #title>Teaching studio</template><div v-if="error" class="notice notice-error">{{error}}</div><LoadingState v-if="loading" message="Loading your teaching studio…"/><template v-else>
<section class="studio-hero instructor-hero"><div class="studio-hero-copy"><span class="studio-hero-eyebrow">YOUR TEACHING SPACE ✦</span><h1>Ideas become<br><em>great classes.</em></h1><p>Guide every class from preparation to progress. Teaching tools, without the clutter.</p><div class="studio-hero-buttons"><RouterLink class="studio-hero-action" to="/question-bank">Build a question <span>↗</span></RouterLink><a class="studio-hero-secondary" href="#teaching-classes">Your classes ↓</a></div></div><div class="studio-hero-graphic" aria-hidden="true"><div class="studio-orbit studio-orbit-outer"></div><div class="studio-orbit studio-orbit-inner"></div><div class="studio-hero-central">✎</div><div class="studio-float-label studio-float-one">CREATE</div><div class="studio-float-label studio-float-two">TEACH</div></div></section>
<AcademicActionCenter role="INSTRUCTOR"/><TeachingOperations/>
<div class="page-actions"><button class="btn btn-soft" type="button" @click="load">Refresh teaching studio</button></div><div class="stats-grid studio-stats"><StatCard label="Assigned classes" :value="error?'Unavailable':offerings.length" icon="▦" hint="Total teaching spaces"/><StatCard label="Open classes" :value="error?'Unavailable':openCount" icon="◉" hint="Currently running"/><StatCard label="Planned classes" :value="error?'Unavailable':plannedCount" icon="◷" hint="Preparing to open"/><StatCard label="Question library" :value="questionCount??'Unavailable'" icon="?" hint="Reusable assessment items"/></div>
<div class="studio-dashboard-columns"><section id="teaching-classes" class="studio-panel studio-main-column"><div class="studio-section-heading"><div><span class="studio-section-kicker">YOUR CLASSES</span><h2>Teaching spaces</h2></div><RouterLink class="studio-small-link" to="/question-bank">Question bank ↗</RouterLink></div><p class="studio-section-desc">Pin priority classes, find a section, and open its learning materials and activities.</p><div class="studio-course-toolbar"><label class="studio-course-search"><span>⌕</span><input v-model="search" placeholder="Search courses or sections…" aria-label="Search teaching classes"></label><select v-model="status" class="studio-compact-select" aria-label="Filter class status"><option value="ALL">All classes</option><option value="OPEN">Open classes</option><option value="PLANNED">Planned</option><option value="PINNED">★ Pinned</option></select></div><div v-if="visible.length" class="studio-course-grid"><StudioCourseCard v-for="o in visible" :key="o.offering_id" :course="o" :pinned="preferences.pins.includes(String(o.offering_id))" manage @toggle-pin="pin"/></div><div v-else class="studio-soft-empty">{{offerings.length?'No matching classes.':'No classes assigned to your account.'}}</div></section>
<section class="studio-panel studio-side-column"><div class="studio-section-heading"><div><span class="studio-section-kicker">BUILD & MANAGE</span><h2>Your toolkit</h2></div></div><RouterLink to="/instructor/teaching-queue" class="studio-shortcut"><span>☷</span><strong>All course activities</strong><b>→</b></RouterLink><RouterLink to="/instructor/assessment-planner" class="studio-shortcut"><span>▤</span><strong>Assessment planner</strong><b>→</b></RouterLink><RouterLink to="/question-bank" class="studio-shortcut"><span>?</span><strong>Manage question bank</strong><b>→</b></RouterLink><RouterLink to="/catalog" class="studio-shortcut"><span>▦</span><strong>Browse course catalog</strong><b>→</b></RouterLink><RouterLink to="/profile" class="studio-shortcut"><span>○</span><strong>Teaching profile</strong><b>→</b></RouterLink><p class="studio-toolkit-note">Open any class to create practice quizzes, assign activities, track attendance and review submissions.</p></section></div>
</template></AppShell></template>
