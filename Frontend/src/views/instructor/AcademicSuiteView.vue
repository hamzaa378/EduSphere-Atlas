<script setup>
import { computed, onMounted, onBeforeUnmount, ref, watch } from 'vue'
import AppShell from '../../components/AppShell.vue'
import GradeComparison from '../../components/GradeComparison.vue'
import GradebookMatrix from '../../components/GradebookMatrix.vue'
import AcademicDraftComposer from '../../components/AcademicDraftComposer.vue'
import { gradebookRows,gradebookCSV } from '../../utils/phase32Academic.js'
import { filterGradeRows, missingCells } from '../../utils/phase51Gradebook.js'
import { getAuthEpoch } from '../../services/http.js'
import { api } from '../../services/api.js'
import { auth } from '../../stores/auth.js'

const isAdmin = computed(() => auth.state.user?.role === 'ADMIN')
const isInstructor = computed(() => auth.state.user?.role === 'INSTRUCTOR')
const offerings = ref([]), offeringId = ref(''), targetId = ref('')
const error = ref(''), message = ref(''), busy = ref(false), drafts = ref([]), gradebook = ref(null)
const missingPolicy = ref('exclude'), gradeFilter = ref(''), enrollmentFocus = ref(''), gradeDetail = ref(null)
const matrixOpen=ref(false)
const reconciliation=ref(null), reconciliationBusy=ref(false), reconciliationError=ref('')
let reconciliationGeneration=0
function resetReconciliation(){reconciliationGeneration++;reconciliation.value=null;reconciliationError.value='';reconciliationBusy.value=false}
watch(offeringId,resetReconciliation,{flush:'sync'})
watch(()=>auth.state.user,resetReconciliation,{flush:'sync'})
onBeforeUnmount(resetReconciliation)
async function loadReconciliation(after=null){
  if(reconciliationBusy.value||!validId(offeringId.value))return
  const generation=++reconciliationGeneration,epoch=getAuthEpoch(),offering=offeringId.value
  reconciliationBusy.value=true;reconciliationError.value=''
  try{const data=await api.academicSuite.reconciliation(offering,after)
    if(generation===reconciliationGeneration&&epoch===getAuthEpoch()&&offering===offeringId.value)reconciliation.value=data
  }catch(e){if(generation===reconciliationGeneration&&epoch===getAuthEpoch())reconciliationError.value=e?.message||'Unable to load reconciliation.'}
  finally{if(generation===reconciliationGeneration)reconciliationBusy.value=false}
}
const issueLabel=v=>String(v).toLowerCase().replaceAll('_',' ')
const gradeStatus=ref('ALL'), missingComponent=ref(''), gradeOrder=ref('ID')
const visibleGrades = computed(() => filterGradeRows(gradebookRows(gradebook.value,gradeFilter.value),gradeStatus.value,missingComponent.value,gradeOrder.value))
let gradeGeneration=0, gradeEpoch=-1
function clearGrade(){matrixOpen.value=false;gradeGeneration++;gradeEpoch=-1;gradebook.value=null;gradeDetail.value=null;enrollmentFocus.value='';gradeStatus.value='ALL';missingComponent.value='';markId.value='';proposed.value='';reason.value=''}
watch([offeringId,missingPolicy],clearGrade,{flush:'sync'})
watch(()=>auth.state.user,clearGrade,{flush:'sync'})
watch(enrollmentFocus,()=>{gradeDetail.value=null;markId.value='';proposed.value='';reason.value=''},{flush:'sync'})
onBeforeUnmount(clearGrade)
const markId = ref(''), proposed = ref(''), reason = ref('')
const approvalQueue = ref([]), decisionNotes = ref({}), approvalBusy = ref(false), approvalStatus=ref('PENDING'), approvalsLoaded=ref(false)
let approvalGeneration=0
function clearApprovals(){approvalGeneration++;approvalQueue.value=[];decisionNotes.value={};approvalsLoaded.value=false}
watch(approvalStatus,clearApprovals,{flush:'sync'})
watch(()=>auth.state.user,clearApprovals,{flush:'sync'})
onBeforeUnmount(clearApprovals)
const reuseSource = ref(''), reusePreview = ref(null), includeLearning = ref(true), includeAssessmentDrafts=ref(true), reusePreviewKey=ref('')

