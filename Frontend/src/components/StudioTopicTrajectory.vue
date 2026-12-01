<script setup>
import { computed, ref, watch, onBeforeUnmount } from 'vue'
import { auth } from '../stores/auth.js'
import { getAuthEpoch } from '../services/http.js'
import { outcomePercent } from '../utils/programmingAnalytics.js'
import DataTable from './DataTable.vue'
import { api } from '../services/api.js'
const props=defineProps({courses:{type:Array,default:()=>[]}})
const selected=ref(''), data=ref(null), busy=ref(false), error=ref('')
const offerings=computed(()=>props.courses.filter(c=>Number.isInteger(Number(c.offering_id))&&Number(c.offering_id)>0))
const history=ref(null), historyBusy=ref(false), historyError=ref('')
let requestId=0, historyId=0, topicController=null, historyController=null
function clearHistory(){++historyId;historyController?.abort();historyController=null;history.value=null;historyBusy.value=false;historyError.value=''}
function clearTopic(){++requestId;topicController?.abort();topicController=null;data.value=null;error.value='';busy.value=false}
function context(){return {user:auth.state.user,epoch:getAuthEpoch(),offering:selected.value}}
function valid(c){return c.user===auth.state.user&&c.epoch===getAuthEpoch()&&c.offering===selected.value}
async function load(){
  clearTopic()
  const c=context(),ticket=requestId
  if(!c.offering||c.user?.role!=='STUDENT')return
  const controller=new AbortController();topicController=controller
  const current=()=>ticket===requestId&&valid(c)&&!controller.signal.aborted
  busy.value=true
  try{const result=await api.insights.topicTrajectory(c.offering,controller.signal);if(current())data.value=result}
  catch(e){if(current())error.value=e?.message||'Topic progress is unavailable.'}
  finally{if(current()){busy.value=false;topicController=null}}
}
async function loadHistory(){
  clearHistory()
  const c=context(),ticket=historyId
  if(!c.offering||c.user?.role!=='STUDENT')return
  const controller=new AbortController();historyController=controller
  const current=()=>ticket===historyId&&valid(c)&&!controller.signal.aborted
  historyBusy.value=true
  try{const result=await api.insights.privatePracticeHistory(c.offering,controller.signal);if(current())history.value=result}
  catch(e){if(current())historyError.value=e?.message||'Practice history is unavailable.'}
  finally{if(current()){historyBusy.value=false;historyController=null}}
}
watch(offerings,values=>{
  if(!values.some(c=>String(c.offering_id)===selected.value))selected.value=values.length?String(values[0].offering_id):''
}, {immediate:true})
watch(()=>[selected.value,auth.state.user],()=>{clearHistory();load()},{immediate:true,flush:'sync'})
onBeforeUnmount(()=>{clearHistory();clearTopic()})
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
  <div style="margin-top:1rem">
    <h3>My weekly practice quiz history</h3>
    <p class="studio-section-desc">Whole-quiz scores, including quizzes without topic tags. Load on demand for the selected course.</p>
    <button type="button" class="btn btn-soft btn-sm" :disabled="historyBusy||!selected" @click="loadHistory">{{historyBusy?'Loading…':history?'Refresh practice history':'Load practice history'}}</button>
    <p v-if="historyBusy" role="status" class="muted">Retrieving visible practice scores…</p>
    <p v-if="historyError" role="alert" class="notice notice-error">{{historyError}}</p>
    <template v-if="history">
      <p v-if="history.truncated" role="status" class="notice notice-info">Partial weekly history.</p>
      <DataTable :rows="history.rows" :columns="[{key:'week',label:'ISO week'},{key:'visible_attempts',label:'Visible attempts'},{key:'scored',label:'Valid scores'},{key:'mean_percent',label:'Mean score'},{key:'best_percent',label:'Best score'}]" :searchable="false" :page-size="13" empty="No released, closed practice quizzes in this period.">
        <template #cell-mean_percent="{value}">{{outcomePercent(value)}}</template>
        <template #cell-best_percent="{value}">{{outcomePercent(value)}}</template>
      </DataTable>
      <p class="studio-radar-note">{{history.note}}</p>
    </template>
  </div>
</section>
</template>
<style scoped>.atlas-trajectory-list{display:grid;gap:.6rem;margin-top:1rem}.atlas-trajectory-item{display:grid;grid-template-columns:1fr auto;align-items:center;border:1px solid var(--line,#d7dee5);padding:.7rem;border-radius:10px;gap:.25rem}.atlas-trajectory-item span{font-size:.8rem;opacity:.75;grid-column:1}.atlas-trajectory-item b{grid-row:1/3;grid-column:2}</style>
