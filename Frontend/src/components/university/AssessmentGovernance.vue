<script setup>
import {ref,computed,onBeforeUnmount,watch} from 'vue'
import {university as u} from '../../services/university.js'
import {getAuthEpoch} from '../../services/http.js'
const props=defineProps({offering:{type:[String,Number],required:true}})
const report=ref(null),busy=ref(false),error=ref(''),only=ref(false)
let generation=0
function reset(){generation++;report.value=null;error.value='';busy.value=false}
watch(()=>props.offering,reset,{flush:'sync'});onBeforeUnmount(reset)
const visible=computed(()=> (report.value?.components||[]).filter(r=>!only.value||r.findings.length))
async function load(){reset();const g=generation,epoch=getAuthEpoch(),oid=props.offering;const current=()=>generation===g&&epoch===getAuthEpoch()&&oid===props.offering;busy.value=true;try{const d=await u.governance(oid);if(current())report.value=d}catch(e){if(current())error.value=e.message||'Report unavailable.'}finally{if(current())busy.value=false}}
</script>
<template><article class="governance"><h3>Official assessment configuration review</h3><p>Review component links, assessment timing and question availability before publication. No marks or schedules are changed.</p><button class="btn btn-soft" :disabled="busy" @click="load">Review assessment configuration</button><p v-if="busy" role="status">Loading report…</p><p v-if="error" role="alert">{{error}}</p><template v-if="report"><p>Total weight {{report.weight_total}}% · {{report.flagged_components}} flagged components</p><p v-if="report.findings.length" role="alert">{{report.findings.join(', ')}}</p><label class="check"><input type="checkbox" v-model="only"> Show flagged components only</label><p v-if="!visible.length">No matching components.</p><div class="scroll"><table><thead><tr><th>Component</th><th>Weight</th><th>Linked assignment / quiz / exam</th><th>Findings</th></tr></thead><tbody><tr v-for="r in visible" :key="r.component_id"><td>{{r.component_name}} · {{r.component_type}}</td><td>{{r.weight_percentage}}%</td><td>{{r.linked_activity_counts.ASSIGNMENT}} / {{r.linked_activity_counts.QUIZ}} / {{r.linked_activity_counts.EXAM}}</td><td>{{r.findings.join(', ')||'No configuration flags'}}</td></tr></tbody></table></div><p>{{report.note}}</p></template></article></template>
<style scoped>.governance{display:grid;gap:.7rem;border:1px solid #8795a54f;border-radius:10px;padding:1rem}.scroll{overflow:auto}table{width:100%;text-align:left;border-collapse:collapse}th,td{padding:.5rem;border-bottom:1px solid #8795a54f}button{justify-self:start}.check{display:flex;gap:.5rem;align-items:center}h3,p{margin:0}</style>
