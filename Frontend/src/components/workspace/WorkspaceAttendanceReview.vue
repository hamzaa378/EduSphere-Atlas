<script setup>
import { computed, ref, watch, onUnmounted } from 'vue'
import SectionCard from '../SectionCard.vue'
import { api } from '../../services/api.js'
import { getAuthEpoch } from '../../services/http.js'
import { auth } from '../../stores/auth.js'
import { attendanceReviewCsv, reviewRows } from '../../utils/phase53Attendance.js'
const props=defineProps({offeringId:{type:Number,required:true}})
const report=ref(null), error=ref(''), busy=ref(false), query=ref(''), mode=ref('all'), target=ref(75)
let generation=0, reportEpoch=-1
const filtered=computed(()=>reviewRows(report.value?.students||[],{query:query.value,mode:mode.value,target:target.value}))
async function load(){
  const id=props.offeringId, epoch=getAuthEpoch(), ticket=++generation
  const current=()=>ticket===generation&&epoch===getAuthEpoch()&&id===props.offeringId
  report.value=null; reportEpoch=-1; error.value=''; busy.value=true
  try{const result=await api.attendance.review(id);if(current()){report.value=result;reportEpoch=epoch}}
  catch(e){if(current())error.value=e.message||'Attendance report unavailable.'}
  finally{if(current())busy.value=false}
}
function download(){
  if(!report.value||reportEpoch!==getAuthEpoch()||!filtered.value.length)return
  const url=URL.createObjectURL(new Blob([attendanceReviewCsv(filtered.value)],{type:'text/csv;charset=utf-8'}))
  const a=document.createElement('a');a.href=url;a.download=`attendance-review-${props.offeringId}.csv`;a.click();setTimeout(()=>URL.revokeObjectURL(url),1000)
}
watch(()=>[props.offeringId,auth.state.user?.username,auth.state.user?.role],()=>{query.value='';mode.value='all';load()},{immediate:true})
onUnmounted(()=>{generation++;report.value=null})
</script>
<template>
  <SectionCard title="Attendance coverage & review" subtitle="Review recorded attendance and missing entries for the current enrolled/completed roster.">
    <button class="btn btn-secondary" type="button" :disabled="busy" @click="load">{{busy?'Loading…':'Refresh report'}}</button>
    <p v-if="error" role="alert" class="notice notice-error">{{error}}</p>
    <p v-else-if="busy" role="status">Loading class attendance review…</p>
    <template v-else-if="report">
      <p class="muted">{{report.window}} {{report.rate_rule}}</p>
      <div class="review-stats" aria-live="polite">
        <div><strong>{{report.students.length}}</strong><span>Enrollments</span></div>
        <div><strong>{{report.totals.expected}}</strong><span>Expected entries</span></div>
        <div><strong>{{report.totals.recorded}}</strong><span>Recorded entries</span></div>
        <div><strong>{{report.totals.missing}}</strong><span>Missing entries</span></div>
      </div>
      <div class="form-grid form-grid-3">
        <label class="field">Search student<input v-model="query" class="input" type="search" placeholder="Name, admission or enrollment ID" /></label>
        <label class="field">Review filter<select v-model="mode" class="select"><option value="all">All enrollments</option><option value="missing">Missing entries</option><option value="below">Below planning target</option><option value="unknown">No recorded rate</option></select></label>
        <label class="field">Advisory target (%)<input v-model.number="target" class="input" type="number" min="0" max="100" /></label>
      </div>
      <p class="muted">{{filtered.length}} of {{report.students.length}} enrollments shown. Missing entries are not absences. Rates are not official attendance certification; review roster changes and session history before intervention.</p>
      <button class="btn btn-secondary" type="button" :disabled="!filtered.length" @click="download">Export visible private report (CSV)</button>
      <div v-if="!filtered.length" class="notice notice-info">No matching enrollments.</div>
      <div v-else class="table-wrap"><table class="data-table" aria-label="Class attendance review"><thead><tr><th scope="col">Student</th><th scope="col">Expected</th><th scope="col">Recorded</th><th scope="col">Missing</th><th scope="col">Present</th><th scope="col">Absent</th><th scope="col">Late</th><th scope="col">Excused</th><th scope="col">Observed rate</th></tr></thead>
        <tbody><tr v-for="row in filtered" :key="row.enrollment_id"><td>{{row.student_name}}<br><small>{{row.admission_no}}</small></td><td>{{row.expected}}</td><td>{{row.recorded}}</td><td>{{row.missing}}</td><td>{{row.present}}</td><td>{{row.absent}}</td><td>{{row.late}}</td><td>{{row.excused}}</td><td>{{row.observed_rate==null?'Unavailable':`${row.observed_rate}%`}}</td></tr></tbody></table></div>
    </template>
  </SectionCard>
</template>
<style scoped>
.review-stats{display:grid;grid-template-columns:repeat(auto-fit,minmax(125px,1fr));gap:12px;margin:16px 0}.review-stats div{border:1px solid var(--border,#d6dce5);border-radius:10px;padding:12px;display:grid;gap:4px}.review-stats strong{font-size:1.5rem}.review-stats span{font-size:.85rem}.table-wrap{margin-top:12px}
</style>
