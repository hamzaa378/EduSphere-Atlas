<script setup>
import { computed, onMounted,onUnmounted,ref,watch } from 'vue'
import {api} from '../services/api.js'
import {auth} from '../stores/auth.js'
import {getAuthEpoch} from '../services/http.js'
import {pageRows} from '../utils/preview5aWorkspace.js'
const report=ref(null),error=ref(''),busy=ref(false),page=ref(1),course=ref('ALL'),kind=ref('ALL')
let generation=0
const filtered=computed(()=> (report.value?.actions||[]).filter(a=>(course.value==='ALL'||String(a.offering_id)===course.value)&&(kind.value==='ALL'||a.reason===kind.value)))
const paged=computed(()=>pageRows(filtered.value,page.value,8))
async function load(){const g=++generation,u=auth.state.user,e=getAuthEpoch(),current=()=>g===generation&&u===auth.state.user&&e===getAuthEpoch();report.value=null;error.value='';busy.value=false;page.value=1;course.value='ALL';kind.value='ALL';if(u?.role!=='STUDENT')return;busy.value=true
 try{const r=await api.insights.studentActionPlan();if(current()){if(!Array.isArray(r?.actions)||r.actions.length>25||!Array.isArray(r.courses)||r.courses.length>100)throw Error('Invalid plan response');report.value=r}}
 catch(err){if(current())error.value=err.message||'Unable to load plan.'}finally{if(current())busy.value=false}}
function exportSnapshot(){if(!report.value||auth.state.user?.role!=='STUDENT'||!confirm('Save a private learning-plan snapshot to this device? It contains course names, study goals and activity titles.'))return;const url=URL.createObjectURL(new Blob([JSON.stringify(report.value,null,2)],{type:'application/json'}));try{const a=document.createElement('a');a.href=url;a.download='atlas-private-learning-plan.json';a.click()}finally{URL.revokeObjectURL(url)}}
watch([course,kind],()=>{page.value=1});watch(()=>auth.state.user,load,{flush:'sync'});onMounted(load);onUnmounted(()=>{generation++;report.value=null})
</script>
<template><section class="studio-panel" aria-label="My academic action plan">
<div class="studio-section-heading"><div><span class="studio-section-kicker">PLAN YOUR WEEK</span><h2>Academic action plan</h2></div><button class="btn btn-soft" type="button" :disabled="busy" @click="load">Refresh</button></div>
<p v-if="busy" role="status">Checking your recorded activity…</p><p v-else-if="error" class="notice notice-warning" role="alert">{{error}}</p>
<template v-else-if="report"><p v-if="report.partial" class="notice notice-warning">Partial report: bounded source data or display limits were reached. Check individual classes as well.</p>
<div class="plan-controls"><label>Course<select v-model="course" class="select"><option value="ALL">All enrolled classes</option><option v-for="c in report.courses" :key="c.offering_id" :value="String(c.offering_id)">{{c.course_code}} · {{c.course_name}}</option></select></label><label>Review window<select v-model="kind" class="select"><option value="ALL">Both windows</option><option value="UPCOMING">Next 7 days</option><option value="REVIEW_PAST_DEADLINE">Past 14 days</option></select></label></div>
<p v-if="!filtered.length">No matching activities in the loaded report. This does not certify that all academic work is complete.</p>
<article v-for="a in paged.rows" :key="`${a.offering_id}:${a.kind}:${a.activity_id}`" class="plan-item"><strong>{{a.course_code}} · {{a.title}}</strong><span>{{a.reason==='UPCOMING'?'Upcoming submission to review':'Past deadline: check recorded submission'}} · {{new Date(a.at).toLocaleString()}}</span><RouterLink class="btn btn-soft btn-sm" :to="`/offerings/${a.offering_id}?tab=${a.kind==='ASSIGNMENT'?'assignments':'quizzes'}`">Open course</RouterLink></article>
<div v-if="paged.pages>1" class="plan-controls"><button class="btn" :disabled="paged.page===1" @click="page=paged.page-1">Previous</button><span>Page {{paged.page}} of {{paged.pages}}</span><button class="btn" :disabled="paged.page===paged.pages" @click="page=paged.page+1">Next</button></div>
<details v-if="course!=='ALL'"><summary>Course learning evidence</summary><div v-for="c in report.courses.filter(c=>String(c.offering_id)===course)" :key="c.offering_id"><p>{{c.recorded_completed}} / {{c.published_lessons}} published lessons with completion recorded. Weekly study goal: {{c.weekly_goal_minutes??'Not set'}} minutes.</p><p>{{c.due_7_days}} upcoming and {{c.past_due_review}} past-deadline activities in this report.</p></div></details>
<p class="help">{{report.note}}</p><button class="btn btn-soft" type="button" @click="exportSnapshot">Export private learning snapshot</button></template>
</section></template>
<style scoped>.plan-controls{display:flex;align-items:center;gap:.75rem;flex-wrap:wrap;margin:.75rem 0}.plan-controls label{display:grid;gap:.3rem;min-width:0;flex:1}.plan-item{display:grid;gap:.35rem;padding:.7rem 0;border-bottom:1px solid var(--border,#d4dae4);overflow-wrap:anywhere}.plan-item a{justify-self:start}</style>
