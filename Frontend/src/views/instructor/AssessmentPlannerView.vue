<script setup>
import { computed, onMounted, ref } from 'vue'
import AppShell from '../../components/AppShell.vue'
import SectionCard from '../../components/SectionCard.vue'
import LoadingState from '../../components/LoadingState.vue'
import { api } from '../../services/api.js'
import { auth } from '../../stores/auth.js'
import { toast } from '../../stores/toast.js'
import { asRows, makeActivityRows, timelineStatus, planningCsv } from '../../utils/assessmentPlanning.js'
const offerings=ref([]),activities=ref([]),loading=ref(true),error=ref(''),partial=ref([])
const search=ref(''),classFilter=ref('ALL'),kindFilter=ref('ALL'),timeFilter=ref('ALL'),practiceFilter=ref('ALL')
const isInstructor=computed(()=>auth.state.user?.role==='INSTRUCTOR')
const activityRows=computed(()=>activities.value.map(a=>({...a,status:timelineStatus(a.deadline)})))
const filtered=computed(()=>activityRows.value.filter(a=>(classFilter.value==='ALL'||String(a.offering_id)===classFilter.value)
  &&(kindFilter.value==='ALL'||a.kind===kindFilter.value)
  &&(timeFilter.value==='ALL'||a.status===timeFilter.value)
  &&(practiceFilter.value==='ALL'||(a.practice?'PRACTICE':'GRADED')===practiceFilter.value)
  &&`${a.course_code} ${a.course_name} ${a.section_code} ${a.title}`.toLowerCase().includes(search.value.trim().toLowerCase()))
 .sort((a,b)=>String(a.deadline||'9999').localeCompare(String(b.deadline||'9999'))||a.title.localeCompare(b.title)))
