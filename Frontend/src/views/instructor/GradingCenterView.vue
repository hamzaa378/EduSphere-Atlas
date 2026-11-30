<script setup>
import {ref,computed,onMounted,onBeforeUnmount,watch} from 'vue'
import { useRoute } from 'vue-router'
import { gradingOverview, gradingRows, pageRows, offeringKey } from '../../utils/preview5aWorkspace.js'
import { assignmentReviewLink } from '../../utils/lmsActivityFilters.js'
import AppShell from '../../components/AppShell.vue'
import {api} from '../../services/api.js'
import {getAuthEpoch} from '../../services/http.js'
import {auth} from '../../stores/auth.js'
const records=ref([]),offerings=ref([]),totals=ref({}),busy=ref(false),error=ref(''),notice=ref('')
const route=useRoute()
const chosen=ref(offeringKey(route.query.offering_id)||'ALL'),type=ref('ALL'),onlyPending=ref(true),search=ref(''),sort=ref('PENDING'),page=ref(1)
const courseTotals=ref([])
const readiness=ref(null),readinessFor=ref(null),readinessBusy=ref(false)
let generation=0, readinessGeneration=0
const loaded=ref(false), readinessError=ref('')
function clearReadiness(){readinessGeneration++;readiness.value=null;readinessFor.value=null;readinessError.value='';readinessBusy.value=false}
function invalidate(){generation++;records.value=[];courseTotals.value=[];offerings.value=[];totals.value={};notice.value='';error.value='';loaded.value=false;busy.value=false;clearReadiness()}
watch(()=>auth.state.user,()=>{invalidate();if(auth.state.user?.role==='INSTRUCTOR')load()},{flush:'sync'})
onBeforeUnmount(invalidate)
const filteredTotals=computed(()=>loaded.value?filtered.value.reduce((a,r)=>({pending:a.pending+r.pending_count,submitted:a.submitted+r.submitted_count,reviewed:a.reviewed+r.reviewed_count}),{pending:0,submitted:0,reviewed:0}):null)
const filtered=computed(()=>gradingRows(records.value,{offering:chosen.value,kind:type.value,pendingOnly:onlyPending.value,search:search.value,sort:sort.value}))
const paged=computed(()=>pageRows(filtered.value,page.value))
watch([chosen,type,onlyPending,search,sort],()=>{page.value=1},{flush:'sync'})
watch(()=>route.query.offering_id,value=>{chosen.value=offeringKey(value)||'ALL'})
async function load(){
 const g=++generation,epoch=getAuthEpoch(),selection=chosen.value
 const current=()=>g===generation&&epoch===getAuthEpoch()
 busy.value=true;error.value='';notice.value='';records.value=[];courseTotals.value=[];page.value=1;totals.value={};loaded.value=false;clearReadiness()
 if(auth.state.user?.role!=='INSTRUCTOR'){busy.value=false;return}
 try{
  const assigned=await api.academics.instructorOfferings()
  if(!current())return
  if(!Array.isArray(assigned))throw Error('Assigned classes unavailable.')
  offerings.value=assigned
  if(selection==='ALL'&&assigned.length>40){notice.value='Select an individual class. The all-class grading report is limited to 40 classes.';return}
  if(selection!=='ALL'&&!assigned.some(o=>String(o.offering_id)===selection))throw Error('Selected class is no longer assigned.')
  const data=await api.academicSuite.gradingWorkload(selection==='ALL'?null:selection)
  if(!current())return
  if(!Array.isArray(data?.activities)||!Array.isArray(data?.offerings))throw Error('Malformed workload response')
  const overview=gradingOverview(data)
  if(selection!=='ALL'&&overview.courses.some(c=>c.id!==selection))throw Error('Unexpected class in workload.')
  const expected=selection==='ALL'?assigned.map(o=>offeringKey(o.offering_id)):[selection]
  if(overview.courses.length!==expected.length||overview.courses.some(c=>!expected.includes(c.id)))throw Error('Incomplete or unexpected class in workload.')
  records.value=data.activities;totals.value=overview.total;courseTotals.value=overview.courses;loaded.value=true
  notice.value=data.semantics||''
 }catch(e){if(current()){records.value=[];error.value='Unable to load grading workload: '+(e.message||'Try again.')}}
 finally{if(current())busy.value=false}
}
async function inspectQuiz(item){
 if(readinessBusy.value || item.kind!=='QUIZ')return
 const g=++readinessGeneration,epoch=getAuthEpoch(),current=()=>g===readinessGeneration&&epoch===getAuthEpoch()
 readinessBusy.value=true;readiness.value=null;readinessError.value='';readinessFor.value=item.title
 try{
  const data=await api.quizzes.assessmentReadiness(item.id)
  if(!current())return
  if(!Number.isSafeInteger(data?.question_count)||data.question_count<0||!Array.isArray(data.issues))throw Error('Incomplete readiness report.')
  readiness.value={question_count:data.question_count,
    form_min_marks:data.form_min_marks??null,form_max_marks:data.form_max_marks??null,total_marks:data.total_marks??null,
    issues:data.issues.slice(0,50).map(x=>String(x).slice(0,300)),
    omitted:Math.max(0,data.issues.length-50),
    note:String(data.note||'').slice(0,500),
    official_subset_selection_enabled:data.official_subset_selection_enabled===true}
 }catch(e){if(current())readinessError.value=e.message||'Assessment readiness could not be loaded.'}
 finally{if(current())readinessBusy.value=false}
}
watch(chosen,load,{flush:'sync'})
onMounted(load)
</script>
<template>
 <AppShell>
  <template #title>Grading center</template>
  <div class="page-heading"><div><div class="eyebrow">INSTRUCTOR / AUTHORIZED RECORDS</div><h1>Grading center</h1><p>Find pending assessment work across your teaching assignments. Open each activity in its existing grading workspace.</p></div><div class="page-actions"><button class="btn btn-soft" type="button" :disabled="busy" @click="load">{{busy?'Loading…':'Refresh workload'}}</button></div></div>
  <p v-if="error" class="notice notice-error" role="alert">{{error}}</p><p v-if="notice" class="notice notice-info">{{notice}}</p>
  <div class="queue-grid" aria-label="Selected class grading workload totals"><div><small>Awaiting processing</small><strong>{{totals.pending??'—'}}</strong></div><div><small>Submitted</small><strong>{{totals.submitted??'—'}}</strong></div><div><small>Processed</small><strong>{{totals.reviewed??'—'}}</strong></div></div>
  <section v-if="loaded&&chosen==='ALL'&&courseTotals.length" class="card" style="padding:16px"><h2>Workload by class</h2><p class="help">Counts include all activities in the authorized report, before the activity filters.</p><div class="class-rollup"><button v-for="course in courseTotals" :key="course.id" type="button" class="btn btn-soft" @click="chosen=course.id">{{course.code}} · {{course.section}} — {{course.pending}} pending / {{course.submitted}} submitted</button></div></section>
  <div class="filters"><label>Search activities<input v-model="search" type="search" class="input" placeholder="Course or activity" /></label><label>Class<select :disabled="busy" v-model="chosen" class="select"><option value="ALL">All assigned classes</option><option v-for="o in offerings" :key="o.offering_id" :value="String(o.offering_id)">{{o.course_code}} · {{o.section_code}}</option></select></label><label>Type<select v-model="type" class="select"><option value="ALL">Quizzes & assignments</option><option value="QUIZ">Quizzes</option><option value="ASSIGNMENT">Assignments</option></select></label><label>Sort<select v-model="sort" class="select"><option value="PENDING">Most pending first</option><option value="COURSE">Class</option><option value="TITLE">Activity title</option></select></label><label class="pending"><input v-model="onlyPending" type="checkbox" /> Pending only</label></div>
  <p v-if="loaded" class="help">Visible activities: {{filtered.length}} · {{filteredTotals.pending}} pending · {{filteredTotals.submitted}} submitted (matching filters)</p><p v-if="busy" role="status">Loading recorded submissions…</p><p v-else-if="loaded&&!filtered.length&&!error" role="status">Nothing matches these filters.</p>
  <div v-else-if="loaded" class="items"><article v-for="item in paged.rows" :key="`${item.kind}:${item.offering_id}:${item.id}`" class="item"><div><small>{{item.course_code}} · {{item.section_code}} · {{item.kind==='QUIZ'?'Quiz':'Assignment'}}</small><h2>{{item.title}}</h2><p><strong>{{item.pending_count}}</strong> pending · {{item.reviewed_count}} processed · {{item.submitted_count}} submitted</p></div><div class="actions"><button v-if="item.kind==='QUIZ'" type="button" class="btn btn-soft" :disabled="readinessBusy" @click="inspectQuiz(item)">Check readiness</button><RouterLink class="btn btn-soft" :to="item.kind==='ASSIGNMENT'?(assignmentReviewLink(item.offering_id,item.id)||item.to):item.to">Open grading</RouterLink></div></article></div>
  <div v-if="loaded&&paged.pages>1" class="actions" aria-label="Grading queue pages"><button type="button" class="btn btn-soft" :disabled="paged.page===1" @click="page=paged.page-1">Previous</button><span>Page {{paged.page}} of {{paged.pages}}</span><button type="button" class="btn btn-soft" :disabled="paged.page===paged.pages" @click="page=paged.page+1">Next</button></div>
  <p v-if="readinessError" class="notice notice-error" role="alert">Readiness unavailable: {{readinessError}}</p><section v-if="readiness" class="card" style="padding:16px;margin:16px 0" role="status"><h2>Readiness check — {{readinessFor}}</h2><p>{{readiness.question_count}} questions reviewed. {{readiness.note}}</p><p>Pool raw marks: {{readiness.total_marks??'Unavailable'}} · Possible form raw maximum: {{readiness.form_min_marks??'Unavailable'}} – {{readiness.form_max_marks??'Unavailable'}}</p><ul v-if="readiness.issues.length"><li v-for="(issue,i) in readiness.issues" :key="i">{{issue}}</li></ul><p v-if="readiness.omitted">{{readiness.omitted}} additional findings omitted. Open Question Bank for review.</p><p v-if="!readiness.issues.length">No issues reported by this bounded advisory check. This is not an exam certification.</p><p v-if="!readiness.official_subset_selection_enabled">Official per-attempt randomized subset publishing remains disabled.</p></section>
  <p class="notice notice-info">This is a bounded read-only grading queue. Grade changes, feedback and publication still require the authorized activity workflow.</p>
 </AppShell>