function showError(e){ error.value=e?.message || 'The request could not be completed.'; message.value='' }
async function run(task){
  if(busy.value)return
  const epoch=getAuthEpoch()
  busy.value=true;error.value='';message.value=''
  try { await task() } catch(e){if(epoch===getAuthEpoch())showError(e)} finally {busy.value=false}
}
const validId = v => /^\d+$/.test(String(v)) && Number(v)>0 && Number.isSafeInteger(Number(v))
const current = computed(() => offerings.value.find(x => String(x.offering_id)===String(offeringId.value)))
const destinationOfferings = computed(() => offerings.value.filter(x => String(x.offering_id)!==String(reuseSource.value)))
async function loadOfferings(){
  if(!isInstructor.value)return
  const result=await api.academics.instructorOfferings()
  offerings.value=Array.isArray(result)?result:Array.isArray(result?.results)?result.results:Array.isArray(result?.offerings)?result.offerings:[]
  if(!validId(offeringId.value) && offerings.value.length)offeringId.value=String(offerings.value[0].offering_id)
}
async function showGradebook(){await run(async()=>{
  if(!validId(offeringId.value))throw Error('Select a class.')
  clearGrade()
  const generation=gradeGeneration, epoch=getAuthEpoch()
  const result=await api.academicSuite.gradebook(offeringId.value,missingPolicy.value)
  if(generation!==gradeGeneration||epoch!==getAuthEpoch())return
  gradebook.value=result;gradeEpoch=epoch
  message.value='Private read-only grade scenario loaded. Nothing was published.'
})}
async function showGradeDetail(){await run(async()=>{
  if(!validId(enrollmentFocus.value))throw Error('Enter a valid enrollment ID to inspect.')
  gradeDetail.value=null
  const generation=gradeGeneration, epoch=getAuthEpoch(), focus=enrollmentFocus.value
  const result=await api.academicSuite.gradebook(offeringId.value,missingPolicy.value,focus)
  if(generation!==gradeGeneration||epoch!==getAuthEpoch()||focus!==enrollmentFocus.value)return
  if(!Array.isArray(result.students)||result.students.length!==1)throw Error('No authorized record for that enrollment in this class.')
  gradeDetail.value=result.students[0]
  message.value='Private student breakdown loaded. No official grade was changed.'
})}
function downloadGradebook(){
  if(!gradebook.value||gradeEpoch!==getAuthEpoch()||!visibleGrades.value.length||busy.value)return
  if(!window.confirm('Export private grade-preview records matching the filters? Store securely.'))return
  const csv=gradebookCSV({...gradebook.value,students:visibleGrades.value})
  const blob=new Blob([csv],{type:'text/csv;charset=utf-8'})
  const url=URL.createObjectURL(blob)
  const anchor=document.createElement('a')
  anchor.href=url
  anchor.download=`edusphere_private_grade_preview_${offeringId.value}.csv`
  document.body.appendChild(anchor)
  anchor.click();anchor.remove();setTimeout(()=>URL.revokeObjectURL(url),2000)
  message.value='Private gradebook preview exported. Store securely; this file contains authorized student IDs and calculated grades.'
}
function selectCorrectionMark(component){
  if(!component?.mark_id || String(component.component_type).toUpperCase()==='QUIZ')return
  markId.value=String(component.mark_id)
  proposed.value=''
  message.value=`Mark #${component.mark_id} selected. Enter a corrected value and reason below; approval is still required.`
}
async function proposeCorrection(){await run(async()=>{
  if(!validId(markId.value))throw Error('Enter a valid existing mark ID.')
  if(!window.confirm('Request an administrator-reviewed correction? No grade changes yet.'))return
  const data=await api.academicSuite.proposeCorrection(markId.value,proposed.value,reason.value)
  message.value=`Request #${data.request_id} queued. Existing official mark remains unchanged.`
})}
async function exportTeachingBlueprint(){await run(async()=>{
  if(!validId(reuseSource.value))throw Error('Select an assigned source course to export.')
  const outline=await api.academicSuite.teachingBlueprint(reuseSource.value)
  if(outline?.schema!=='edusphere-teaching-blueprint-v1'||!outline.draft_only)throw Error('Unexpected blueprint response.')
  const body=JSON.stringify(outline,null,2)
  const blob=new Blob([body],{type:'application/json;charset=utf-8'})
  const url=URL.createObjectURL(blob)
  const element=document.createElement('a')
  element.href=url;element.download=`edusphere_teaching_outline_${reuseSource.value}.json`
  document.body.appendChild(element);element.click();element.remove()
  setTimeout(()=>URL.revokeObjectURL(url),2000)
  message.value='Safe teaching outline exported. This is not an import or a live course copy.'
})}
async function previewReuse(){await run(async()=>{
  if(!validId(reuseSource.value) || !validId(targetId.value))throw Error('Choose valid source and target courses.')
  reusePreview.value=await api.academicSuite.reusePreview(targetId.value,reuseSource.value,includeLearning.value,includeAssessmentDrafts.value)
  reusePreviewKey.value=`${reuseSource.value}:${targetId.value}:${includeLearning.value}:${includeAssessmentDrafts.value}`
  message.value='Read-only reuse preview loaded.'
})}
async function applyReuse(){await run(async()=>{
  if(!reusePreview.value||reusePreviewKey.value!==`${reuseSource.value}:${targetId.value}:${includeLearning.value}:${includeAssessmentDrafts.value}`)throw Error('Source, destination or content options changed. Run the preview again.')
  if(!window.confirm('Copy grading component definitions, optional draft lessons and your private assessment plans into this empty course? No live assignments, official exams, answers, marks or student records will transfer.'))return
  const result=await api.academicSuite.reuseApply(targetId.value,reuseSource.value,includeLearning.value,includeAssessmentDrafts.value)
  message.value=`Created ${result.created_components} grading components and ${result.created_assessment_drafts||0} private assessment drafts. Review before publishing activities.`
  reusePreview.value=null
  reusePreviewKey.value=""
})}
async function loadApprovals(){await run(async()=>{
  clearApprovals()
  const g=approvalGeneration, epoch=getAuthEpoch(), status=approvalStatus.value
  const result=await api.academicSuite.amendmentQueue(status)
  if(g!==approvalGeneration||epoch!==getAuthEpoch())return
  if(!Array.isArray(result.requests))throw Error('Review queue unavailable.')
  approvalQueue.value=result.requests;approvalsLoaded.value=true
})}
async function decide(row,decision){
  if(approvalBusy.value||busy.value||!approvalsLoaded.value||approvalStatus.value!=='PENDING'||row.status!=='PENDING')return
  if(!window.confirm(`${decision} correction #${row.request_id}? This action is audited and cannot be undone from this screen.`))return
  approvalBusy.value=true;error.value='';message.value=''
  const epoch=getAuthEpoch(),g=approvalGeneration
  try{
    await api.academicSuite.decideCorrection(row.request_id,decision,decisionNotes.value[row.request_id]||'')
    if(epoch!==getAuthEpoch()||g!==approvalGeneration)return
    await loadApprovals()
    if(epoch===getAuthEpoch())message.value=`Request #${row.request_id}: ${decision.toLowerCase()}. Refresh if the queue is unavailable.`
  }catch(e){if(epoch===getAuthEpoch()&&g===approvalGeneration){clearApprovals();showError(e)}}finally{approvalBusy.value=false}
}
onMounted(()=>{if(isAdmin.value)loadApprovals();else run(loadOfferings)})
</script>
<template>
  <AppShell>
    <template #title>Academic workflows</template>
    <div class="page-heading"><div><div class="eyebrow">Academic completion · Phase 51</div><h1>Assessment and grade operations</h1><p>Plan assessments, model weights, reuse teaching definitions and request independently reviewed corrections.</p></div></div>
    <div v-if="error" class="notice notice-error" role="alert">{{error}}</div>
    <div v-if="message" class="notice notice-info" role="status">{{message}}</div>
    <div class="notice notice-warning">Official objective-question subset draws can now be enabled through Question Bank after a structural preflight and instructor review. This draft planner itself never publishes an exam or discloses hidden answers.</div>

    <template v-if="isInstructor">
      <section class="card" style="padding:20px;margin-bottom:18px">
        <h2>Choose a teaching class</h2>
        <div class="field"><label for="a31-offering">Assigned course</label><select id="a31-offering" class="select" v-model="offeringId" :disabled="busy" @change="reusePreview=null">
          <option value="">Choose a class</option><option v-for="offering in offerings" :key="offering.offering_id" :value="String(offering.offering_id)">{{offering.course_code}} · {{offering.section_code}} · {{offering.course_name}}</option>
        </select></div>
        <p class="help">{{current?.course_name || 'Only assigned courses appear here.'}}</p>
      </section>

      <p class="help">Existing question IDs must come from the authorized question bank. The multi-section draft composer does not publish an exam. For a equal-mark official choice-question subset, use the reviewed activation controls in Question Bank.</p>
      <AcademicDraftComposer :offering-id="offeringId" @message="message=$event"/>

      <section class="card" style="padding:20px;margin-bottom:18px">
        <h2>Advanced gradebook — private preview</h2>
        <details class="card" style="padding:12px;margin-bottom:12px">
          <summary>Official grade reconciliation (private)</summary>
          <p class="help">Compare official records with linked submissions and eligible quiz results. A discrepancy is not an automatic correction. Publication blockers are checked again on approval.</p>
          <button type="button" class="btn btn-soft" :disabled="reconciliationBusy||!offeringId" @click="loadReconciliation()">{{reconciliationBusy?'Loading…':'Load first reconciliation page'}}</button>
          <p v-if="reconciliationError" role="alert">{{reconciliationError}}</p>
          <div v-if="reconciliation" aria-live="polite">
            <p>{{reconciliation.students.length}} enrollments on this page · {{reconciliation.students.filter(x=>!x.ready).length}} blocked. {{reconciliation.note}}</p>
            <div tabindex="0" aria-label="Official reconciliation results" style="overflow:auto;max-height:480px">
              <table class="data-table"><thead><tr><th>Enrollment</th><th>Readiness</th><th>Published grade</th><th>Issues</th></tr></thead><tbody>
                <tr v-for="student in reconciliation.students" :key="student.enrollment_id"><td>{{student.enrollment_id}}</td><td>{{student.ready?'Ready':'Review required'}}</td><td>{{student.published_grade??'Not published'}}</td><td><p v-if="student.blockers.length">{{student.blockers.map(issueLabel).join('; ')}}</p><details v-if="student.discrepancies.length"><summary>Component evidence ({{student.discrepancies.length}})</summary><p v-for="component in student.discrepancies" :key="component.component_id">{{component.component_name}}: {{component.flags.map(issueLabel).join('; ')}}</p></details></td></tr>
              </tbody></table>
            </div>
            <button v-if="reconciliation.next_after" type="button" class="btn btn-soft" :disabled="reconciliationBusy" @click="loadReconciliation(reconciliation.next_after)">Next 50 enrollments</button>
          </div>
        </details>
        <GradeComparison v-if="offeringId" :offering="offeringId" />
        <p>View weighted grades without changing or releasing anything. The missing-score policy is explicit.</p>
        <div class="field"><label for="a31-missing">Unrecorded marks</label><select id="a31-missing" class="select" v-model="missingPolicy" :disabled="busy"><option value="exclude">Exclude and normalize recorded weights</option><option value="zero">Count missing as zero</option></select></div>
        <button type="button" class="btn btn-primary" :disabled="busy" @click="showGradebook">Load grade preview</button>
        <div v-if="gradebook" style="overflow:auto">
          <p>{{gradebook.students?.length || 0}} authorized enrollments · {{gradebook.component_count}} components. This preview is private and not a released grade.</p>
          <div v-if="gradebook.coverage" class="coverage-grid" aria-label="Recorded mark coverage">
            <div><small>Recorded marks</small><strong>{{gradebook.coverage.recorded_cells}}</strong></div>
            <div><small>Missing marks</small><strong>{{gradebook.coverage.missing_cells}}</strong></div>
            <div><small>Enrollments with gaps</small><strong>{{gradebook.coverage.enrollments_with_missing}}</strong></div>
          </div>
          <p class="help" v-if="gradebook.coverage">{{gradebook.coverage.note}}</p>
          <details v-if="gradebook.coverage?.components?.length" open><summary>Assessment component coverage</summary>
            <table class="data-table"><thead><tr><th>Component</th><th>Recorded</th><th>Missing</th><th>Action</th></tr></thead><tbody>
            <tr v-for="c in gradebook.coverage.components" :key="c.component_id"><td>{{c.component_name}} · {{c.component_type}}</td><td>{{c.recorded}}</td><td>{{c.missing}}</td><td><button class="btn btn-soft btn-sm" type="button" :disabled="!c.missing" @click="missingComponent=String(c.component_id);gradeStatus='ALL'">Find missing</button></td></tr>
            </tbody></table>
          </details>
          <div class="form-grid form-grid-3">
            <div class="field"><label for="a51-status">Mark coverage</label><select id="a51-status" class="select" v-model="gradeStatus"><option value="ALL">All enrollments</option><option value="MISSING">At least one missing mark</option><option value="RECORDED">All marks recorded</option><option value="NO_MARKS">No marks recorded</option></select></div>
            <div class="field"><label for="a51-component">Missing component</label><select id="a51-component" class="select" v-model="missingComponent"><option value="">Any component</option><option v-for="c in gradebook.coverage?.components || []" :key="c.component_id" :value="String(c.component_id)">{{c.component_name}}</option></select></div>
            <div class="field"><label for="a51-sort">Sort</label><select id="a51-sort" class="select" v-model="gradeOrder"><option value="ID">Enrollment ID</option><option value="MISSING">Most missing first</option></select></div>
            <div class="field"><label for="a32-grade-filter">Filter by student or enrollment ID</label><input id="a32-grade-filter" v-model="gradeFilter" class="input" placeholder="Find an ID"/></div>
            <div class="field"><label for="a32-focus">Enrollment ID for component detail</label><input id="a32-focus" v-model="enrollmentFocus" class="input" type="number" min="1"/></div>
          </div>
          <div style="display:flex;gap:10px;flex-wrap:wrap">
            <button class="btn btn-secondary" type="button" :disabled="busy" @click="showGradeDetail">Inspect breakdown</button>
            <button class="btn btn-soft" type="button"  :disabled="!visibleGrades.length||busy" @click="downloadGradebook">Export filtered private CSV</button>
          </div>
          <button type="button" class="btn btn-soft" :aria-expanded="matrixOpen" @click="matrixOpen=!matrixOpen">{{matrixOpen?'Hide':'Show'}} assessment marks matrix</button>
          <GradebookMatrix v-if="matrixOpen" :rows="visibleGrades" :components="gradebook.coverage?.components||[]" @inspect="enrollmentFocus=String($event);showGradeDetail()" />
          <p>{{visibleGrades.length}} of {{gradebook.students.length}} enrollments shown.</p><table class="data-table" style="width:100%"><thead><tr><th>Enrollment ID</th><th>Student ID</th><th>Weighted percentage</th><th>Observed weight</th><th>Complete</th><th>Missing marks</th><th>Review</th></tr></thead><tbody>
            <tr v-for="row in visibleGrades" :key="row.enrollment_id"><td>{{row.enrollment_id}}</td><td>{{row.student_id}}</td><td>{{row.percentage ?? 'Not available'}}{{row.percentage===null?'':'%'}}</td><td>{{row.observed_weight}}%</td><td>{{row.complete?'Yes':'No'}}</td><td>{{missingCells(row)}}</td><td><button type="button" class="btn btn-soft btn-sm" :disabled="busy" @click="enrollmentFocus=String(row.enrollment_id);showGradeDetail()">Inspect</button></td></tr>
          </tbody></table>
          <p v-if="!visibleGrades.length">No matching authorized enrollments.</p>
          <div v-if="gradeDetail" class="notice notice-info" style="margin-top:12px"><h3>Enrollment #{{gradeDetail.enrollment_id}} — private component breakdown</h3>
            <p>Preview: {{gradeDetail.percentage ?? 'Not available'}}{{gradeDetail.percentage===null?'':'%'}} · {{gradeDetail.missing_policy}} missing-score policy.</p>
            <table class="data-table" style="width:100%"><thead><tr><th>Component</th><th>Type</th><th>Marks</th><th>Maximum</th><th>Weight</th><th>Next step</th></tr></thead><tbody>
              <tr v-for="c in gradeDetail.components" :key="c.component_id"><td>{{c.component_name}} · #{{c.component_id}}</td><td>{{c.component_type}}</td><td>{{c.has_mark?c.marks_obtained:'Missing'}}</td><td>{{c.max_marks}}</td><td>{{c.weight}}%</td><td><button v-if="c.mark_id && c.component_type!=='QUIZ'" type="button" class="btn btn-soft btn-sm" @click="selectCorrectionMark(c)">Request review of mark #{{c.mark_id}}</button><span v-else>{{c.component_type==='QUIZ'?'Use quiz grading':'Not recorded'}}</span></td></tr>
            </tbody></table>
          </div>
        </div>
      </section>

      <section class="card" style="padding:20px;margin-bottom:18px">
        <h2>Request an official grade correction</h2>
        <p>Changes to an existing non-quiz mark must be approved by an administrator. This form never changes the mark directly.</p>
        <div class="form-grid form-grid-3">
          <div class="field"><label for="a31-mark">Recorded mark ID</label><input id="a31-mark" class="input" v-model="markId" type="number" min="1"/></div>
          <div class="field"><label for="a31-new">Proposed mark</label><input id="a31-new" class="input" v-model="proposed" type="number" min="0" step="0.01"/></div>
          <div class="field"><label for="a31-reason">Reason (20+ characters)</label><textarea id="a31-reason" class="input" rows="2" maxlength="1000" v-model="reason"/></div>
        </div><button type="button" class="btn btn-primary" :disabled="busy" @click="proposeCorrection">Request approval</button>
      </section>

      <section class="card" style="padding:20px;margin-bottom:18px">
        <h2>Course lifecycle — reuse grading definitions</h2>
        <p>Copies grading component definitions and, optionally, independent draft lessons into an empty destination. Student records, marks, live assignments and exams remain untouched. Private question references are permission-checked before reusing assessment plans.</p>
        <div class="form-grid form-grid-3">
          <div class="field"><label for="a31-source">Source course</label><select id="a31-source" class="select" v-model="reuseSource" @change="reusePreview=null"><option value="">Select source</option><option v-for="c in offerings" :key="`src-${c.offering_id}`" :value="String(c.offering_id)">{{c.course_code}} · {{c.section_code}} · #{{c.offering_id}}</option></select></div>
          <div class="field"><label for="a31-target">Empty destination course</label><select id="a31-target" class="select" v-model="targetId" @change="reusePreview=null"><option value="">Select destination</option><option v-for="c in destinationOfferings" :key="`dst-${c.offering_id}`" :value="String(c.offering_id)">{{c.course_code}} · {{c.section_code}} · #{{c.offering_id}}</option></select></div>
        </div>
        <div class="field"><label><input type="checkbox" v-model="includeLearning" @change="reusePreview=null"/> Also copy learning modules and lessons as drafts</label></div>
        <div class="field"><label><input type="checkbox" v-model="includeAssessmentDrafts" @change="reusePreview=null"/> Copy my private assessment plans as editable drafts (never live quizzes)</label></div>
        <div style="display:flex;gap:10px;flex-wrap:wrap">
          <button type="button" class="btn btn-secondary" :disabled="busy" @click="previewReuse">Preview and check destination</button>
          <button type="button" class="btn btn-soft" :disabled="busy||!reuseSource" @click="exportTeachingBlueprint">Export teaching outline (JSON)</button>
        </div>
        <p class="help">The JSON outline contains safe quiz/assignment metadata only. It deliberately omits question IDs, correct answers, hidden tests, student information and original activity dates. Automatic import is not yet available.</p>
        <div v-if="reusePreview" class="notice notice-info"><p>{{reusePreview.component_count}} component definitions from {{reusePreview.scheme_name}}.</p><p v-if="reusePreview.learning">{{reusePreview.learning.module_count}} modules and {{reusePreview.learning.lesson_count}} lessons will be copied as drafts.</p><p>{{reusePreview.assessment_draft_count||0}} author-owned assessment plans will be copied as private drafts.</p><p v-if="reusePreview.assessment_draft_titles?.length">Plans: {{reusePreview.assessment_draft_titles.join(', ')}}</p><p>{{reusePreview.note}}</p><button type="button" class="btn btn-primary" :disabled="busy" @click="applyReuse">Confirm and create draft components</button></div>
      </section>
    </template>

    <section v-if="isAdmin" class="card" style="padding:20px;margin-bottom:18px">
      <h2>Independent grade-amendment approval</h2>
      <p>Only administrator accounts can approve or reject requests. Each decision is transactional and checked against the unchanged original mark.</p>
      <div class="field"><label for="a32-amendment-status">Review status</label><select id="a32-amendment-status" class="select" v-model="approvalStatus" :disabled="busy||approvalBusy" @change="loadApprovals"><option value="PENDING">Pending</option><option value="APPROVED">Approved history</option><option value="REJECTED">Rejected history</option></select></div>
      <button type="button" class="btn btn-secondary" :disabled="busy||approvalBusy" @click="loadApprovals">Refresh review queue</button>
      <div v-if="approvalsLoaded&&!approvalQueue.length" class="notice notice-info">No {{approvalStatus.toLowerCase()}} requests.</div>
      <div v-for="row in approvalQueue" :key="row.request_id" class="card" style="padding:14px;margin:10px 0">
        <strong>Request #{{row.request_id}} · mark #{{row.mark_id}}</strong>
        <p>{{row.expected_marks}} → {{row.proposed_marks}} · {{row.reason}}</p><p v-if="row.status!=='PENDING'" class="help">{{row.status}} · {{row.decision_note || 'Decision recorded'}} · {{row.decided_at || ''}}</p>
        <div v-if="approvalStatus==='PENDING'&&row.status==='PENDING'" class="field"><label :for="`a31-note-${row.request_id}`">Decision note (15+ characters)</label><textarea :id="`a31-note-${row.request_id}`" class="input" :value="decisionNotes[row.request_id]||''" @input="decisionNotes[row.request_id]=$event.target.value" maxlength="1000"/></div>
        <div v-if="approvalStatus==='PENDING'&&row.status==='PENDING'" style="display:flex;gap:8px"><button type="button" class="btn btn-primary" :disabled="approvalBusy||busy" @click="decide(row,'APPROVED')">Approve</button><button type="button" class="btn btn-secondary" :disabled="approvalBusy||busy" @click="decide(row,'REJECTED')">Reject</button></div>
      </div>
    </section>
  </AppShell>
</template>

<style scoped>
.coverage-grid{display:grid;grid-template-columns:repeat(auto-fit,minmax(150px,1fr));gap:.75rem;margin:1rem 0}.coverage-grid>div{display:grid;gap:.3rem;border:1px solid var(--border,#8795a5);border-radius:10px;padding:12px}.coverage-grid strong{font-size:1.5rem}details{margin:1rem 0}summary{cursor:pointer;font-weight:600}
</style>