const dueSoon=computed(()=>activityRows.value.filter(a=>a.status==='Next 7 days').length)
const withoutDeadlines=computed(()=>activityRows.value.filter(a=>a.status==='No deadline').length)
const practiceCount=computed(()=>activityRows.value.filter(a=>a.practice).length)
const pooled=computed(()=>activityRows.value.filter(a=>a.kind==='Quiz'&&Number(a.draw_count)>0))
async function load(){
 loading.value=true;error.value='';partial.value=[];activities.value=[]
 try {
  if(!isInstructor.value)throw new Error('Instructor access required.')
  const data=asRows(await api.academics.instructorOfferings())
  offerings.value=data.filter(o=>Number.isSafeInteger(Number(o.offering_id))&&Number(o.offering_id)>0)
  // Bounded per-class requests, so an instructor with many offerings does not flood the API.
  const collected=[]
  for(let start=0;start<offerings.value.length;start+=5){
   const batch=offerings.value.slice(start,start+5)
   const results=await Promise.all(batch.map(async o=>{
    const [quizzes,assignments]=await Promise.allSettled([
      api.quizzes.listOffering(o.offering_id),api.assignments.listOffering(o.offering_id)])
    if(quizzes.status==='rejected'||assignments.status==='rejected')partial.value.push(`${o.course_code} · ${o.section_code}: some activity data is unavailable`)
    return makeActivityRows(o,quizzes.status==='fulfilled'?quizzes.value:[],assignments.status==='fulfilled'?assignments.value:[])
   }))
   for(const result of results)collected.push(...result)
  }
  activities.value=collected
 }catch(e){error.value=e.message||'Could not load assessment overview.'}finally{loading.value=false}
}
function exportReport(){
  const content=planningCsv(filtered.value)
  const url=URL.createObjectURL(new Blob([content],{type:'text/csv;charset=utf-8'}))
  const link=document.createElement('a');link.href=url;link.download='edusphere_instructor_assessments.csv';document.body.appendChild(link);link.click();link.remove();URL.revokeObjectURL(url)
  toast.success('Filtered activity overview exported. It contains no student marks or answer keys.')
}
onMounted(load)
</script>
<template>
<AppShell>
  <template #title>Assessment planner</template>
  <div class="page-heading"><div><div class="eyebrow">Phase 14 · Instructor workspace</div><h1>Assessment planner</h1><p>See your quizzes and assignments in one place, review upcoming deadlines and open the right class to make changes.</p></div><button class="btn btn-secondary" type="button" :disabled="loading" @click="load">Refresh</button></div>
  <div v-if="error" role="alert" class="notice notice-error">{{error}}</div>
  <LoadingState v-else-if="loading" message="Loading your class assessment overview…"/>
  <template v-else>
    <div v-if="partial.length" class="notice notice-warning" role="status">Some classes could not be fully loaded. Counts and exports may be incomplete. <ul><li v-for="p in partial" :key="p">{{p}}</li></ul></div>
    <div class="stats-grid" style="margin-bottom:18px">
      <div class="card" style="padding:16px"><small>Assigned classes</small><h2>{{offerings.length}}</h2></div>
      <div class="card" style="padding:16px"><small>Activities</small><h2>{{activities.length}}</h2></div>
      <div class="card" style="padding:16px"><small>Due in 7 days</small><h2>{{dueSoon}}</h2></div>
      <div class="card" style="padding:16px"><small>Practice activities</small><h2>{{practiceCount}}</h2></div>
    </div>
    <SectionCard title="Find and prioritize" subtitle="This overview is read-only. All edits use the existing instructor-authorized course or question-bank pages.">
      <div class="form-grid form-grid-3">
        <div class="field"><label for="phase14-search">Search title, course or section</label><input id="phase14-search" v-model="search" class="input" placeholder="Search assessments…"/></div>
        <div class="field"><label for="phase14-class">Class</label><select id="phase14-class" v-model="classFilter" class="select"><option value="ALL">All my classes</option><option v-for="o in offerings" :key="o.offering_id" :value="String(o.offering_id)">{{o.course_code}} · {{o.section_code}}</option></select></div>
        <div class="field"><label for="phase14-kind">Type</label><select id="phase14-kind" v-model="kindFilter" class="select"><option value="ALL">Quizzes and assignments</option><option>Quiz</option><option>Assignment</option></select></div>
        <div class="field"><label for="phase14-due">Deadline</label><select id="phase14-due" v-model="timeFilter" class="select"><option value="ALL">All dates</option><option>Next 7 days</option><option>Later</option><option>Past</option><option>No deadline</option></select></div>
        <div class="field"><label for="phase14-practice">Assessment mode</label><select id="phase14-practice" v-model="practiceFilter" class="select"><option value="ALL">Practice and graded</option><option value="PRACTICE">Practice only</option><option value="GRADED">Graded only</option></select></div>
        <div class="field" style="justify-content:end;align-items:start"><label>Export filtered overview</label><button type="button" class="btn btn-secondary" @click="exportReport">Export CSV ({{filtered.length}})</button></div>
      </div>
      <p class="help">{{filtered.length}} matching activities. {{withoutDeadlines}} have no recorded deadline. The exported file contains only activity metadata, never student results or answer keys.</p>
      <div v-if="!filtered.length" class="notice notice-info">No matching quizzes or assignments. Adjust the filters, or open a class to create one.</div>
      <div v-else style="overflow-x:auto"><table class="data-table" style="width:100%"><thead><tr><th>Course</th><th>Activity</th><th>Mode</th><th>Deadline</th><th>Status</th><th>Open</th></tr></thead><tbody>
        <tr v-for="a in filtered" :key="`${a.offering_id}:${a.kind}:${a.id}`"><td>{{a.course_code}} · {{a.section_code}}</td><td><strong>{{a.title}}</strong><small style="display:block">{{a.kind}}{{a.draw_count?' · Draw '+a.draw_count+' per attempt':''}}</small></td><td>{{a.practice?'Practice':'Graded'}}</td><td>{{a.deadline?new Date(a.deadline).toLocaleString():'Not set'}}</td><td>{{a.status}}</td><td><RouterLink class="btn btn-soft btn-sm" :to="`/offerings/${a.offering_id}?tab=${a.kind==='Quiz'?'quizzes':'assignments'}`">Open class</RouterLink><RouterLink v-if="a.kind==='Quiz'" class="btn btn-soft btn-sm" :to="`/instructor/quizzes/${a.id}/grading`">Review grades</RouterLink></td></tr>
      </tbody></table></div>
    </SectionCard>
    <SectionCard title="Question-pool preparation" subtitle="For practice quizzes drawing fewer questions than their attached pools.">
      <div v-if="!pooled.length" class="notice notice-info">No practice question-draw configurations were returned from your assigned classes.</div>
      <p v-else class="help">{{pooled.length}} quizzes use question draws. Review their pools in the question bank. This planner does not claim a pool is ready without checking the actual attached questions and server readiness checks.</p>
      <RouterLink to="/question-bank" class="btn btn-primary">Open question bank</RouterLink>
    </SectionCard>
    <SectionCard title="Reusable authoring presets" subtitle="Practice quiz and assignment creation forms now support named local presets. No hidden answers, official component IDs or deadlines are copied.">
      <p>Open a course workspace and choose its Quizzes or Assignments tab to save or apply a preset. Presets stay on the device used for authoring.</p>
      <p class="help">The question bank also supports topic filtering and a reviewed, sequential bulk-attachment queue. Backend permissions remain the source of authority.</p>
    </SectionCard>
  </template>
</AppShell>
</template>
