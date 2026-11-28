<script setup>
import { computed, ref, watch } from 'vue'
import { api } from '../services/api.js'
const props=defineProps({courses:{type:Array,default:()=>[]}})
const selected=ref(''), data=ref(null), busy=ref(false), error=ref('')
const offerings=computed(()=>props.courses.filter(c=>Number.isInteger(Number(c.offering_id))&&Number(c.offering_id)>0))
let requestId=0
async function load(){
  const ticket=++requestId
  data.value=null;error.value=''
  if(!selected.value){busy.value=false;return}
  busy.value=true
  try{const result=await api.insights.topicTrajectory(selected.value);if(ticket===requestId)data.value=result}
  catch(e){if(ticket===requestId)error.value=e.message||'Topic progress is unavailable.'}
  finally{if(ticket===requestId)busy.value=false}
}
watch(offerings,values=>{
  if(!values.some(c=>String(c.offering_id)===selected.value))selected.value=values.length?String(values[0].offering_id):''
}, {immediate:true})
watch(selected,load,{immediate:true})
const percent=v=>v==null?'No score':`${Number(v).toFixed(1)}%`
</script>
<template>
<section class="studio-panel" aria-labelledby="trajectory-title">
  <div class="studio-section-heading"><div><span class="studio-section-kicker">PRIVATE PRACTICE</span><h2 id="trajectory-title">My topic progression</h2></div><button class="btn btn-soft btn-sm" type="button" :disabled="busy||!selected" @click="load">{{busy?'Loading…':'Refresh'}}</button></div>
  <p class="studio-section-desc">Weekly topic scores from your own released, closed practice quizzes. Official GPA and marks remain unchanged.</p>
  <label for="trajectory-course">Course</label>
  <select id="trajectory-course" v-model="selected" class="select" :disabled="!offerings.length">
    <option v-for="c in offerings" :key="c.offering_id" :value="String(c.offering_id)">{{c.course_code}} · {{c.course_name}}</option>
  </select>
  <p v-if="error" role="alert" class="notice notice-error">{{error}}</p>
  <p v-else-if="busy" class="studio-section-desc">Loading topic history…</p>
  <p v-else-if="!data?.rows?.length" class="studio-section-desc">No released practice-topic evidence yet.</p>
  <div v-else class="atlas-trajectory-list"><div v-for="row in data.rows" :key="`${row.week}:${row.topic}:${row.kind}`" class="atlas-trajectory-item"><strong>{{row.topic}}</strong><span>{{row.week}} · {{row.responses}} response{{row.responses===1?'':'s'}}</span><b>{{percent(row.mean_percent)}}</b></div></div>
  <small v-if="data?.truncated" class="studio-section-desc">Showing the first 250 weekly topic groups.</small>
</section>
</template>
<style scoped>.atlas-trajectory-list{display:grid;gap:.6rem;margin-top:1rem}.atlas-trajectory-item{display:grid;grid-template-columns:1fr auto;align-items:center;border:1px solid var(--line,#d7dee5);padding:.7rem;border-radius:10px;gap:.25rem}.atlas-trajectory-item span{font-size:.8rem;opacity:.75;grid-column:1}.atlas-trajectory-item b{grid-row:1/3;grid-column:2}</style>
