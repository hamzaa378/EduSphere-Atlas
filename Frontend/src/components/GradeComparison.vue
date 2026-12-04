<script setup>
import {ref,watch,onBeforeUnmount} from 'vue'
import {api} from '../services/api.js'
import {getAuthEpoch} from '../services/http.js'
import {auth} from '../stores/auth.js'
const props=defineProps({offering:{type:[Number,String],required:true}})
const csv=ref(''),result=ref(null),error=ref(''),busy=ref(false);let generation=0
function reset(){generation++;csv.value='';result.value=null;error.value='';busy.value=false}
watch(()=>[props.offering,auth.state.user],reset,{flush:'sync'});onBeforeUnmount(reset)
async function compare(){if(busy.value||!csv.value.trim())return;const ticket=++generation,epoch=getAuthEpoch(),id=props.offering,body=csv.value;const current=()=>ticket===generation&&epoch===getAuthEpoch()&&id===props.offering;result.value=null;error.value='';busy.value=true
 try{const r=await api.academicSuite.gradeComparison(id,body);if(current())result.value=r}catch(e){if(current())error.value=e.message||'Comparison unavailable.'}finally{if(current())busy.value=false}}
</script>
<template><details class="card" style="padding:12px;margin-bottom:12px"><summary>Compare external grade CSV (private, read-only)</summary><p>Paste up to 200 rows with the exact header below. Missing official marks are not treated as zero. No official grades are imported or changed.</p><pre>enrollment_id,component_id,marks_obtained</pre><label>CSV text<textarea v-model="csv" maxlength="32768" rows="5" :disabled="busy" style="width:100%" @input="result=null;error=''"/></label><button class="btn btn-soft" type="button" :disabled="busy||!csv.trim()" @click="compare">{{busy?'Comparing…':'Compare against official records'}}</button><button class="btn btn-soft" type="button" :disabled="busy" @click="reset">Clear</button><p v-if="error" role="alert">{{error}}</p><div v-if="result" aria-live="polite"><p>{{result.note}}</p><div tabindex="0" aria-label="Grade comparison results" style="max-height:360px;overflow:auto"><table class="data-table"><thead><tr><th scope="col">Enrollment</th><th scope="col">Component</th><th scope="col">Official</th><th scope="col">External</th><th scope="col">Status</th></tr></thead><tbody><tr v-for="r in result.rows" :key="`${r.enrollment_id}-${r.component_id}`"><td>{{r.enrollment_id}}</td><td>{{r.component_id}}</td><td>{{r.official_mark??'Missing'}}</td><td>{{r.compared_mark}}</td><td>{{r.status}}<p v-if="r.flags.length">{{r.flags.join(', ')}}</p></td></tr></tbody></table></div></div></details></template>
