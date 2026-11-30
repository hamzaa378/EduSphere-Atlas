<script setup>
import { computed, onMounted, onUnmounted, ref, watch } from 'vue'
import { api } from '../services/api.js'
import { auth } from '../stores/auth.js'
import { getAuthEpoch } from '../services/http.js'
import { gradingOverview } from '../utils/preview5aWorkspace.js'
const props=defineProps({role:String,examCount:Number,courseCount:Number})
const workload=ref(null), busy=ref(false), error=ref('')
const priorityCourses=computed(()=>workload.value?.courses.filter(c=>c.pending>0).slice(0,5)||[])
let generation=0
const actions=computed(()=>({
 STUDENT:[['Study planner','Organize upcoming learning activities','/student/planner'],['My performance','Review assessment results and published grades','/student/performance'],['Quiz history','Review recorded attempts and available feedback','/student/quiz-attempts'],['Web Studio','Practice programming and web development','/web-studio']],
 INSTRUCTOR:[['Grading center','Process submitted assessment work','/instructor/grading-center'],['Assessment planning','Review deadlines and exam duration','/instructor/assessment-planner'],['Teaching queue','Find activities across assigned classes','/instructor/teaching-queue'],['Question bank','Create and reuse assessment questions','/question-bank']],
 ADMIN:[['Semester review','Review demand, closure, exams and integrity','/university-center?task=overview'],['Registration integrity','Inspect conflicting enrollments','/university-center?task=duplicates'],['Student services','Find records and manage registration holds','/university-center?task=services'],['Registration policies','Configure semester rules','/university-center?task=policy'],['Database operations','Inspect schema availability and configuration','/admin/operations']]
}[props.role]||[]))
async function load(){
 const g=++generation, epoch=getAuthEpoch(); workload.value=null; error.value=''; busy.value=false
 if(props.role!=='INSTRUCTOR'||auth.state.user?.role!=='INSTRUCTOR')return
 busy.value=true
 try{const data=await api.academicSuite.gradingWorkload();if(g!==generation||epoch!==getAuthEpoch())return
  workload.value=gradingOverview(data)
 }catch(e){if(g===generation&&epoch===getAuthEpoch())error.value=e.message||'Grading workload unavailable.'}
 finally{if(g===generation)busy.value=false}
}
onMounted(load)
watch(()=>[auth.state.user,props.role],load,{flush:'sync'})
onUnmounted(()=>{generation++})
</script>
<template>
<section class="action-center studio-panel" aria-label="Academic action center">
 <header><div><small>ACADEMIC ACTION CENTER</small><h2>What would you like to do?</h2></div><RouterLink to="/notifications" class="btn btn-soft">Notifications</RouterLink></header>
 <div v-if="role==='INSTRUCTOR'" class="action-summary" aria-live="polite"><strong>{{busy?'Loading grading workload…':error?'Grading workload unavailable':`${workload?.total.pending??'—'} submissions awaiting processing`}}</strong><button type="button" class="btn btn-soft" :disabled="busy" @click="load">Refresh</button><p v-if="error" role="alert">{{error}}</p></div>
 <div v-if="role==='INSTRUCTOR'&&workload&&!busy" class="action-workload"><p>{{workload.courses.length}} assigned classes in report · {{workload.courses.filter(c=>c.pending>0).length}} with pending activity</p><RouterLink v-for="course in priorityCourses" :key="course.id" class="action-link" :to="{path:'/instructor/grading-center',query:{offering_id:course.id}}"><strong>{{course.code}} · {{course.section}} <span>{{course.pending}} pending →</span></strong><span>{{course.pendingActivities}} activities awaiting processing</span></RouterLink><p v-if="!priorityCourses.length">No pending submissions in the loaded report.</p><small>Assignment counts use latest versions; quiz counts are submitted attempts. Open Grading Center for all classes or to load a single class if this report is unavailable.</small></div>
 <p v-if="role==='STUDENT'" class="action-summary">{{courseCount??'Unavailable'}} active classes · {{examCount??'Unavailable'}} upcoming exams. Open Academic task center below for assignment and quiz dates.</p>
 <div class="action-grid"><RouterLink v-for="[title,desc,to] in actions" :key="to" :to="to" class="action-link"><strong>{{title}} <span aria-hidden="true">→</span></strong><span>{{desc}}</span></RouterLink></div>
</section>
</template>
<style scoped>
.action-workload{display:grid;gap:.4rem}.action-workload p{margin:.2rem 0}.action-center{margin-block:1rem;display:grid;gap:.8rem}.action-center header{display:flex;align-items:center;justify-content:space-between;flex-wrap:wrap;gap:.5rem}.action-center h2{margin:.2rem 0}.action-center small{font-size:.72rem;letter-spacing:.08em;font-weight:700}.action-grid{display:grid;grid-template-columns:repeat(auto-fit,minmax(190px,1fr));gap:.65rem}.action-link{display:grid;gap:.4rem;padding:.8rem;border:1px solid var(--border,#8795a5);border-radius:10px;text-decoration:none;color:inherit}.action-link strong{display:flex;justify-content:space-between;gap:.5rem}.action-link:hover{background:#0891b210}.action-link:focus-visible{outline:3px solid #0ea5e9;outline-offset:2px}.action-link>span{font-size:.85rem}.action-summary{display:flex;gap:.7rem;align-items:center;flex-wrap:wrap;margin:0}.action-summary p{flex-basis:100%;margin:0}
</style>
