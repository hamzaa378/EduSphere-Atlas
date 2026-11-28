<script setup>
import {ref,computed,onBeforeUnmount,onMounted,watch} from 'vue'
import ResearchAttachment from './ResearchAttachment.vue'
import {university as u} from '../../services/university.js'
import {getAuthEpoch} from '../../services/http.js'
import {evidenceActions,evidenceBytes as bytes} from '../../utils/phase67Persistence.js'
const props=defineProps({project:Object,milestones:Array,role:String})
const emit=defineEmits(['changed'])
const attachmentEnabled=ref(false)
onMounted(async()=>{const epoch=getAuthEpoch();try{const d=await u.finalCapability();if(epoch===getAuthEpoch())attachmentEnabled.value=d.enabled===true}catch{/* Existing evidence remains usable. */}})
const selected=ref(''),report=ref(null),body=ref(''),feedback=ref(''),busy=ref(false),error=ref('')
let generation=0
const latest=computed(()=>report.value?.items.at(-1))
const actions=computed(()=>evidenceActions(report.value,props.role))
const canSubmit=computed(()=>actions.value.submit)
const canReview=computed(()=>actions.value.review)
async function operation(action=null){
 if(busy.value||!selected.value)return
 const token=++generation,epoch=getAuthEpoch(),s=props.project.student_id,t=props.project.semester_id,n=Number(selected.value),current=report.value
 const ok=()=>token===generation&&epoch===getAuthEpoch()
 busy.value=true;error.value=''
 try{
  if(action==='submit'){await u.submitEvidence(s,t,n,{expected_revision:current.project_revision,confirm:true,body:body.value});if(ok())body.value=''}
  else if(action){await u.reviewEvidence(s,t,n,{expected_revision:current.project_revision,confirm:true,version_no:latest.value.version_no,status:action,feedback:feedback.value});if(ok())feedback.value=''}
  if(!ok())return
  if(action){emit('changed');return}
  report.value=await u.evidence(s,t,n).then(d=>ok()?d:null)
 }catch(e){if(ok()){report.value=null;error.value=e.message||'Evidence request failed. Reload before retrying.'}}
 finally{if(ok())busy.value=false}
}
async function exportPortfolio(){
 if(busy.value||!window.confirm('Save private research evidence to this device? The file is not encrypted.'))return
 const token=++generation,epoch=getAuthEpoch(),s=props.project.student_id,t=props.project.semester_id
 busy.value=true;error.value=''
 const ok=()=>token===generation&&epoch===getAuthEpoch()
 try{const blob=await u.evidencePortfolio(s,t);if(!ok())return
 const url=URL.createObjectURL(blob);const a=document.createElement('a');a.href=url;a.download='research-evidence.json';document.body.appendChild(a);a.click();a.remove();setTimeout(()=>URL.revokeObjectURL(url),1000)
 }catch(e){if(ok())error.value=e.message||'Export failed.'}finally{if(ok())busy.value=false}
}
function select(){report.value=null;body.value='';feedback.value='';operation()}
function save(action){if(window.confirm(action==='submit'?'Submit an immutable evidence version?':'Record this evidence review?'))operation(action)}
watch(()=>props.project.revision,(r)=>{if(report.value&&r!==report.value.project_revision){++generation;busy.value=false;report.value=null;body.value='';feedback.value=''}})
onBeforeUnmount(()=>{++generation})
</script>
<template><section class="evidence-panel"><h4>Research milestone evidence</h4><p>Versioned text evidence and feedback. Evidence acknowledgement is separate from milestone acceptance. Do not include credentials or sensitive personal data.</p>
<button class="btn btn-soft" :disabled="busy" @click="exportPortfolio">Download complete evidence history (JSON)</button>
<label>Milestone<select v-model="selected" :disabled="busy" @change="select"><option value="">Select milestone</option><option v-for="m in milestones" :key="m.milestone_no" :value="m.milestone_no">{{m.milestone_no}}. {{m.title}}</option></select></label>
<button v-if="selected" class="btn btn-soft" :disabled="busy" @click="operation()">Refresh evidence</button><p v-if="busy" role="status">Loading or saving evidence…</p><p v-if="error" role="alert">{{error}}</p>
<template v-if="report"><p>{{report.items.length}} / {{report.max_versions}} versions</p><p v-if="!report.items.length">No evidence submitted.</p>
<article v-for="item in report.items" :key="item.version_no"><strong>Version {{item.version_no}} · {{item.status.replaceAll('_',' ')}}</strong><small>{{item.submitted_at}} (database time)</small><p class="evidence-text">{{item.body}}</p><template v-if="item.feedback"><strong>Review feedback</strong><p class="evidence-text">{{item.feedback}}</p><small>{{item.reviewed_at}} (database time)</small></template><ResearchAttachment v-if="attachmentEnabled" :key="`${selected}-${item.version_no}-${report.project_revision}`" :student="project.student_id" :semester="project.semester_id" :milestone="Number(selected)" :version="item.version_no" @changed="emit('changed')"/></article>
<div v-if="canSubmit"><label>Evidence text (up to 3,000 UTF-8 bytes)<textarea v-model="body" rows="5" maxlength="3000" :disabled="busy"/></label><small>{{bytes(body)}} / 3000 bytes</small><button class="btn btn-primary" :disabled="busy||!body.trim()||bytes(body)>3000" @click="save('submit')">Submit evidence</button></div>
<div v-if="canReview"><label>Evidence review feedback<textarea v-model="feedback" rows="3" maxlength="1000" :disabled="busy"/></label><button class="btn btn-soft" :disabled="busy||!feedback.trim()||bytes(feedback)>1000" @click="save('ACKNOWLEDGED')">Acknowledge evidence</button> <button class="btn btn-soft" :disabled="busy||!feedback.trim()||bytes(feedback)>1000" @click="save('REVISION_REQUIRED')">Request evidence revision</button></div></template></section></template>
<style scoped>.evidence-panel,article,label{display:grid;gap:.5rem}.evidence-panel,article{border:1px solid #8795a54f;border-radius:8px;padding:.8rem}.evidence-text{white-space:pre-wrap;overflow-wrap:anywhere}textarea,select{color:inherit;background:transparent;border:1px solid #8795a5;border-radius:6px;padding:.5rem;font:inherit;width:100%}select option{background:white;color:#172033}button{justify-self:start}</style>
