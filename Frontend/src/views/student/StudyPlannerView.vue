<script setup>
import { onMounted, ref, computed } from 'vue'
import AppShell from '../../components/AppShell.vue'
import StudioStudyPlanner from '../../components/StudioStudyPlanner.vue'
import StudioFocusTimer from '../../components/StudioFocusTimer.vue'
import { auth } from '../../stores/auth.js'
import { api } from '../../services/api.js'
const exams=ref([]),loading=ref(true),error=ref('')
const next= computed(() => [...exams.value].filter(x=>x.exam_date).sort((a,b)=>new Date(a.exam_date)-new Date(b.exam_date)).slice(0,6))
function displayDate(d) {const date = new Date(d);return Number.isNaN(date.getTime()) ? 'Date unavailable' : date.toLocaleDateString(undefined,{month:'short',day:'numeric',year:'numeric'})}
onMounted(async () => {try{const data=await api.exams.upcoming();exams.value=Array.isArray(data)?data:(data?.results||[])}catch(e){error.value=e.message||'Exam schedule could not load.'}finally{loading.value=false}})
</script>
<template><AppShell>
  <section class="studio-hero student-hero"><div class="studio-hero-copy"><span class="studio-hero-eyebrow">YOUR DAILY RHYTHM ✦</span><h1>Small steps.<br><em>Big momentum.</em></h1><p>Plan your next work session, organize your tasks and keep exam dates in view. Your plan stays on this device.</p></div><div class="studio-hero-graphic" aria-hidden="true"><div class="studio-orbit studio-orbit-outer"></div><div class="studio-orbit studio-orbit-inner"></div><div class="studio-hero-central">◷</div></div></section>
  <div class="studio-planner-layout"><div class="studio-planner-stack"><StudioStudyPlanner :username="auth.state.user?.username||'guest'"/><section class="studio-panel"><div class="studio-section-heading"><div><span class="studio-section-kicker">COMING UP</span><h2>Exam calendar</h2></div><span class="studio-count-tag">LIVE API</span></div><p class="studio-section-desc">Upcoming dates from your courses.</p><p v-if="loading" class="studio-soft-empty">Loading exams…</p><p v-else-if="error" class="notice notice-warning">{{error}}</p><div v-if="next.length" class="studio-deadline-list"><div v-for="(exam,i) in next" :key="exam.exam_id||i" class="studio-deadline"><span class="studio-deadline-marker studio-deadline-exam">E</span><span class="studio-deadline-details"><strong>{{exam.exam_title||'Exam'}}</strong><small>{{exam.course_code||'Course'}}</small></span><span class="studio-deadline-date">{{displayDate(exam.exam_date)}}</span></div></div><p v-else-if="!loading&&!error" class="studio-soft-empty">No upcoming exams are scheduled.</p></section></div><StudioFocusTimer /></div>
</AppShell></template>
