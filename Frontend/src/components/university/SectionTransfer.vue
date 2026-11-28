<script setup>
import { computed, ref, watch, onUnmounted } from 'vue'
import { university as u } from '../../services/university.js'
import { getAuthEpoch } from '../../services/http.js'
const props=defineProps({offerings:{type:Array,default:()=>[]}})
const student=ref(''),source=ref(''),destination=ref(''),reason=ref(''),result=ref(null),error=ref(''),busy=ref(false),confirmed=ref(false),message=ref('')
const selected=computed(()=>props.offerings.find(o=>String(o.offering_id)===String(source.value)))
const targets=computed(()=>props.offerings.filter(o=>selected.value&&o.offering_status==='OPEN'&&String(o.offering_id)!==String(source.value)&&String(o.course_id)===String(selected.value.course_id)&&String(o.semester_id)===String(selected.value.semester_id)))
const goodId=n=>/^[1-9][0-9]{0,9}$/.test(String(n))&&Number(n)<=2147483647
const valid=computed(()=>goodId(student.value)&&goodId(source.value)&&goodId(destination.value)&&reason.value.trim().length>=10)
let generation=0
watch(source,()=>{destination.value=''},{flush:'sync'})
watch([student,source,destination,reason],()=>{generation++;result.value=null;confirmed.value=false;error.value='';message.value='';busy.value=false},{flush:'sync'})
onUnmounted(()=>{generation++})
const label=o=>`${o.course_code} · ${o.section_code} · offering ${o.offering_id}`
async function run(commit=false){
 if(busy.value||!valid.value||(commit&&(!result.value?.preview_token||!confirmed.value)))return
 const epoch=getAuthEpoch(),token=++generation,payload={student_id:Number(student.value),source_offering_id:Number(source.value),destination_offering_id:Number(destination.value),reason:reason.value.trim()}
 if(commit)Object.assign(payload,{confirm:true,preview_token:result.value.preview_token})
 const current=()=>epoch===getAuthEpoch()&&token===generation
 busy.value=true;error.value='';message.value='';result.value=null;confirmed.value=false
 try{const data=await u.sectionTransfer(payload,commit);if(current()){if(commit){message.value='Transfer committed. Reload the enrollment roster.'}else result.value=data}}
 catch(e){if(current())error.value=commit?'Transfer did not return a confirmed success. Reload both rosters before retrying. '+e.message:e.message}
 finally{if(current())busy.value=false}
}
</script>
<template>
 <section class="transfer" :aria-busy="busy">
  <h2>Early section transfer</h2><p>Administrator-only. Same course and semester, before the term begins, and no source grading scheme, class sessions or learning modules. Existing destination history, registration holds, waitlists and timetable conflicts block the transfer. Source enrollment history is retained, not deleted.</p>
  <p>Write access is disabled by default until native transaction testing. This screen does not transfer grades or academic work.</p>
  <label>Student ID<input v-model="student" inputmode="numeric" :disabled="busy" /></label>
  <label>Source offering<select v-model="source" :disabled="busy"><option value="">Choose open source offering</option><option v-for="o in offerings.filter(o=>o.offering_status==='OPEN')" :key="o.offering_id" :value="String(o.offering_id)">{{label(o)}}</option></select></label>
  <label>Destination offering<select v-model="destination" :disabled="busy"><option value="">Choose another section</option><option v-for="o in targets" :key="o.offering_id" :value="String(o.offering_id)">{{label(o)}}</option></select></label>
  <label>Reason (10–160 characters)<textarea v-model="reason" maxlength="160" rows="2" :disabled="busy" /></label>
  <button class="btn btn-primary" :disabled="busy||!valid" @click="run(false)">Preview transfer</button>
  <p v-if="error" role="alert">{{error}}</p><p v-if="message" role="status">{{message}}</p>
  <div v-if="result" class="report" role="status"><h3>{{result.can_commit?'Eligible in preview':'Transfer blocked'}}</h3><p>Destination occupancy: {{result.destination_occupied}} / {{result.destination_capacity}}</p><p v-for="b in result.blockers" :key="b">{{b.replaceAll('_',' ').toLowerCase()}}</p><p v-if="!result.write_enabled">Preview only: writes are disabled.</p><template v-if="result.preview_token"><label class="check"><input type="checkbox" v-model="confirmed" />Confirm source withdrawal and new section enrollment</label><button class="btn btn-primary" :disabled="busy||!confirmed" @click="run(true)">Commit transfer</button></template></div>
 </section>
</template>
<style scoped>
.transfer,.report{display:grid;gap:.7rem;min-width:0}.transfer label{display:grid;gap:.35rem;max-width:100%}.transfer input,.transfer select,.transfer textarea{max-width:100%;min-width:0;padding:.55rem;border:1px solid #8795a5;border-radius:7px;background:transparent;color:inherit;font:inherit}.transfer .check{display:flex;align-items:center;gap:.6rem}.report{padding:.8rem;border:1px solid #8795a5;border-radius:8px}.transfer :focus-visible{outline:3px solid #0ea5e9;outline-offset:2px}.transfer select option{background:#fff;color:#172033}
</style>
