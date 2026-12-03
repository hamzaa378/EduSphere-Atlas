<script setup>
import { computed, reactive, ref, watch } from 'vue'
import { api } from '../services/api.js'
import { auth } from '../stores/auth.js'
import { getAuthEpoch } from '../services/http.js'
import { makeAssessmentDraft } from '../utils/phase32Academic.js'

const props = defineProps({ offeringId: { type: [String, Number], required: true } })
const emit = defineEmits(['message'])
const drafts = ref([]), selectedId = ref(null), selectedVersion = ref(null)
const busy = ref(false), error = ref(''), message = ref('')
const bankRows=ref([]), bankSearch=ref(''), bankBusy=ref(false), bankError=ref(''), pickerIndex=ref(null)
const form = reactive({ title:'Weekly assessment', mode:'PRACTICE', instructions:'', sections:[] })
let requestEpoch = 0
const blank = () => ({name:'Section 1',question_ids:'',draw_count:1,marks_each:'1.00'})
function reset() {
  selectedId.value = null
  selectedVersion.value = null
  form.title='Weekly assessment'
  form.mode='PRACTICE'
  form.instructions=''
  form.sections.splice(0, form.sections.length, blank())
  error.value=''; message.value='';pickerIndex.value=null;bankError.value=''
}
reset()
const validOffering = computed(() => /^\d+$/.test(String(props.offeringId || '')) && Number(props.offeringId)>0)
const preview = computed(() => {
  try {return {value:makeAssessmentDraft(form),error:''}}
  catch(e){return {value:null,error:e?.message||'Invalid assessment configuration.'}}
})
const canSave = computed(()=>validOffering.value && !busy.value && !!preview.value.value)
const visibleBank = computed(() => {
  const q=bankSearch.value.toLowerCase().trim()
  return bankRows.value.filter(r=>!q || String(r.question_id).includes(q) || String(r.question_text||'').toLowerCase().includes(q) || String(r.topic_tag||'').toLowerCase().includes(q)).slice(0,40)
})
async function openBankPicker(i){
  pickerIndex.value=pickerIndex.value===i?null:i
  if(pickerIndex.value===null || bankRows.value.length || bankBusy.value)return
  const epoch=requestEpoch, account=getAuthEpoch()
  bankBusy.value=true;bankError.value=''
  try {
    // Uses the already instructor-authorized question bank endpoint.
    // Never request option keys or confidential compiler test cases.
    const data=await api.quizzes.questions()
    const rows=Array.isArray(data)?data:Array.isArray(data?.results)?data.results:Array.isArray(data?.items)?data.items:[]
    if(epoch!==requestEpoch||account!==getAuthEpoch())return
    bankRows.value=rows.slice(0,2000).map(q=>({question_id:q.question_id,question_text:q.question_text,question_type:q.question_type,topic_tag:q.topic_tag}))
  }catch(e){if(epoch===requestEpoch&&account===getAuthEpoch())bankError.value=e?.message||'Could not load your authorized question bank.'}
  finally{if(epoch===requestEpoch&&account===getAuthEpoch())bankBusy.value=false}
}
function addQuestionId(section,id){
  const str=String(id)
  const used=form.sections.some(s=>String(s.question_ids).split(',').map(x=>x.trim()).includes(str))
  if(used){bankError.value=`Question #${str} is already in this assessment.`;return}
  section.question_ids=String(section.question_ids).trim()?`${section.question_ids.trim()}, ${str}`:str
  bankError.value=''
}

