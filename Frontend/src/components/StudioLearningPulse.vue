<script setup>
import { computed,onMounted,ref } from 'vue'
import { api } from '../services/api.js'
const summary=ref(null),error=ref(''),loading=ref(true)
const courses=computed(()=>summary.value?.courses||[])
onMounted(async()=>{
  try{summary.value=await api.learning.dashboard()}
  catch(e){error.value=e.message||'Course progress unavailable.'}
  finally{loading.value=false}
})
</script>
<template><section class="studio-panel">
 <div class="studio-section-heading"><div><span class="studio-section-kicker">MY LEARNING JOURNEY</span><h2>Course progress & study goals</h2></div><span class="studio-count-tag">PHASE 18</span></div>
 <p class="studio-section-desc">Completion of published lessons, plus study goals you set for each class.</p>
 <p v-if="loading" class="help">Loading progress…</p>
 <p v-else-if="error" class="notice notice-warning">{{error}} This does not affect your existing courses.</p>
 <p v-else-if="!courses.length" class="studio-soft-empty">Your enrolled classes will appear here.</p>
 <div v-else class="phase18-pulse-list"><div v-for="course in courses" :key="course.offering_id" class="phase18-pulse-row"><div><strong>{{course.course_code}} · {{course.course_name}}</strong><small style="display:block">{{course.completed_lessons}} / {{course.total_lessons}} lessons · {{course.weekly_minutes?`${course.weekly_minutes} min/week goal`:'No weekly goal set'}}</small></div><progress :value="course.completed_lessons" :max="Math.max(1,course.total_lessons)" :aria-label="`${course.course_code}: ${course.completion_percent}% completed`"/><RouterLink :to="`/offerings/${course.offering_id}?tab=path`" class="btn btn-soft btn-sm">Continue</RouterLink></div></div>
 <p class="help">Lesson completion is self-reported. Study goal minutes are targets and are not measured usage data.</p>
</section></template>
<style scoped>.phase18-pulse-list{display:grid;gap:12px}.phase18-pulse-row{display:grid;grid-template-columns:minmax(160px,1fr) minmax(80px,160px) auto;align-items:center;gap:14px;padding:12px 0;border-bottom:1px solid var(--border,#d4dae4)}.phase18-pulse-row progress{width:100%}@media(max-width:650px){.phase18-pulse-row{grid-template-columns:1fr}.phase18-pulse-row progress{max-width:100%}}</style>
