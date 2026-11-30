<script setup>
import { computed, reactive, ref, watch, onUnmounted } from 'vue'
import { getAuthEpoch } from '../../services/http.js'
import SectionCard from '../SectionCard.vue'
import DataTable from '../DataTable.vue'
import StatusBadge from '../StatusBadge.vue'
import ConfirmDialog from '../ConfirmDialog.vue'
import { api } from '../../services/api.js'
import { toast } from '../../stores/toast.js'
import { displayLabel } from '../../utils/format.js'
const props=defineProps({components:{type:Array,default:()=>[]},roster:{type:Array,default:()=>[]},assignments:{type:Array,default:()=>[]}})
const emit=defineEmits(['refresh'])
const form=reactive({component_id:'',enrollment_id:'',marks_obtained:'',graded_submission_id:''})
const submissions=ref([]), loadingSubs=ref(false), pending=ref(false), publishBusy=ref(false)
const rosterSearch=ref('')
const pendingPreview=ref(null),markError=ref('')
const markSignature=computed(()=>JSON.stringify([form.component_id,form.enrollment_id,form.marks_obtained,form.graded_submission_id]))
const previewCurrent=computed(()=>pendingPreview.value?.signature===markSignature.value)
function previewMark(){
 markError.value='';pendingPreview.value=null
 const component=selectedComponent.value,student=selectedStudent.value
 if(!component||!student){markError.value='Select an assessment and student.';return}
 if(String(form.marks_obtained).trim()===''){markError.value='Enter a mark; an empty value is not zero.';return}
 const mark=Number(form.marks_obtained),maximum=Number(component.max_marks)
 if(!Number.isFinite(mark)||!Number.isFinite(maximum)||maximum<=0||mark<0||mark>maximum||Math.abs(Math.round(mark*100)-mark*100)>0.0000001){markError.value='Marks must be between 0 and the maximum, with at most two decimals.';return}
 if(isAssignment.value&&!form.graded_submission_id){markError.value='Select the exact submitted assignment version.';return}
 pendingPreview.value={signature:markSignature.value,student:student.student_name,assessment:component.component_name,mark,maximum}
}
watch(markSignature,()=>{markError.value=''})
const filteredRoster=computed(()=>props.roster.filter(row=>!rosterSearch.value.trim()||`${row.student_name||''} ${row.admission_no||''} ${row.batch||''}`.toLowerCase().includes(rosterSearch.value.trim().toLowerCase())).slice(0,500))
const confirm=reactive({open:false,row:null})
const selectedComponent=computed(()=>props.components.find(c=>String(c.component_id)===String(form.component_id)))
const selectedStudent=computed(()=>props.roster.find(s=>String(s.enrollment_id)===String(form.enrollment_id)))
const isAssignment=computed(()=>selectedComponent.value?.component_type==='ASSIGNMENT')
let submissionGeneration=0
async function loadSubmissions(){
 const ticket=++submissionGeneration,epoch=getAuthEpoch(),componentId=String(form.component_id),enrollmentId=String(form.enrollment_id),studentId=String(selectedStudent.value?.student_id??'')
 const current=()=>ticket===submissionGeneration&&epoch===getAuthEpoch()&&componentId===String(form.component_id)&&enrollmentId===String(form.enrollment_id)
 submissions.value=[];form.graded_submission_id='';loadingSubs.value=false;pendingPreview.value=null
 if(!isAssignment.value||!selectedStudent.value)return
 const assignment=props.assignments.find(a=>String(a.component_id)===componentId)
 if(!assignment)return
 loadingSubs.value=true
 try{
  const data=await api.assignments.review(assignment.assignment_id)
  if(!current())return
  const rows=Array.isArray(data)?data:(data?.results||data?.items||[])
  submissions.value=rows.filter(r=>String(r.enrollment_id??'')===enrollmentId||(studentId!==''&&String(r.student_id??'')===studentId))
 }catch(e){if(current())toast.error(e.message)}finally{if(current())loadingSubs.value=false}
}
watch(()=>[form.component_id,form.enrollment_id],loadSubmissions,{flush:'sync'})
onUnmounted(()=>{submissionGeneration++})
async function record(){if(!previewCurrent.value){markError.value='Review the entry before saving. Re-preview after changing any value.';return}
if(!window.confirm(`Record ${pendingPreview.value.mark} / ${pendingPreview.value.maximum} for ${pendingPreview.value.student} in ${pendingPreview.value.assessment}? This may update an existing mark.`))return
pending.value=true;try{const payload={component_id:Number(form.component_id),enrollment_id:Number(form.enrollment_id),marks_obtained:Number(form.marks_obtained)};if(isAssignment.value&&form.graded_submission_id)payload.graded_submission_id=Number(form.graded_submission_id);await api.academics.recordMark(payload);toast.success('Mark recorded.');form.marks_obtained='';pendingPreview.value=null;emit('refresh')}catch(e){toast.error(e.message)}finally{pending.value=false}}
function askPublish(row){confirm.open=true;confirm.row=row}
async function publish(){const row=confirm.row;confirm.open=false;publishBusy.value=true;try{await api.academics.publishGrade(row.enrollment_id);toast.success('Grade published.');emit('refresh')}catch(e){toast.error(e.message)}finally{publishBusy.value=false}}
</script>
<template>
  <SectionCard title="Record / update mark" subtitle="Select a named assessment and student. Assignment submission versions are resolved automatically.">
    <form class="form-grid form-grid-3" @submit.prevent="record">
      <div class="field"><label>Assessment</label><select v-model="form.component_id" class="select" required><option value="" disabled>Select assessment</option><option v-for="c in components" :key="c.component_id" :value="c.component_id">{{c.component_name}} · {{displayLabel(c.component_type)}} · max {{c.max_marks}}</option></select></div>
      <div class="field"><label>Student</label><select v-model="form.enrollment_id" class="select" required><option value="" disabled>Select student</option><option v-for="s in roster" :key="s.enrollment_id" :value="s.enrollment_id">{{s.student_name}} · {{s.admission_no}}</option></select></div>
      <div class="field"><label>Marks obtained</label><input v-model="form.marks_obtained" type="number" step="0.01" min="0" :max="selectedComponent?.max_marks||undefined" class="input" required /></div>
      <div v-if="isAssignment" class="field"><label>Assignment submission</label><select v-model="form.graded_submission_id" class="select" :disabled="loadingSubs" required><option value="" disabled>{{loadingSubs?'Loading submissions…':'Select submitted version'}}</option><option v-for="s in submissions" :key="s.submission_id" :value="s.submission_id">Version {{s.submission_version||'—'}} · {{s.submission_status||'SUBMITTED'}} · {{s.submitted_at?new Date(s.submitted_at).toLocaleString():''}}</option></select><span v-if="!loadingSubs&&!submissions.length&&selectedStudent" class="help">No submission found for this student/component.</span></div>
      <div class="field" style="align-self:end;display:flex;gap:8px;flex-wrap:wrap"><button class="btn btn-secondary" type="button" :disabled="pending||loadingSubs" @click="previewMark">Preview mark</button><button class="btn btn-primary" type="submit" :disabled="pending||loadingSubs||!previewCurrent">{{pending?'Saving…':'Confirm and record'}}</button></div>
      <p v-if="markError" class="notice notice-error full" role="alert">{{markError}}</p>
      <p v-if="previewCurrent" class="notice notice-info full" role="status">Preview: {{pendingPreview.student}} · {{pendingPreview.assessment}} · {{pendingPreview.mark}} / {{pendingPreview.maximum}}. Saving requires confirmation and may update an existing mark.</p>
    </form>
  </SectionCard>
  <SectionCard title="Class roster"><div class="p24-author-toolbar"><label>Find student<input v-model="rosterSearch" type="search" class="input" maxlength="100" placeholder="Name, admission number, batch" /></label><span class="help">{{filteredRoster.length}} of {{roster.length}} student records</span></div><p class="help">Marks and grade publishing remain individual, permission-checked actions. This filter does not change any record.</p><DataTable :rows="filteredRoster" :columns="[{key:'admission_no',label:'Admission no'},{key:'student_name',label:'Student'},{key:'batch',label:'Batch'},{key:'student_status',label:'Student status'},{key:'enrollment_date',label:'Enrolled on'},{key:'enrollment_status',label:'Enrollment'}]"><template #cell-student_status="{value}"><StatusBadge :value="value" /></template><template #cell-enrollment_status="{value}"><StatusBadge :value="value" /></template><template #actions="{row}"><button class="btn btn-success btn-sm" :disabled="publishBusy" @click="askPublish(row)">Publish grade</button></template></DataTable></SectionCard>
  <ConfirmDialog :open="confirm.open" title="Publish final grade?" :message="`Publish the final grade for ${confirm.row?.student_name||'this student'}? Oracle will require a complete 100% grading scheme and all weighted marks.`" confirm-label="Publish grade" :busy="publishBusy" @cancel="confirm.open=false" @confirm="publish" />
</template>
