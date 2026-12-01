<script setup>
import { ref, onUnmounted, watch } from 'vue'
import SectionCard from '../SectionCard.vue'
import { api } from '../../services/api.js'
import { getAuthEpoch } from '../../services/http.js'
const props=defineProps({offeringId:{type:Number,required:true}})
const report=ref(null), busy=ref(false), error=ref('')
let generation=0
function reset(){generation++;report.value=null;busy.value=false;error.value=''}
watch(()=>props.offeringId,reset,{flush:'sync'})
onUnmounted(reset)
async function load(){
 reset();const ticket=generation,epoch=getAuthEpoch(),id=props.offeringId
 const current=()=>ticket===generation&&epoch===getAuthEpoch()&&id===props.offeringId
 busy.value=true
 try{
  const value=await api.learning.deliveryReadiness(id)
  if(!current())return
  if(Number(value?.offering_id)!==id||!value.totals||!Array.isArray(value.modules))throw Error('Invalid course readiness report.')
  report.value=value
 }catch(e){if(current())error.value=e.message||'Unable to load readiness.'}
 finally{if(current())busy.value=false}
}
</script>
<template>
 <SectionCard title="Course delivery readiness" subtitle="Check learning outcomes, lesson content and scheduled publication before teaching.">
  <button type="button" class="btn btn-soft" :disabled="busy" @click="load">{{busy?'Checking…':'Check learning content'}}</button>
  <p v-if="error" class="notice notice-error" role="alert">{{error}}</p>
  <template v-if="report">
   <p role="status">{{report.totals.modules}} modules · {{report.totals.drafts}} drafts · {{report.totals.scheduled}} scheduled · {{report.totals.lessons}} lessons · {{report.totals.modules_needing_review}} with suggestions</p>
   <p v-if="report.truncated" class="notice notice-warning">Incomplete path coverage. This report is not a full readiness check.</p>
   <p class="help">{{report.note}}</p>
   <p v-if="!report.modules.length">No learning modules yet. Open Learning path to add one.</p>
   <details v-for="m in report.modules" :key="m.module_id" :open="m.issues.length>0">
    <summary>{{m.title}} · {{m.status}} · {{m.lesson_count}} lessons · {{m.issues.length}} suggestions</summary>
    <ul v-if="m.issues.length"><li v-for="issue in m.issues" :key="issue">{{issue}}</li></ul><p v-else>No content suggestions from this check.</p>
   </details>
  </template>
 </SectionCard>
</template>
