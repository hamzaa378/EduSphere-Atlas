<script setup>
import { computed, onMounted, onUnmounted, ref, watch } from 'vue'
import { api } from '../services/api.js'
import { auth } from '../stores/auth.js'
import { getAuthEpoch } from '../services/http.js'
const props=defineProps({role:String,examCount:Number,courseCount:Number})
const workload=ref(null), busy=ref(false), error=ref('')
let generation=0
const actions=computed(()=>({
 STUDENT:[['Registration','Review eligibility before selecting courses','/university-center?task=eligibility'],['Academic record','View published results and registration status','/university-center?task=services'],['Research','Review project milestones','/university-center?task=research'],['Study planner','Organize upcoming work','/student/planner']],
 INSTRUCTOR:[['Grading center','Process submitted assessment work','/instructor/grading-center'],['Assessment planning','Review deadlines and exam duration','/university-center?task=planning'],['Outcome editor','Map assessments to learning outcomes','/university-center?task=outcomes'],['Research supervision','Review assigned milestones','/university-center?task=research']],
 ADMIN:[['Semester review','Review demand, closure, exams and integrity','/university-center?task=overview'],['Registration integrity','Inspect conflicting enrollments','/university-center?task=duplicates'],['Student services','Find records and manage registration holds','/university-center?task=services'],['Registration policies','Configure semester rules','/university-center?task=policy'],['Database operations','Inspect schema availability and configuration','/admin/operations']]
}[props.role]||[]))
async function load(){
 const g=++generation, epoch=getAuthEpoch(); workload.value=null; error.value=''; busy.value=false
 if(props.role!=='INSTRUCTOR')return
 busy.value=true
 try{const data=await api.academicSuite.gradingWorkload();if(g!==generation||epoch!==getAuthEpoch())return
  if(!Number.isInteger(data?.totals?.pending)||data.totals.pending<0)throw new Error('Invalid workload response')
  workload.value=data.totals.pending
 }catch(e){if(g===generation&&epoch===getAuthEpoch())error.value=e.message||'Grading workload unavailable.'}
 finally{if(g===generation)busy.value=false}
}
onMounted(load)
watch(()=>[auth.state.user?.username,props.role],load)
onUnmounted(()=>{generation++})
</script>
<template>
<section class="action-center studio-panel" aria-label="Academic action center">
 <header><div><small>ACADEMIC ACTION CENTER</small><h2>What would you like to do?</h2></div><RouterLink to="/notifications" class="btn btn-soft">Notifications</RouterLink></header>
 <div v-if="role==='INSTRUCTOR'" class="action-summary" aria-live="polite"><strong>{{busy?'Loading grading workload…':error?'Grading workload unavailable':`${workload??'—'} submissions awaiting processing`}}</strong><button type="button" class="btn btn-soft" :disabled="busy" @click="load">Refresh</button><p v-if="error" role="alert">{{error}}</p></div>
 <p v-if="role==='STUDENT'" class="action-summary">{{courseCount??'Unavailable'}} active classes · {{examCount??'Unavailable'}} upcoming exams. Open Academic task center below for assignment and quiz dates.</p>
 <div class="action-grid"><RouterLink v-for="[title,desc,to] in actions" :key="to" :to="to" class="action-link"><strong>{{title}} <span aria-hidden="true">→</span></strong><span>{{desc}}</span></RouterLink></div>
</section>
</template>
<style scoped>
.action-center{margin-block:1rem;display:grid;gap:.8rem}.action-center header{display:flex;align-items:center;justify-content:space-between;flex-wrap:wrap;gap:.5rem}.action-center h2{margin:.2rem 0}.action-center small{font-size:.72rem;letter-spacing:.08em;font-weight:700}.action-grid{display:grid;grid-template-columns:repeat(auto-fit,minmax(190px,1fr));gap:.65rem}.action-link{display:grid;gap:.4rem;padding:.8rem;border:1px solid var(--border,#8795a5);border-radius:10px;text-decoration:none;color:inherit}.action-link strong{display:flex;justify-content:space-between;gap:.5rem}.action-link:hover{background:#0891b210}.action-link:focus-visible{outline:3px solid #0ea5e9;outline-offset:2px}.action-link>span{font-size:.85rem}.action-summary{display:flex;gap:.7rem;align-items:center;flex-wrap:wrap;margin:0}.action-summary p{flex-basis:100%;margin:0}
</style>
