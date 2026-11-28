<script setup>
import { ref,computed,watch,onUnmounted } from 'vue'
import { university as u } from '../../services/university.js'
import { getAuthEpoch } from '../../services/http.js'
const props=defineProps({term:{type:[String,Number],required:true}})
const threshold=ref(75),report=ref(null),error=ref(''),busy=ref(false),filter=ref('ALL')
let version=0
function invalidate(){version++;report.value=null;error.value='';busy.value=false}
watch([threshold,()=>props.term],invalidate,{flush:'sync'});onUnmounted(()=>version++)
const rows=computed(()=> (report.value?.offerings||[]).filter(r=>filter.value==='ALL'||(filter.value==='BELOW'&&r.below_target>0)||(filter.value==='MISSING'&&r.missing_entries>0)||(filter.value==='UNKNOWN'&&r.no_records>0)))
async function load(){if(busy.value||!(threshold.value>0&&threshold.value<=100))return;const token=++version,epoch=getAuthEpoch(),current=()=>token===version&&epoch===getAuthEpoch();busy.value=true;error.value='';report.value=null;try{const d=await u.attendanceTriage(props.term,{threshold_percent:threshold.value});if(current())report.value=d}catch(e){if(current())error.value=e.message}finally{if(current())busy.value=false}}
</script>
<template>
 <section class="triage" :aria-busy="busy"><h2>Semester attendance intervention review</h2><p>Use this advisory triage to identify classes that need recording or attendance review. No student identities are returned and no sanction is created.</p><label>Proposed attendance threshold (%)<input v-model.number="threshold" type="number" min="1" max="100" step="1" :disabled="busy" /></label><button class="btn btn-primary" :disabled="busy||!(threshold>0&&threshold<=100)" @click="load">Run review</button><p v-if="error" role="alert">{{error}}</p>
 <template v-if="report"><p role="status">{{report.enrollment_count}} enrollment records reviewed · {{report.threshold_percent}}% target</p><label>Show<select v-model="filter"><option value="ALL">All classes with roster</option><option value="BELOW">Below target</option><option value="MISSING">Missing records</option><option value="UNKNOWN">Expected but no records</option></select></label><p v-if="!rows.length">No matching classes.</p><div v-else class="scroll"><table><caption>Attendance findings by class</caption><thead><tr><th scope="col">Course / section</th><th scope="col">Roster</th><th scope="col">Below target</th><th scope="col">Missing entries</th><th scope="col">No records</th><th scope="col">No expected sessions</th></tr></thead><tbody><tr v-for="r in rows" :key="r.offering_id"><th scope="row">{{r.course_code}} · {{r.section_code}} (#{{r.offering_id}})</th><td>{{r.roster}}</td><td>{{r.below_target}}</td><td>{{r.missing}} ({{r.missing_entries}} enrollments)</td><td>{{r.no_records}}</td><td>{{r.no_expected_sessions}}</td></tr></tbody></table></div><p>{{report.note}}</p></template></section>
</template>
<style scoped>
.triage{display:grid;gap:.75rem;min-width:0}.triage label{display:grid;gap:.4rem}.triage input,.triage select{padding:.55rem;color:inherit;border:1px solid #8795a5;border-radius:7px;background:transparent;max-width:100%;font:inherit}.triage select option{color:#172033;background:white}.scroll{overflow-x:auto}.triage table{width:100%;border-collapse:collapse;text-align:left}.triage th,.triage td{padding:.6rem;border-bottom:1px solid #8795a54f}.triage :focus-visible{outline:3px solid #0ea5e9;outline-offset:2px}
</style>