</template>
<style scoped>
.class-rollup{display:flex;flex-wrap:wrap;gap:.5rem}.queue-grid{display:grid;grid-template-columns:repeat(3,minmax(0,1fr));gap:1rem;margin:1rem 0}.queue-grid>div,.item{border:1px solid var(--border,#ddd);border-radius:12px;padding:1rem}.queue-grid>div{display:grid;gap:.3rem}.queue-grid strong{font-size:1.5rem}.filters{display:flex;flex-wrap:wrap;align-items:end;gap:.75rem;margin:1rem 0}.filters label{min-width:160px;flex:1;display:grid;gap:.3rem;font-size:.85rem;font-weight:600}.filters label.pending{display:flex;gap:.5rem;flex:0 0 auto;align-items:center}.items{display:grid;gap:.65rem}.item{display:flex;justify-content:space-between;align-items:center;gap:1rem}.actions{display:flex;gap:.5rem;flex-wrap:wrap}.item h2{font-size:1.05rem;margin:.2rem 0}.item p,.item small{color:var(--text-secondary,#64748b);font-size:.85rem}@media(max-width:700px){.class-rollup{display:flex;flex-wrap:wrap;gap:.5rem}.queue-grid{grid-template-columns:1fr}.item{align-items:start;flex-direction:column}}
</style>
