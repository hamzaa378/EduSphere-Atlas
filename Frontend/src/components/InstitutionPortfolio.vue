<script setup>
import { computed, onBeforeUnmount, ref, watch } from 'vue'
import SectionCard from './SectionCard.vue'
import {api} from '../services/api.js'
import {getAuthEpoch} from '../services/http.js'
import {filterPortfolio,portfolioCsv,portfolioColumns} from '../utils/phase56Portfolio.js'
const props=defineProps({semesters:{type:Array,default:()=>[]}})
const semester=ref(''),group=ref('department'),query=ref(''),report=ref(null),error=ref(''),busy=ref(false)
let active=true,generation=0,epoch=-1
const shown=computed(()=>filterPortfolio(report.value,group.value,query.value))
const labels={queue_tickets:'Isolated waitlist tickets',saved_course_plans:'Saved course plans',current_course_plans:'Plans matching program revision',active_projects:'Active research projects',completed_projects:'Completed research projects',past_due_milestones:'Past-due open milestones',active_holds:'Active registration holds'}
const validReport=computed(()=>report.value&&Number(report.value.semester_id)===Number(semester.value))
function invalidate(){generation++;report.value=null;error.value='';busy.value=false;epoch=-1}
watch(semester,invalidate,{flush:'sync'})
onBeforeUnmount(()=>{active=false;invalidate()})
async function load(){
  invalidate();const token=generation,auth=getAuthEpoch(),id=Number(semester.value)
  if(!Number.isSafeInteger(id)||id<1)return
  const valid=()=>active&&token===generation&&auth===getAuthEpoch()&&Number(semester.value)===id
  busy.value=true
  try{const data=await api.adminManagement.semesterPortfolio(id);if(valid()){
    if(!data?.read_only||Number(data.semester_id)!==id||!data.totals||!Array.isArray(data.departments)||!Array.isArray(data.programs))throw new Error('Invalid report')
    report.value=data;epoch=auth
  }}catch(_){if(valid())error.value='The authorized semester report is unavailable. Retry or check the backend.'}finally{if(valid())busy.value=false}
}
function exportRows(){
  if(!validReport.value||busy.value||epoch!==getAuthEpoch()||!shown.value.length)return
  const url=URL.createObjectURL(new Blob([portfolioCsv(report.value,group.value,shown.value)],{type:'text/csv;charset=utf-8'}))
  const a=document.createElement('a');a.href=url;a.download=`edusphere-semester-${semester.value}-${group.value}.csv`;document.body.appendChild(a);a.click();a.remove();setTimeout(()=>URL.revokeObjectURL(url),1000)
}
</script>
<template>
  <SectionCard title="Semester institutional portfolio">
    <p>Course-owning departments and programs, registration demand, grade publication and academic extensions. Read-only reporting.</p>
    <form class="portfolio-controls" @submit.prevent="load"><label>Semester<select v-model="semester" class="select" required><option value="" disabled>Choose semester</option><option v-for="s in props.semesters" :key="s.semester_id" :value="String(s.semester_id)">{{s.semester_name}} · {{s.academic_year}}</option></select></label><button class="btn btn-primary" :disabled="busy||!semester">{{busy?'Loading…':'Load portfolio'}}</button></form>
    <p v-if="error" role="alert" class="notice notice-error">{{error}}</p><p v-if="busy" role="status">Loading semester aggregates…</p>
    <template v-if="validReport">
      <div class="portfolio-stats"><div><small>Offerings</small><strong>{{report.totals.offering_count}}</strong></div><div><small>Enrolled + completed records</small><strong>{{report.totals.eligible_grade_records}}</strong></div><div><small>Published grades</small><strong>{{report.totals.published}}</strong></div><div><small>Publication coverage</small><strong>{{report.totals.publication_pct==null?'Unavailable':report.totals.publication_pct+'%'}}</strong></div></div>
      <div class="portfolio-controls"><label>Group by<select v-model="group" class="select"><option value="department">Department</option><option value="program">Program</option></select></label><label>Search group<input v-model="query" type="search" class="input" /></label><button type="button" class="btn btn-soft" :disabled="!shown.length" @click="exportRows">Export displayed groups</button></div>
      <div class="portfolio-scroll"><table><thead><tr><th scope="col">Department</th><th v-if="group==='program'" scope="col">Program</th><th v-for="[k,label] in portfolioColumns" :key="k" scope="col">{{label}}</th></tr></thead><tbody><tr v-for="r in shown" :key="group==='program'?r.program_id:r.department_id"><td>{{r.department_name}}</td><td v-if="group==='program'">{{r.program_name}}</td><td v-for="[k] in portfolioColumns" :key="k">{{r[k]??'—'}}</td></tr></tbody></table><p v-if="!shown.length">No matching groups.</p></div>
      <h3>Semester-wide academic extensions</h3><div class="portfolio-stats"><template v-for="(extension,name) in report.extensions" :key="name"><div v-if="extension.status!=='AVAILABLE'"><small>{{name}}</small><strong>Disabled</strong></div><template v-else><div v-for="(n,k) in extension.counts" :key="k"><small>{{labels[k]||k}}</small><strong>{{n}}</strong></div></template></template></div>
      <p class="portfolio-note">{{report.limitations}} A current revision match is not proof of attainment or assessment quality. Milestones due today are not counted as past due. Extension totals are not filtered by group search.</p>
    </template>
  </SectionCard>
</template>
<style scoped>
.portfolio-controls{display:flex;flex-wrap:wrap;align-items:end;gap:.8rem;margin:1rem 0}.portfolio-controls label{display:grid;gap:.35rem;min-width:150px;flex:1}.portfolio-stats{display:grid;grid-template-columns:repeat(auto-fit,minmax(145px,1fr));gap:.65rem;margin:1rem 0}.portfolio-stats>div{padding:.8rem;border:1px solid var(--border,#d1d5db);border-radius:.6rem;display:grid;gap:.3rem}.portfolio-stats strong{font-size:1.25rem}.portfolio-scroll{overflow:auto}.portfolio-scroll table{border-collapse:collapse;width:100%;min-width:950px;font-size:.83rem}.portfolio-scroll th,.portfolio-scroll td{padding:.65rem;border-bottom:1px solid var(--border,#d1d5db);text-align:left;vertical-align:top}.portfolio-note{font-size:.85rem;line-height:1.5;color:var(--text-secondary,#64748b)}
</style>
