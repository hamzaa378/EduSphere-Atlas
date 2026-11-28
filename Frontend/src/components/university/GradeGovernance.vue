<script setup>
import {ref,onMounted,onUnmounted,watch} from 'vue'
import {university as u} from '../../services/university.js'
import {getAuthEpoch} from '../../services/http.js'
import AcademicCertification from './AcademicCertification.vue'
const props=defineProps({terms:{type:Array,default:()=>[]}})
const enabled=ref(false), checked=ref(false), term=ref(''), enrollment=ref(''), lock=ref(null), publication=ref(null), lockReason=ref(''), pubReason=ref(''), busy=ref(false), error=ref(''), notice=ref('')
let generation=0
watch([term,enrollment],()=>{generation++;lock.value=null;publication.value=null;lockReason.value='';pubReason.value='';error.value='';notice.value=''},{flush:'sync'})
onUnmounted(()=>generation++)
async function run(fn){if(busy.value)return;busy.value=true;error.value='';notice.value='';const g=++generation,epoch=getAuthEpoch();const current=()=>generation===g&&epoch===getAuthEpoch();try{await fn(current)}catch(e){if(current())error.value=e?.message||'Request failed.'}finally{busy.value=false}}
onMounted(()=>run(async current=>{const r=await u.gradeGovernanceCapability();if(current()){enabled.value=r.enabled;checked.value=true}}))
function loadLock(){return run(async current=>{lock.value=null;const r=await u.gradeLock(term.value);if(current())lock.value=r})}
function loadPublication(){return run(async current=>{publication.value=null;const r=await u.gradePublication(enrollment.value);if(current())publication.value=r})}
function change(){const old=lock.value;if(!old||!window.confirm('Change the semester grade lock? Locked semesters reject grade-related writes.'))return;const state=old.lock_state==='LOCKED'?'UNLOCKED':'LOCKED';return run(async current=>{lock.value=null;const r=await u.changeGradeLock(old.semester_id,{expected_revision:old.revision,confirm:true,lock_state:state,reason:lockReason.value});if(current()){lock.value=r;lockReason.value='';notice.value='Semester grade lock updated.'}})}
function approve(){const old=publication.value;if(!old?.eligible||!window.confirm('Approve and publish this calculated grade? This changes the official enrollment grade.'))return;return run(async current=>{publication.value=null;const r=await u.approveGradePublication(old.enrollment_id,{confirm:true,expected_percent:old.calculated_percent,expected_grade:old.proposed_grade,reason:pubReason.value});if(current()){publication.value=r;pubReason.value='';notice.value='Grade approval and initial publication recorded.'}})}
</script>
<template>
<section class="governance">
<h2>Registrar grade governance</h2>
<p v-if="!checked&&!error" role="status">Checking governance capability…</p>
<p v-if="checked&&!enabled">Migration 33 is required. This Stage 32 installation has no active grade-governance guards.</p>
<p v-if="error" role="alert">{{error}}</p><p v-if="notice" role="status">{{notice}}</p>
<template v-if="enabled">
<div class="panel"><h3>Semester grade locking</h3><p>Lock only after all offerings are closed and active enrollment grades are published. Marks, final grades, roster and grading scheme changes are rejected until an administrator records an unlock.</p>
<label>Semester <select v-model="term" :disabled="busy"><option value="">Select semester</option><option v-for="t in props.terms" :key="t.semester_id" :value="t.semester_id">{{t.semester_name}} · {{t.academic_year}}</option></select></label>
<button type="button" :disabled="busy||!term" @click="loadLock">Load lock state</button>
<template v-if="lock"><p><strong>{{lock.lock_state}}</strong> · Revision {{lock.revision}} · Open offerings: {{lock.open_offerings}} · Unpublished active enrollments: {{lock.unpublished_enrollments}} · Pending waitlists: {{lock.pending_waitlists}}</p><p v-if="lock.reason">Previous reason: {{lock.reason}} · {{lock.changed_at}}</p><label>Reason <textarea v-model="lockReason" maxlength="200" :disabled="busy" rows="2" /></label><button type="button" :disabled="busy||lockReason.trim().length<10||(lock.lock_state==='UNLOCKED'&&(lock.open_offerings>0||lock.unpublished_enrollments>0||lock.pending_waitlists>0))" @click="change">{{lock.lock_state==='LOCKED'?'Unlock semester':'Lock semester grades'}}</button></template></div>
<div class="panel"><h3>Initial grade publication approval</h3><p>Use the enrollment ID from an authorized course roster or gradebook. Review the calculated result before approving. Existing grades use the established mark-correction workflow.</p><label>Enrollment ID <input v-model="enrollment" type="number" min="1" step="1" :disabled="busy" /></label><button type="button" :disabled="busy||!enrollment" @click="loadPublication">Review grade</button>
<template v-if="publication"><p>{{publication.course_code}} · Student #{{publication.student_id}} · Enrollment #{{publication.enrollment_id}}</p><p>Calculated percentage: {{publication.calculated_percent}} · Proposed grade: {{publication.proposed_grade??'Unavailable'}} · Published grade: {{publication.published_grade??'Not published'}}</p><p v-if="publication.initial_approval">Recorded initial approval: {{publication.initial_approval}} · {{publication.approved_at}}</p><ul v-if="publication.flags.length"><li v-for="flag in publication.flags" :key="flag">{{flag.replaceAll('_',' ')}}</li></ul><template v-if="publication.eligible"><label>Approval reason <textarea v-model="pubReason" maxlength="200" rows="2" :disabled="busy" /></label><button type="button" :disabled="busy||pubReason.trim().length<10" @click="approve">Approve and publish</button></template></template></div>
<AcademicCertification :admin="true" :show-cohort="true" />
</template><p v-if="busy" role="status">Working with academic server…</p>
</section>
</template>
<style scoped>.governance{display:grid;gap:1rem}.panel{border:1px solid var(--border,#cbd5e1);border-radius:.75rem;padding:1rem;display:grid;gap:.6rem}.panel label{display:grid;gap:.3rem;max-width:32rem}.panel button{justify-self:start}.panel input,.panel select,.panel textarea{max-width:100%}[role=alert]{color:var(--danger,#b91c1c)}</style>