function addSection(){
  if(form.sections.length>=12)return
  form.sections.push({...blank(),name:`Section ${form.sections.length+1}`})
}
function removeSection(index){if(form.sections.length>1)form.sections.splice(index,1)}
async function refresh(){
  if(!validOffering.value)return
  const epoch=++requestEpoch, account=getAuthEpoch(), oid=String(props.offeringId)
  busy.value=true;error.value=''
  try {
    const data=await api.academicSuite.drafts(oid)
    if(epoch===requestEpoch && account===getAuthEpoch() && oid===String(props.offeringId))drafts.value=Array.isArray(data?.drafts)?data.drafts:[]
  }catch(e){if(epoch===requestEpoch)error.value=e?.message||'Could not load drafts.'}
  finally{if(epoch===requestEpoch)busy.value=false}
}
async function loadDraft(id){
  const epoch=++requestEpoch, account=getAuthEpoch(), oid=String(props.offeringId)
  busy.value=true;error.value='';message.value=''
  try {
    const data=await api.academicSuite.draft(id)
    if(epoch!==requestEpoch || oid!==String(props.offeringId))return
    const d=data?.configuration
    if(!d || !Array.isArray(d.sections))throw Error('The selected draft has an invalid structure.')
    const draft=makeAssessmentDraft(d).payload
    selectedId.value=Number(data.draft_id)
    selectedVersion.value=Number(data.version)
    form.title=draft.title; form.mode=draft.mode; form.instructions=draft.instructions
    form.sections.splice(0,form.sections.length,...draft.sections.map(s=>({...s,question_ids:s.question_ids.join(', ')})))
    message.value=`Editing draft #${data.draft_id} (version ${data.version}).` 
  }catch(e){if(epoch===requestEpoch)error.value=e?.message||'Unable to open draft.'}
  finally{if(epoch===requestEpoch)busy.value=false}
}
function forkDraft(){
  if(busy.value||!selectedId.value||!window.confirm('Create an independent practice draft from this plan? The original will not change.'))return
  selectedId.value=null;selectedVersion.value=null;form.mode='PRACTICE';form.title=form.title.slice(0,155)+' copy';message.value='Independent practice draft. Review question selection before saving.'
}
async function save(){
  if(!canSave.value)return
  const epoch=requestEpoch, account=getAuthEpoch(), oid=String(props.offeringId), validated=preview.value.value
  if(!validated)return
  busy.value=true;error.value='';message.value=''
  try {
    let result
    if(selectedId.value) result=await api.academicSuite.updateDraft(selectedId.value,selectedVersion.value,validated.payload)
    else result=await api.academicSuite.saveDraft(oid,validated.payload)
    if(epoch!==requestEpoch||account!==getAuthEpoch()||oid!==String(props.offeringId))return
    selectedId.value=Number(result.draft_id)
    selectedVersion.value=selectedVersion.value ? Number(result.version||selectedVersion.value+1) : 1
    message.value=`Draft #${result.draft_id} saved. ${validated.selected_count} questions selected; ${validated.planned_total_marks} planned marks. No official exam was published.`
    emit('message',message.value)
    const data=await api.academicSuite.drafts(oid)
    if(epoch===requestEpoch&&account===getAuthEpoch()&&oid===String(props.offeringId))drafts.value=Array.isArray(data?.drafts)?data.drafts:[]
  }catch(e){if(epoch===requestEpoch&&account===getAuthEpoch())error.value=e?.message||'Draft could not be saved. Reload before retrying if another session changed it.'}
  finally{if(epoch===requestEpoch&&account===getAuthEpoch())busy.value=false}
}
watch(()=>[props.offeringId,auth.state.user],()=>{++requestEpoch;drafts.value=[];bankRows.value=[];bankBusy.value=false;busy.value=false;reset();if(validOffering.value&&auth.state.user?.role==='INSTRUCTOR')void refresh()},{immediate:true,flush:'sync'})
</script>
<template>
<section class="card" style="padding:20px;margin-bottom:18px" aria-labelledby="a32-draft-head">
  <h2 id="a32-draft-head">Assessment Builder 2.0 — multi-section authoring</h2>
  <p>Prepare up to 12 sections with instructor-selected question pools. All configurations remain private drafts; official randomized exams are not published by this tool.</p>
  <div v-if="error" class="notice notice-error" role="alert">{{error}}</div>
  <div v-if="message" class="notice notice-info" role="status">{{message}}</div>
  <div class="form-grid form-grid-3">
    <div class="field"><label for="a32-title">Title</label><input id="a32-title" v-model="form.title" maxlength="160" class="input"/></div>
    <div class="field"><label for="a32-mode">Assessment purpose</label><select id="a32-mode" v-model="form.mode" class="select"><option value="PRACTICE">Practice plan</option><option value="OFFICIAL">Official proposal (not executable)</option></select></div>
    <div class="field"><label for="a32-instructions">Instructions</label><textarea id="a32-instructions" v-model="form.instructions" class="input" rows="2" maxlength="3000"/></div>
  </div>
  <div v-for="(section,i) in form.sections" :key="i" class="card" style="padding:14px;margin-bottom:12px">
    <div style="display:flex;gap:12px;justify-content:space-between;align-items:center;flex-wrap:wrap"><h3 style="margin:0">Section {{i+1}}</h3><button v-if="form.sections.length>1" type="button" class="btn btn-soft btn-sm" :disabled="busy" @click="removeSection(i)">Remove section</button></div>
    <div class="form-grid form-grid-3">
      <div class="field"><label :for="`a32-name-${i}`">Section name</label><input :id="`a32-name-${i}`" v-model="section.name" class="input" maxlength="100"/></div>
      <div class="field"><label :for="`a32-ids-${i}`">Bank question IDs</label><textarea :id="`a32-ids-${i}`" v-model="section.question_ids" class="input" rows="2" placeholder="10, 12, 15"/></div>
      <div class="field"><label :for="`a32-draw-${i}`">Number to draw</label><input :id="`a32-draw-${i}`" v-model="section.draw_count" class="input" type="number" min="1" max="500"/></div>
      <div class="field"><label :for="`a32-marks-${i}`">Marks per question</label><input :id="`a32-marks-${i}`" v-model="section.marks_each" class="input" type="number" min="0.01" max="1000" step="0.01"/></div>
    </div>
    <button class="btn btn-soft btn-sm" type="button" :disabled="busy" @click="openBankPicker(i)">{{pickerIndex===i?'Close bank browser':'Browse authorized question bank'}}</button>
    <div v-if="pickerIndex===i" class="card" style="padding:12px;margin-top:10px">
      <p class="help">Read-only question titles are loaded from your authorized instructor bank. No answers or hidden test cases are loaded.</p>
      <div v-if="bankError" class="notice notice-warning" role="alert">{{bankError}}</div>
      <p v-if="bankBusy" role="status">Loading accessible questions…</p>
      <div class="field"><label :for="`a32-bank-search-${i}`">Search question ID, text or topic</label><input :id="`a32-bank-search-${i}`" v-model="bankSearch" class="input" placeholder="Filter bank questions"/></div>
      <div style="max-height:260px;overflow:auto">
        <div v-for="q in visibleBank" :key="q.question_id" style="display:flex;align-items:center;gap:10px;justify-content:space-between;border-bottom:1px solid var(--border,#ddd);padding:6px 0">
          <span style="min-width:0;overflow-wrap:anywhere"><strong>#{{q.question_id}}</strong> · {{q.question_type}} · {{String(q.question_text||'').slice(0,120)}}</span>
          <button class="btn btn-secondary btn-sm" type="button" @click="addQuestionId(section,q.question_id)">Add</button>
        </div>
      </div>
      <p class="help">Showing up to 40 matching bank questions; type to narrow the results.</p>
    </div>
  </div>
  <button type="button" class="btn btn-secondary" :disabled="busy||form.sections.length>=12" @click="addSection">Add section ({{form.sections.length}}/12)</button>
  <div v-if="preview.error" class="notice notice-warning" role="status" style="margin-top:12px">{{preview.error}}</div>
  <div v-else class="notice notice-info" style="margin-top:12px"><strong>{{preview.value.selected_count}} selected</strong> from {{preview.value.attached_count}} distinct questions · <strong>{{preview.value.planned_total_marks}} planned marks</strong> · {{form.sections.length}} sections</div>
  <div style="display:flex;gap:10px;flex-wrap:wrap;margin-top:12px">
    <button type="button" class="btn btn-primary" :disabled="!canSave" @click="save">{{selectedId ? `Save draft #${selectedId} (version ${selectedVersion})` : 'Create private draft'}}</button>
    <button type="button" class="btn btn-secondary" :disabled="busy" @click="reset">New draft</button><button v-if="selectedId" type="button" class="btn btn-soft" :disabled="busy" @click="forkDraft">Fork as independent practice draft</button>
    <button type="button" class="btn btn-soft" :disabled="busy||!validOffering" @click="refresh">Reload my drafts</button>
    <RouterLink class="btn btn-soft" to="/question-bank">Open question bank</RouterLink>
  </div>
  <div v-if="drafts.length" style="margin-top:12px"><h3>My saved drafts</h3><ul><li v-for="d in drafts" :key="d.draft_id"><button type="button" class="btn btn-soft btn-sm" :disabled="busy" @click="loadDraft(d.draft_id)">Edit #{{d.draft_id}} · {{d.title}} · v{{d.row_version}}</button></li></ul></div>
</section>
</template>
