<script setup>
import { ref, onUnmounted, watch } from 'vue'
import { api } from '../services/api.js'
import { getAuthEpoch } from '../services/http.js'
import { auth } from '../stores/auth.js'
const props=defineProps({capture:{type:Function,required:true},canSubmit:Boolean})
const available=ref(null),items=ref([]),selected=ref(null),busy=ref(false),message=ref(''),pending=ref(null)
let generation=0
const ownerEpoch=getAuthEpoch()
const owner=()=>`${auth.state.user?.username||''}:${auth.state.user?.role||''}`
const initialOwner=owner()
function reset(){generation++;items.value=[];selected.value=null;pending.value=null;available.value=null;busy.value=false;message.value=''}
watch(owner,reset,{flush:'sync'})
watch(()=>auth.state.user,reset,{flush:'sync'})
onUnmounted(reset)
const current=()=>owner()===initialOwner&&getAuthEpoch()===ownerEpoch
async function operate(fn){
 if(busy.value||!current())return
 const ticket=++generation;busy.value=true;message.value=''
 const live=()=>ticket===generation&&current()
 try{await fn(live)}catch(error){if(live())message.value=error?.message||'Practice queue request failed.'}finally{if(live())busy.value=false}
}
async function refresh(){await operate(async live=>{const data=await api.studio.jobs();if(!live())return;available.value=data.enabled;items.value=data.items;selected.value=null})}
async function enqueue(retry=false){
 if(!available.value||!current()||(!retry&&!props.canSubmit))return
 if(retry&&!pending.value)return
 if(!window.confirm(retry?'Retry the same queued practice snapshot?':'Queue a private copy of the current source and input? This is not an assessment submission.'))return
 await operate(async live=>{
  if(!retry){const snapshot=props.capture();pending.value={...snapshot,request_id:crypto.randomUUID()}}
  const response=await api.studio.enqueue(pending.value);if(!live())return
  pending.value=null;message.value=`Practice job ${response.state}. Refresh to check its progress.`
  const data=await api.studio.jobs();if(live()){available.value=data.enabled;items.value=data.items}
 })
}
async function inspect(id){await operate(async live=>{const data=await api.studio.job(id);if(live())selected.value=data})}
async function cancel(id){if(!window.confirm('Cancel this queued practice job?'))return;await operate(async live=>{const data=await api.studio.cancelJob(id);if(!live())return;selected.value=data;const list=await api.studio.jobs();if(live()){available.value=list.enabled;items.value=list.items}})}
</script>
<template>
 <details class="practice-jobs ide-local-tests">
  <summary>Queued practice runs (optional)</summary>
  <p>Private standard-runtime jobs only. A configured worker must process the queue. No hidden tests or official marks. Results belong to this login session and expire; source is retained while queued.</p>
  <div class="practice-actions">
   <button class="ide-btn" type="button" :disabled="busy" @click="refresh">Refresh queue</button>
   <button v-if="available" class="ide-btn" type="button" :disabled="busy||!canSubmit||!!pending" @click="enqueue(false)">Queue current source</button>
   <button v-if="pending" class="ide-btn" type="button" :disabled="busy||!available" @click="enqueue(true)">Retry same snapshot</button>
   <button v-if="pending" class="ide-btn" type="button" :disabled="busy" @click="pending=null">Discard retry snapshot</button>
  </div>
  <p v-if="available===false" role="status">Practice queue disabled by administrator.</p>
  <p v-if="message" role="status" aria-live="polite">{{message}}</p>
  <ul v-if="available" class="practice-items" aria-label="Private practice runs">
   <li v-for="job in items" :key="job.id"><span>{{job.language}} · {{job.state}} · {{new Date(job.created*1000).toLocaleString()}}</span><button type="button" class="ide-btn" :disabled="busy" @click="inspect(job.id)">View result</button><button v-if="job.state==='QUEUED'" type="button" class="ide-btn" :disabled="busy" @click="cancel(job.id)">Cancel</button></li>
  </ul>
  <div v-if="selected" class="practice-result" aria-label="Selected practice result" role="status"><strong>{{selected.state}}</strong><p v-if="selected.reason">{{selected.reason}}</p><template v-if="selected.result"><p>{{selected.result.status}}</p><pre tabindex="0" aria-label="Standard output">{{selected.result.stdout||'(empty)'}}</pre><pre tabindex="0" aria-label="Diagnostics">{{selected.result.stderr||'(none)'}}</pre></template></div>
 </details>
</template>
<style scoped>
.practice-jobs{min-width:0;overflow-wrap:anywhere}.practice-actions,.practice-items li{display:flex;flex-wrap:wrap;align-items:center;gap:.5rem}.practice-items{padding-inline-start:1.25rem}.practice-items li{margin-block:.5rem}.practice-result pre{white-space:pre-wrap;overflow-wrap:anywhere;max-height:18rem;overflow:auto}.practice-actions button:focus-visible,.practice-items button:focus-visible,.practice-result pre:focus-visible{outline:2px solid currentColor;outline-offset:2px}
</style>
