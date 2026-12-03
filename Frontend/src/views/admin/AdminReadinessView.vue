<script setup>
import { computed, onMounted, onBeforeUnmount, watch, ref } from 'vue'
import AppShell from '../../components/AppShell.vue'
import { auth } from '../../stores/auth.js'
import { api } from '../../services/api.js'
import { getAuthEpoch } from '../../services/http.js'
import { buildInstitutionReadiness, readinessCsv } from '../../utils/phase35Readiness.js'

import { operationalFindings } from '../../utils/phase56Portfolio.js'
const findings=ref(null)
const course=ref(''),gradePage=ref(null),gradeError=ref(''),gradeBusy=ref(false)
let gradeGeneration=0
async function reconcile(after=null){
 if(gradeBusy.value||!/^\d+$/.test(course.value)||Number(course.value)<1)return
 const oid=course.value,g=++gradeGeneration,epoch=getAuthEpoch(),current=()=>active&&g===gradeGeneration&&epoch===getAuthEpoch()&&oid===course.value
 gradeBusy.value=true;gradeError.value='';gradePage.value=null
 try{const value=await api.academicSuite.reconciliation(oid,after);if(current())gradePage.value=value}catch(e){if(current())gradeError.value=e.message||'Unable to reconcile course.'}finally{if(g===gradeGeneration)gradeBusy.value=false}
}
function resetGrade(){gradeGeneration++;gradePage.value=null;gradeError.value='';gradeBusy.value=false}
const loading=ref(false), error=ref(''), report=ref(null)
const reviewOnly=computed(()=>report.value?.checks?.filter(x=>x.status!=='PASS')||[])
let generation=0, active=true, reportEpoch=-1
onBeforeUnmount(()=>{active=false;generation++;resetGrade()})
watch(()=>auth.state.user,()=>{generation++;report.value=null;findings.value=null;reportEpoch=-1;resetGrade()},{flush:'sync'})
async function load(){
  const current=++generation, epoch=getAuthEpoch()
  const valid=()=>active&&current===generation&&epoch===getAuthEpoch()
  loading.value=true;error.value='';report.value=null;findings.value=null;reportEpoch=-1
  try {
    const [operations,semester]=await Promise.allSettled([api.adminManagement.operations(),api.adminManagement.semesterPlanner()])
    if(!valid())return
    if(operations.status==='rejected'||semester.status==='rejected')error.value='Some authorized reports are unavailable. Missing checks remain unknown; this is a partial review.'
    report.value=buildInstitutionReadiness(operations.status==='fulfilled'?operations.value:null,semester.status==='fulfilled'?semester.value:null)
    findings.value=operationalFindings(semester.status==='fulfilled'?semester.value:null)
    reportEpoch=epoch
  }catch(_e){if(valid())error.value='The authorized readiness snapshot could not be evaluated.'}
  finally{if(valid())loading.value=false}
}
function exportReview(){
  if(loading.value||!report.value||reportEpoch!==getAuthEpoch())return
  const blob=new Blob([readinessCsv(report.value)],{type:'text/csv;charset=utf-8'})
  const url=URL.createObjectURL(blob)
  const a=document.createElement('a');a.href=url;a.download='edusphere-college-readiness-review.csv';document.body.appendChild(a);a.click();a.remove();setTimeout(()=>URL.revokeObjectURL(url),1000)
}
onMounted(load)
</script>
<template>
  <AppShell>
    <template #title>College readiness</template>
    <div class="page-heading"><div><div class="eyebrow">ADMINISTRATION / READ ONLY</div><h1>Institution readiness center</h1><p>Review Oracle metadata and academic setup before a campus rollout. This screen makes no academic or database changes.</p></div><div class="page-actions"><button class="btn btn-soft" type="button" :disabled="loading" @click="load">{{loading?'Checking…':'Refresh evidence'}}</button><button class="btn btn-primary" type="button" :disabled="!report" @click="exportReview">Export review CSV</button></div></div>
    <div class="notice notice-info" role="note">Not a deployment certificate. Database backup/restore, grading, permission testing, performance, SSO, accessibility and disaster recovery require independent verification.</div>
    <p v-if="error" class="notice notice-error" role="alert">{{error}}</p>
    <p v-if="loading" role="status">Loading authorized operational metadata…</p>
    <section class="readiness-panel"><h2>Security and official-grade review</h2><p>Review security configuration and scan readiness in <RouterLink to="/profile">Profile &amp; access</RouterLink>. Reconcile an authorized course before publication; this report makes no writes.</p><form @submit.prevent="reconcile()"><label>Course offering ID<input v-model="course" @input="resetGrade" class="input" inputmode="numeric" pattern="[1-9][0-9]*" maxlength="10" required :disabled="gradeBusy"/></label><button class="btn btn-soft" :disabled="gradeBusy">Review first page</button></form><p v-if="gradeError" role="alert">{{gradeError}}</p><div v-if="gradePage" role="status">{{gradePage.students.length}} enrollments on this page · {{gradePage.students.filter(row=>!row.ready).length}} blocked</div><div v-if="gradePage" class="table-scroll" tabindex="0" aria-label="Grade reconciliation results"><table><thead><tr><th>Enrollment</th><th>Published grade</th><th>Readiness</th><th>Blocking discrepancies</th></tr></thead><tbody><tr v-for="row in gradePage.students" :key="row.enrollment_id"><td>{{row.enrollment_id}}</td><td>{{row.published_grade??'Not published'}}</td><td>{{row.ready?'Ready':'Review required'}}</td><td>{{row.blockers.join(', ')||'None'}}</td></tr></tbody></table></div><button v-if="gradePage?.next_after" type="button" class="btn btn-soft" :disabled="gradeBusy" @click="reconcile(gradePage.next_after)">Next 50 enrollments</button></section>
    <template v-if="report">
      <div class="readiness-banner" role="status"><strong>Automated status: {{report.status.replaceAll('_',' ')}}</strong><span>{{reviewOnly.length}} automated item(s) need review. {{report.external.length}} external release gates remain unverified.</span></div>
      <div class="readiness-grid">
        <section class="readiness-panel"><h2>Schema and academic operations</h2><div v-for="c in report.checks" :key="c.code" class="readiness-row"><div><strong>{{c.label}}</strong><p>{{c.detail}}</p></div><div class="readiness-result"><span :class="{'good':c.status==='PASS'}">{{c.status}}</span><small v-if="c.count!==null">{{c.count}}</small></div></div></section>
        <section class="readiness-panel"><h2>Independent release gates</h2><p>These cannot be marked passed from database metadata or a successful Vite build.</p><div v-for="c in report.external" :key="c.code" class="readiness-row"><div><strong>{{c.label}}</strong></div><span class="readiness-muted">NOT VERIFIED</span></div></section>
      </div>
      <section class="readiness-panel"><h2>Actionable semester findings</h2><p>Stored schedule, staffing and capacity findings for planned and open offerings. Counts in the readiness cards may use narrower scopes; this list includes planned offerings too.</p><p v-if="findings===null">Complete findings unavailable. Open semester planner to investigate.</p><p v-else-if="!findings.length">No findings returned for the stored slots.</p><template v-else><div v-for="(f,i) in findings" :key="i" class="readiness-row"><div><strong>{{f.kind.replaceAll('_',' ')}}</strong><p>{{f.detail}}</p><p v-for="o in f.offerings" :key="o.id">{{o.course}} · Section {{o.section}} · Offering #{{o.id}} · Semester #{{o.semester_id}} · {{o.status}}</p></div><RouterLink class="btn btn-soft" to="/admin/semester-planner">Review semester</RouterLink></div></template></section>
      <div class="readiness-panel"><h2>Recommended administrator workflow</h2><p>Review flagged offerings, resolve missing teaching assignments or capacity problems, verify backups and live coding tests separately, then sign off using your institution's documented change-control procedure.</p><div class="readiness-links"><RouterLink class="btn btn-soft" to="/admin/semester-planner">Review semester</RouterLink><RouterLink class="btn btn-soft" to="/admin/operations">Oracle operations</RouterLink><RouterLink class="btn btn-soft" to="/admin/management">Academic administration</RouterLink><RouterLink class="btn btn-soft" to="/admin/reports">Academic reports</RouterLink></div><p class="readiness-muted">Checked: {{report.checkedAt}} (browser-local time representation). No student identities, answer keys, marks or submissions are included in this report.</p></div>
    </template>
  </AppShell>
