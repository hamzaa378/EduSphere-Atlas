<script setup>
import {ref,watch,onBeforeUnmount} from 'vue'
import {api} from '../../services/api.js'
import {getAuthEpoch} from '../../services/http.js'
const props=defineProps({semester:String,candidate:String,day:String,start:String,end:String,validProposal:Boolean})
const report=ref(null),error=ref(''),busy=ref(false)
let generation=0
function clear(){generation++;report.value=null;error.value='';busy.value=false}
watch(()=>[props.semester,props.candidate,props.day,props.start,props.end],clear,{flush:'sync'})
onBeforeUnmount(clear)
async function load(proposed){
 if(busy.value||!props.semester||(proposed&&!props.validProposal))return
 report.value=null;error.value='';busy.value=true
 const g=++generation,epoch=getAuthEpoch(),current=()=>g===generation&&epoch===getAuthEpoch()
 const proposal=proposed?{offering_id:Number(props.candidate),slot_day:props.day,start_time:props.start,end_time:props.end}:null
 try{const r=await api.adminManagement.studentClashPreview(props.semester,proposal);if(current())report.value=r}catch(e){if(current())error.value=e?.message||'Student timetable preview unavailable.'}finally{if(current())busy.value=false}
}
</script>
<template>
<section class="clashes"><h3>Shared-student timetable conflicts</h3><p>Check actual enrolled students in open and planned offerings. Counts are aggregate; student identities are never returned. This is a separate, read-only check from instructor and section clashes.</p><div class="buttons"><button class="btn btn-soft" :disabled="busy||!semester" @click="load(false)">Check stored student conflicts</button><button class="btn btn-soft" :disabled="busy||!validProposal" @click="load(true)">Compare proposed slot</button></div><p v-if="busy" role="status">Checking semester enrollment snapshot…</p><p v-if="error" role="alert">{{error}}</p><div v-if="report"><p>{{report.offering_count}} offerings · {{report.enrolled_student_count}} distinct enrolled students · {{report.enrollment_count}} enrollment records</p><div v-for="[label,r] in [['Stored timetable',report.current],['Proposed timetable',report.proposed]].filter(x=>x[1])" :key="label" class="result"><h4>{{label}}</h4><p>{{r.conflicting_pair_count}} conflicting offering pairs · {{r.distinct_affected_students}} distinct students affected · {{r.students_with_unknown_slots}} students with unknown slots</p><p v-if="!r.conflicting_pair_count">No overlaps detected among known slots; incomplete slots remain unresolved.</p><details v-if="r.conflicting_pairs.length"><summary>Conflicting offering pairs</summary><div class="table-wrap"><table><thead><tr><th>First offering</th><th>Second offering</th><th>Shared students</th></tr></thead><tbody><tr v-for="p in r.conflicting_pairs" :key="`${p.first_offering_id}-${p.second_offering_id}`"><td>{{p.first_course_code}} {{p.first_section}} (#{{p.first_offering_id}})</td><td>{{p.second_course_code}} {{p.second_section}} (#{{p.second_offering_id}})</td><td>{{p.affected_students}}</td></tr></tbody></table></div></details><details v-if="r.unknown_slot_offerings.length"><summary>{{r.unknown_slot_offerings.length}} offerings with unresolved slots</summary><p v-for="o in r.unknown_slot_offerings" :key="o.offering_id">{{o.course_code}} {{o.section_code}} (#{{o.offering_id}}) · {{o.enrolled_students}} enrolled</p></details></div><p>{{report.limitations}}</p></div></section>
</template>
<style scoped>
.clashes{border:1px solid var(--border,#cbd5df);border-radius:.7rem;padding:1rem;margin:1rem 0}.buttons{display:flex;flex-wrap:wrap;gap:.5rem}.result{border-top:1px solid var(--border,#cbd5df);margin-top:.8rem;padding-top:.5rem}.table-wrap{overflow:auto}table{width:100%;border-collapse:collapse}th,td{text-align:left;padding:.5rem;border-bottom:1px solid var(--border,#cbd5df)}
</style>
