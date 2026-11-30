<script setup>
import { computed,onMounted,onUnmounted,ref,watch } from 'vue'
import { api } from '../services/api.js'
import { auth } from '../stores/auth.js'
import { getAuthEpoch } from '../services/http.js'
import { learningProgress, pageRows } from '../utils/preview5aWorkspace.js'
const summary=ref(null),error=ref(''),loading=ref(true),filter=ref('ALL'),search=ref(''),page=ref(1)
const courses=computed(()=>summary.value?.courses||[])
const counts=computed(()=>courses.value.reduce((a,c)=>{a[c.status]=(a[c.status]||0)+1;return a},{}))
const filtered=computed(()=>courses.value.filter(c=>(filter.value==='ALL'||c.status===filter.value)&&`${c.course_code} ${c.course_name}`.toLowerCase().includes(search.value.trim().toLowerCase())))
const paged=computed(()=>pageRows(filtered.value,page.value,10))
const labels={NO_LESSONS:'No published lessons',COMPLETE:'All published lessons completed',IN_PROGRESS:'In progress',NOT_STARTED:'No completion recorded'}
let generation=0
async function load(){
  const g=++generation,epoch=getAuthEpoch(),current=()=>g===generation&&epoch===getAuthEpoch()
  summary.value=null;error.value='';loading.value=true;page.value=1
  if(auth.state.user?.role!=='STUDENT'){loading.value=false;return}
  try{const data=await api.learning.dashboard();if(current())summary.value={courses:learningProgress(data),truncated:data.truncated===true}}
  catch(e){if(current())error.value=e.message||'Course progress unavailable.'}
  finally{if(current())loading.value=false}
}
watch([filter,search],()=>{page.value=1})
watch(()=>auth.state.user,()=>{filter.value='ALL';search.value='';load()},{flush:'sync'})
onMounted(load)
onUnmounted(()=>{generation++})
</script>
<template><section class="studio-panel">
 <div class="studio-section-heading"><div><span class="studio-section-kicker">MY LEARNING JOURNEY</span><h2>Course progress & study goals</h2></div><button class="btn btn-soft btn-sm" type="button" :disabled="loading" @click="load">Refresh</button></div>
 <p class="studio-section-desc">Completion of currently published lessons, plus study goals you set for each class.</p>
 <p v-if="loading" class="help" role="status">Loading progress…</p>
 <p v-else-if="error" class="notice notice-warning" role="alert">{{error}} This does not affect your existing courses.</p>
 <template v-else-if="summary">
 <p v-if="summary.truncated" class="notice notice-warning" role="status">Partial report: the first 100 classes are shown. Open individual courses for their progress.</p>
 <div class="pulse-filters"><button v-for="[key,label] in Object.entries(labels)" :key="key" type="button" class="btn btn-soft btn-sm" :aria-pressed="filter===key" @click="filter=filter===key?'ALL':key">{{label}} ({{counts[key]||0}})</button><button type="button" class="btn btn-soft btn-sm" :aria-pressed="filter==='ALL'" @click="filter='ALL'">All ({{courses.length}})</button></div>
 <label class="pulse-search">Find a class<input v-model="search" class="input" type="search" placeholder="Course code or name"/></label>
 <p v-if="!filtered.length" class="studio-soft-empty">{{courses.length?'No classes match these filters.':'Your enrolled classes will appear here.'}}</p>
 <div v-else class="phase18-pulse-list"><div v-for="course in paged.rows" :key="course.offering_id" class="phase18-pulse-row"><div><strong>{{course.course_code}} · {{course.course_name}}</strong><small style="display:block">{{labels[course.status]}} · {{course.completed_lessons}} / {{course.total_lessons}} lessons · {{course.weekly_minutes?`${course.weekly_minutes} min/week goal`:'No weekly goal set'}}</small><small v-if="course.total_lessons">{{course.remaining}} published lessons without recorded completion</small></div><div v-if="course.total_lessons"><progress :value="course.completed_lessons" :max="course.total_lessons" :aria-label="`${course.course_code}: ${course.completion_percent}% completed`"/><small>{{course.completion_percent}}%</small></div><small v-else>Not applicable</small><RouterLink :to="`/offerings/${course.offering_id}?tab=path`" class="btn btn-soft btn-sm">Open learning path</RouterLink></div></div>
 <div v-if="paged.pages>1" class="pulse-filters"><button type="button" class="btn btn-soft" :disabled="paged.page===1" @click="page=paged.page-1">Previous</button><span>Page {{paged.page}} of {{paged.pages}}</span><button type="button" class="btn btn-soft" :disabled="paged.page===paged.pages" @click="page=paged.page+1">Next</button></div>
 </template>
 <p class="help">Lesson completion is self-reported. Study goal minutes are targets and are not measured usage data. Completion is not an assessment grade or course pass decision.</p>
</section></template>
<style scoped>.pulse-filters{display:flex;flex-wrap:wrap;align-items:center;gap:.4rem;margin:.6rem 0}.pulse-filters button[aria-pressed=true]{outline:2px solid currentColor}.pulse-search{display:grid;gap:.3rem;margin:.6rem 0}.phase18-pulse-list{display:grid;gap:12px}.phase18-pulse-row{display:grid;grid-template-columns:minmax(160px,1fr) minmax(80px,160px) auto;align-items:center;gap:14px;padding:12px 0;border-bottom:1px solid var(--border,#d4dae4)}.phase18-pulse-row progress{width:100%}@media(max-width:650px){.phase18-pulse-row{grid-template-columns:1fr}.phase18-pulse-row progress{max-width:100%}}</style>