</template>
<style scoped>
.readiness-grid{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:1rem;margin:1rem 0}.readiness-panel{border:1px solid var(--border,#d1d5db);border-radius:.8rem;background:var(--surface,#fff);padding:1.1rem;min-width:0;margin:1rem 0}.readiness-panel h2{font-size:1.05rem;margin:0 0 1rem}.readiness-panel p{color:var(--text-secondary,#64748b);line-height:1.5}.readiness-banner{border:1px solid var(--border,#d1d5db);background:var(--surface-subtle,#edf3fa);padding:1rem;border-radius:.65rem;display:grid;gap:.3rem;margin:1rem 0}.readiness-row{padding:.7rem 0;border-bottom:1px solid var(--border,#d1d5db);display:flex;gap:1rem;align-items:start;justify-content:space-between}.readiness-row strong{font-size:.9rem}.readiness-row p{font-size:.8rem;margin:.3rem 0 0}.readiness-result{display:grid;text-align:right;font-size:.82rem;font-weight:700;color:#aa4b31}.readiness-result .good{color:#087f5b}.readiness-result small{color:var(--text-secondary,#64748b)}.readiness-muted{font-size:.82rem;color:var(--text-secondary,#64748b)}.readiness-links{display:flex;flex-wrap:wrap;gap:.5rem}@media(max-width:900px){.readiness-grid{grid-template-columns:1fr}.readiness-row{flex-wrap:wrap}}
</style>
