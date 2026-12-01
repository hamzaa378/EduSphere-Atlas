<script setup>
import { ref } from 'vue'
import AppShell from '../../components/AppShell.vue'
import StudioStudyPlanner from '../../components/StudioStudyPlanner.vue'
import StudioFocusTimer from '../../components/StudioFocusTimer.vue'
import StudioDeadlineRadar from '../../components/StudioDeadlineRadar.vue'
import { auth } from '../../stores/auth.js'
const planner=ref(null)
function addToPlan(event,timezone){if(auth.state.user?.role==='STUDENT')planner.value?.addAcademicTask(event,timezone)}
</script>
<template><AppShell>
  <section class="studio-hero student-hero"><div class="studio-hero-copy"><span class="studio-hero-eyebrow">YOUR DAILY RHYTHM ✦</span><h1>Small steps.<br><em>Big momentum.</em></h1><p>Plan your next work session, organize your tasks and keep assignments, quizzes and exam dates in view. Your plan stays on this device.</p></div><div class="studio-hero-graphic" aria-hidden="true"><div class="studio-orbit studio-orbit-outer"></div><div class="studio-orbit studio-orbit-inner"></div><div class="studio-hero-central">◷</div></div></section>
  <div class="studio-planner-layout"><div class="studio-planner-stack"><StudioStudyPlanner ref="planner" :username="auth.state.user?.username||'guest'"/><StudioDeadlineRadar planning @plan="addToPlan" /></div><StudioFocusTimer /></div>
</AppShell></template>
