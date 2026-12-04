<script setup>
import { computed, onMounted, onBeforeUnmount, ref, watch } from 'vue'
import { RouterLink } from 'vue-router'
import { courseResourceLink } from '../../utils/lmsNavigation.js'
import { api } from '../../services/api.js'
import { toast } from '../../stores/toast.js'
import { auth } from '../../stores/auth.js'
import { getAuthEpoch } from '../../services/http.js'
import { exploreModules, nextLesson, moduleProgress, moduleState, learningSyllabusCsv } from '../../utils/learningExplorer.js'
import LessonComposer from '../LessonComposer.vue'
import LessonDocument from '../LessonDocument.vue'
import {readLearningBlueprint} from '../../utils/phase25Blueprints.js'

const props = defineProps({ offeringId: {type:Number,required:true}, isStudent:Boolean, isInstructor:Boolean })
const data=ref({modules:[],total_lessons:0,completed_lessons:0,completion_percent:0})
const busy=ref(false), loading=ref(true),error=ref('')
const title=ref(''),description=ref(''),outcome=ref(''),prereq=ref(''),publishAt=ref('')
const selected=ref(null),lessonTitle=ref(''),lessonBody=ref(''),lessonResource=ref('')
const bulkTarget=ref(null),bulkTitles=ref(''),bulkPreview=ref(null)
const scheduleDraft=ref({}),copySource=ref(''),copyPreview=ref(null),sourceClasses=ref([]),copyBusy=ref(false)
const blueprintDraft=ref(null),blueprintPreview=ref(null),blueprintBusy=ref(false),blueprintMessage=ref('')
const learnerPreview=ref(null),showSyllabus=ref(false)
async function showLearnerPreview(){const c=scope();try{const value=await api.learning.learnerPreview(c.offering);if(sameScope(c))learnerPreview.value=value}catch(e){if(sameScope(c))error.value=e.message}}
async function downloadBlueprint(){
 const c=scope();try{
  if(data.value.modules_truncated||data.value.lessons_truncated)throw Error('Incomplete learning path cannot be exported as a complete blueprint.')
  const template=await api.learning.exportTemplate(c.offering);if(!sameScope(c))return
  const content=JSON.stringify(template,null,2)
  const url=URL.createObjectURL(new Blob([content],{type:'application/json'}))
  const a=document.createElement('a');a.href=url;a.download=`edusphere-learning-blueprint-${c.offering}.json`;document.body.append(a);a.click();a.remove();setTimeout(()=>URL.revokeObjectURL(url),1000)
 }catch(e){if(sameScope(c))error.value=e.message}
}
let blueprintGeneration=0
async function chooseBlueprint(event){
 const c=scope(),g=++blueprintGeneration
 blueprintDraft.value=null;blueprintPreview.value=null;blueprintMessage.value=''
 const file=event.target?.files?.[0];if(!file)return
 try{if(file.size>220000)throw Error('Blueprint exceeds 220 KB.');const draft=readLearningBlueprint(file.name,await file.text());if(!sameScope(c)||g!==blueprintGeneration)return;blueprintDraft.value=draft;blueprintMessage.value='File parsed locally. Run server preview before importing.'}
 catch(e){if(sameScope(c)&&g===blueprintGeneration)blueprintMessage.value=e.message}
}
async function previewBlueprint(){
 if(!blueprintDraft.value||blueprintBusy.value)return;const c=scope(),draft=blueprintDraft.value,g=blueprintGeneration;blueprintBusy.value=true;blueprintPreview.value=null
 try{const result=await api.learning.importLearningBlueprint(c.offering,draft,true);if(sameScope(c)&&g===blueprintGeneration){blueprintPreview.value=result;blueprintMessage.value='Server preview passed. Nothing has been imported.'}}
 catch(e){if(sameScope(c)&&g===blueprintGeneration)blueprintMessage.value=e.message}finally{if(sameScope(c))blueprintBusy.value=false}
}
async function commitBlueprint(){
 if(!blueprintDraft.value||!blueprintPreview.value||visible.value.length||blueprintBusy.value)return
 if(!confirm(`Import ${blueprintPreview.value.module_count} draft modules and ${blueprintPreview.value.lesson_count} lessons? Only learning content will be created.`))return
 const c=scope(),draft=blueprintDraft.value,g=blueprintGeneration;blueprintBusy.value=true
 try{await api.learning.importLearningBlueprint(c.offering,draft,false);if(!sameScope(c)||g!==blueprintGeneration)return;blueprintDraft.value=null;blueprintPreview.value=null;blueprintMessage.value='Draft learning blueprint imported.';await load()}
 catch(e){if(sameScope(c)&&g===blueprintGeneration){blueprintPreview.value=null;blueprintMessage.value=e.message}}finally{if(sameScope(c))blueprintBusy.value=false}
}
const editLessonId=ref(null), editLessonTitle=ref(''),editLessonBody=ref(''),editLessonResource=ref('')
function beginLessonEdit(lesson){editLessonId.value=lesson.lesson_id;editLessonTitle.value=lesson.title;editLessonBody.value=lesson.body||'';editLessonResource.value=lesson.resource_path||''}
function cancelLessonEdit(){editLessonId.value=null;editLessonTitle.value='';editLessonBody.value='';editLessonResource.value=''}
function draftSchedule(module){return scheduleDraft.value[module.module_id]??String(module.publish_at||'').slice(0,16)}
async function saveSchedule(module){await mutate(()=>api.learning.updateModule(module.module_id,{publish_at:draftSchedule(module)||null}),'Module visibility date saved.')}
async function previewCopy(){copyPreview.value=null;error.value='';if(!copySource.value||copyBusy.value)return;const c=scope(),source=Number(copySource.value);copyBusy.value=true;try{const result=await api.learning.copyLearningPath(c.offering,source,true);if(sameScope(c)&&source===Number(copySource.value))copyPreview.value={...result,source}}catch(e){if(sameScope(c))error.value=e.message}finally{if(sameScope(c))copyBusy.value=false}}
async function commitCopy(){if(!copyPreview.value||!copySource.value||copyBusy.value||copyPreview.value.source!==Number(copySource.value))return;if(!confirm(`Copy ${copyPreview.value.module_count} modules and ${copyPreview.value.lesson_count} lessons as drafts? This cannot be undone automatically.`))return;const c=scope(),source=Number(copySource.value);copyBusy.value=true;try{await api.learning.copyLearningPath(c.offering,source,false);if(!sameScope(c))return;toast.success('Course learning path copied as drafts. No official assessment or grade data copied.');copyPreview.value=null;await load()}catch(e){if(sameScope(c))error.value=e.message}finally{if(sameScope(c))copyBusy.value=false}}
const searchModules=ref(''),moduleFilter=ref('all')
const copyTargets=ref({})
const goalMinutes=ref(120),savingGoal=ref(false),goalReady=ref(false),pathReady=ref(false),report=ref(null),reportError=ref('')
const instructor=computed(()=>props.isInstructor && auth.state.user?.role==='INSTRUCTOR')
const visible = computed(()=>data.value.modules || [])
const filteredModules=computed(()=>exploreModules(visible.value,{query:searchModules.value,filter:moduleFilter.value,instructor:instructor.value}))
const recommendedLesson=computed(()=>props.isStudent?nextLesson(visible.value):null)
const moduleChoices=computed(()=>instructor.value ? [{value:'all',label:'All modules'},{value:'draft',label:'Drafts'},{value:'published',label:'Published'}] : [{value:'all',label:'All modules'},{value:'not-started',label:'Not started'},{value:'in-progress',label:'In progress'},{value:'completed',label:'Completed'},{value:'locked',label:'Locked'}])
function modulePercent(module){ return moduleProgress(module).percent }
function stateLabel(module){ return moduleState(module,instructor.value).replaceAll('-', ' ') }
function printSyllabus(){window.print()}
function exportSyllabus(){
  const csv=learningSyllabusCsv(visible.value,{instructor:instructor.value})
  const url=URL.createObjectURL(new Blob([csv],{type:'text/csv;charset=utf-8'}))
  const a=document.createElement('a');a.href=url;a.download=`edusphere-learning-path-${props.offeringId}.csv`;document.body.append(a);a.click();a.remove();setTimeout(()=>URL.revokeObjectURL(url),1000)
}
const allDone = computed(()=>visible.value.reduce((n,m)=>n+m.lessons.filter(l=>l.completed).length,0))
let loadGeneration=0, disposed=false
const scope=()=>({offering:props.offeringId,user:auth.state.user,epoch:getAuthEpoch()})
const sameScope=c=>!disposed&&c.offering===props.offeringId&&c.user===auth.state.user&&c.epoch===getAuthEpoch()
async function load(){
  const c=scope(), generation=++loadGeneration
  const current=()=>sameScope(c)&&generation===loadGeneration
  loading.value=true;pathReady.value=false;goalReady.value=false;error.value='';report.value=null;reportError.value=''
  try{
    const path=await api.learning.path(c.offering)
    if(!current())return
    data.value=path
    pathReady.value=true;loading.value=false
    const jobs=[]
    if(instructor.value)jobs.push(api.learning.progressReport(c.offering).then(value=>{if(current())report.value=value}).catch(e=>{if(current())reportError.value=e.message||'Completion report unavailable.'}))
    if(props.isStudent)jobs.push(api.learning.goal(c.offering).then(value=>{if(current()){goalMinutes.value=value.weekly_minutes||120;goalReady.value=true}}).catch(e=>{if(current())reportError.value=e.message||'Study goal unavailable.'}))
    await Promise.all(jobs)
  }catch(e){if(current()){data.value={modules:[],total_lessons:0,completed_lessons:0,completion_percent:0};error.value=e.message||'Cannot load learning path.'}}
  finally{if(current())loading.value=false}
}
async function mutate(task, successMessage){
  if(busy.value||disposed)return false
  const c=scope();busy.value=true;error.value=''
  try{await task();if(!sameScope(c))return false;toast.success(successMessage);await load();return sameScope(c)&&!error.value}
  catch(e){if(sameScope(c))error.value=e.message||'Change was not saved.';return false}
  finally{if(sameScope(c))busy.value=false}
}
async function addModule(){
  const saved=await mutate(()=>api.learning.createModule(props.offeringId,{
    title:title.value,description:description.value,outcome_label:outcome.value,
    prerequisite_module_id:prereq.value||null,publish_at:publishAt.value||null
  }),'Draft module created.')
  if(saved){title.value='';description.value='';outcome.value='';prereq.value='';publishAt.value=''}
}
async function addLesson(mid){
  const saved=await mutate(()=>api.learning.createLesson(mid,{title:lessonTitle.value,body:lessonBody.value,resource_path:lessonResource.value||null}),'Lesson added.')
  if(saved){lessonTitle.value='';lessonBody.value='';lessonResource.value='';selected.value=null}
}
function bulkItems(){return bulkTitles.value.split(/\r?\n/).map(s=>s.trim()).filter(Boolean).map(title=>({title}))}
async function validateBulk(mid){
  error.value='';bulkPreview.value=null
  const lessons=bulkItems()
  if(!lessons.length||lessons.length>30){error.value='Enter 1–30 lesson titles, one per line.';return}
  const c=scope();const snapshot=JSON.stringify(lessons)
  try{const result=await api.learning.bulkLessons(mid,lessons,true);if(sameScope(c)&&bulkTarget.value===mid&&JSON.stringify(bulkItems())===snapshot)bulkPreview.value={...result,snapshot}}
  catch(e){if(sameScope(c))error.value=e.message||'Lesson import preview failed.'}
}
async function commitBulk(mid){
  if(!bulkPreview.value)return
  const lessons=bulkItems()
  if(JSON.stringify(lessons)!==bulkPreview.value.snapshot||lessons.length!==bulkPreview.value.valid_count){error.value='Lesson list changed. Preview it again.';bulkPreview.value=null;return}
  if(!confirm(`Create ${lessons.length} unpublished lessons in this module?`))return
  const saved=await mutate(()=>api.learning.bulkLessons(mid,lessons,false),'Lessons created in draft module.')
  if(saved){bulkTitles.value='';bulkPreview.value=null;bulkTarget.value=null}
}
async function publish(module){
  if(!confirm(`Publish ${module.title}? Published modules cannot return to draft.`))return
  await mutate(()=>api.learning.updateModule(module.module_id,{status:'PUBLISHED'}),'Module published.')
}
async function updateModule(module){
  const next=prompt('Edit module title',module.title)
  if(next===null)return
  await mutate(()=>api.learning.updateModule(module.module_id,{title:next}),'Module title saved.')
}
async function updateLesson(lesson){
  if(editLessonId.value!==lesson.lesson_id)return
  if(!editLessonTitle.value.trim()){error.value='Lesson title is required.';return}
  const saved=await mutate(()=>api.learning.updateLesson(lesson.lesson_id,{title:editLessonTitle.value,body:editLessonBody.value,resource_path:editLessonResource.value||null}),'Lesson saved.')
  if(saved)cancelLessonEdit()
}
async function duplicateLesson(lesson, currentModule){
  const target=Number(copyTargets.value[lesson.lesson_id]||currentModule)
  const destination=visible.value.find(m=>Number(m.module_id)===target)
  if(!destination||destination.status!=='DRAFT'){error.value='Choose a draft module for the copy.';return}
  await mutate(()=>api.learning.copyLesson(lesson.lesson_id,target),`Lesson copied to ${destination.title}.`)
}
async function cloneModule(module){
  if(!confirm(`Create an unpublished copy of ${module.title} and all its lessons?`))return
  await mutate(()=>api.learning.cloneModule(module.module_id),'Draft module copied with lessons.')
}
async function moveLesson(module, index, direction){
  const next=module.lessons.map(l=>l.lesson_id)
  const target=index+direction
  if(target<0||target>=next.length)return
  ;[next[index],next[target]]=[next[target],next[index]]
  await mutate(()=>api.learning.reorderLessons(module.module_id,next),'Lesson order saved.')
}
async function complete(lesson){
  await mutate(()=>api.learning.completion(lesson.lesson_id,!lesson.completed),
    lesson.completed?'Lesson marked incomplete.':'Lesson completed.')
}
async function saveGoal(){
  if(!goalReady.value||savingGoal.value||disposed)return
  const c=scope();savingGoal.value=true
  try{await api.learning.saveGoal(c.offering,Number(goalMinutes.value));if(sameScope(c))toast.success('Weekly goal saved.')}
  catch(e){if(sameScope(c))error.value=e.message||'Goal was not saved.'}
  finally{if(sameScope(c))savingGoal.value=false}
}
function pathLink(path){return courseResourceLink(path,props.offeringId)}
async function loadSources(){const c=scope();if(!instructor.value)return;try{const items=await api.academics.instructorOfferings();if(sameScope(c))sourceClasses.value=(Array.isArray(items)?items:(items?.results||[])).filter(x=>Number(x.offering_id)!==Number(c.offering))}catch{}}
onMounted(()=>{load();loadSources()})
watch(()=>[props.offeringId,auth.state.user],()=>{loadGeneration++;data.value={modules:[],total_lessons:0,completed_lessons:0,completion_percent:0};report.value=null;goalMinutes.value=120;goalReady.value=false;pathReady.value=false;savingGoal.value=false;busy.value=false;copyBusy.value=false;copySource.value='';copyPreview.value=null;sourceClasses.value=[];blueprintGeneration++;blueprintDraft.value=null;blueprintPreview.value=null;blueprintBusy.value=false;blueprintMessage.value='';learnerPreview.value=null;showSyllabus.value=false;bulkPreview.value=null;bulkTarget.value=null;bulkTitles.value='';selected.value=null;lessonTitle.value='';lessonBody.value='';lessonResource.value='';title.value='';description.value='';outcome.value='';prereq.value='';publishAt.value='';scheduleDraft.value={};copyTargets.value={};cancelLessonEdit();if(auth.state.user){load();loadSources()}},{flush:'sync'})
onBeforeUnmount(()=>{disposed=true;loadGeneration++})
</script>
<template>
<section class="phase18-path">
  <div class="page-heading"><div><div class="eyebrow">LEARNING JOURNEY · PHASE 18</div><h2>Course learning path</h2><p>Follow the modules in order. Instructors publish content when it is ready.</p></div><button class="btn btn-secondary" :disabled="busy||loading" @click="load">Refresh</button></div>
  <p v-if="error" class="notice notice-error" role="alert">{{error}}</p>
  <div v-if="loading" class="notice notice-info">Loading modules…</div>
  <template v-else-if="pathReady">
    <p v-if="data.modules_truncated||data.lessons_truncated" class="notice notice-warning" role="status">This learning path exceeds the retrieval limit. Progress, recommendations and exports cover returned lessons only. Incomplete prerequisite modules cannot unlock dependent content.</p>
    <div v-if="isStudent" class="card" style="padding:20px;margin-bottom:20px">
      <div class="phase18-flex"><div><h3>My progress</h3><p class="help">{{allDone}} of {{data.total_lessons}} lessons completed · {{data.completion_percent}}%</p></div>
        <label>Weekly study goal (minutes)
          <input v-model.number="goalMinutes" class="input" type="number" min="30" max="1800" step="15" style="max-width:150px" :disabled="!goalReady||savingGoal" />
        </label><button class="btn btn-secondary" :disabled="!goalReady||savingGoal" @click="saveGoal">Save goal</button></div>
      <p v-if="!goalReady" class="help">Study goal not yet available.</p>
      <progress :value="data.completed_lessons" :max="Math.max(1,data.total_lessons)" style="width:100%" :aria-label="`Completed ${data.completed_lessons} of ${data.total_lessons} lessons`" />
      <p v-if="recommendedLesson" class="help" aria-live="polite"><strong>Continue next:</strong> {{recommendedLesson.moduleTitle}} → {{recommendedLesson.lessonTitle}}. Find it below to resume your work.</p>
      <p v-else-if="!data.modules_truncated&&!data.lessons_truncated&&data.total_lessons && data.completed_lessons===data.total_lessons" class="help">All currently visible lessons are complete.</p>
      <div v-if="data.progress_details" aria-label="Module completion breakdown">
        <p class="help">{{data.progress_details.accessible_completed}} / {{data.progress_details.accessible_lessons}} currently accessible lessons · {{data.progress_details.module_counts.complete}} complete modules · {{data.progress_details.module_counts.locked}} locked modules</p>
        <p v-if="data.progress_details.next_lessons.length"><strong>Suggested next lessons</strong></p><ol><li v-for="lesson in data.progress_details.next_lessons" :key="lesson.lesson_id">{{lesson.title}}</li></ol>
        <p v-if="data.progress_details.partial" class="help">Partial path: completion cannot be certified.</p>
      </div>
      <p class="help">Completion is based on lessons you mark complete, not proof of assessment mastery. Your target is a planning goal, not tracked study time.</p>
    </div>
    <div v-if="instructor && report" class="card" style="padding:18px;margin-bottom:16px">
      <h3>Course outcomes and learning analytics</h3>
      <p class="help">{{report.published_outcomes}} of {{report.published_modules}} published modules define an outcome · {{report.missing_outcomes}} need outcome labels.</p>
      <p class="help">{{report.enrolled_students}} enrolled students · Completion is self-reported, not a grade or a risk prediction.</p>
      <p v-if="report.privacy_suppressed" class="notice notice-info">Learner completion totals and percentages are hidden for cohorts smaller than {{report.privacy_minimum}} students.</p>
      <p v-else class="help">Overall published-module completion: {{report.overall_completion_rate===null?'Not available':`${report.overall_completion_rate}%`}}</p>
      <p v-for="m in report.modules" :key="m.module_id" class="help"><strong>{{m.title}}</strong> · {{m.total_lessons}} lessons · {{m.outcome_label||'Outcome not specified'}} · {{report.privacy_suppressed?'Completion hidden for privacy':(m.completion_rate===null?'No eligible activity':`${m.completion_rate}% complete`)}}</p>
    </div>
    <p v-if="reportError" class="notice notice-warning">{{reportError}}</p>
    <form v-if="instructor" class="section-card" @submit.prevent="addModule">
      <h3>Build a course module</h3><p class="help">Modules start as drafts. Add lessons before publishing; published lesson content, prerequisites and schedule are fixed to protect student progress. No existing quiz, mark or assignment records are changed.</p>
      <div class="form-grid form-grid-3">
        <div class="field"><label for="p18-title">Module title</label><input id="p18-title" v-model="title" class="input" maxlength="160" required placeholder="Week 1 · Foundations" /></div>
        <div class="field"><label for="p18-outcome">Learning outcome (optional)</label><input id="p18-outcome" v-model="outcome" class="input" maxlength="160" placeholder="Explain basic concepts" /></div>
        <div class="field"><label for="p18-prereq">Prerequisite module</label><select id="p18-prereq" v-model="prereq" class="select"><option value="">None</option><option v-for="m in visible" :key="m.module_id" :value="String(m.module_id)">{{m.title}}</option></select></div>
        <div class="field"><label for="p18-date">Visible from (optional)</label><input id="p18-date" v-model="publishAt" class="input" type="datetime-local" /></div>
        <div class="field" style="grid-column:span 2"><label for="p18-description">Description</label><textarea id="p18-description" v-model="description" class="input" maxlength="2000" rows="2"></textarea></div>
      </div><button type="submit" class="btn btn-primary" :disabled="busy||!title.trim()">Create draft module</button>
    </form>
    <section v-if="instructor" class="section-card" aria-label="Reuse a learning path">
      <h3>Copy a learning path from another class</h3><p class="help">For an empty destination only. Copies modules, prerequisites and lesson text as unpublished drafts. It never copies grades, enrollments, attendance, quizzes, assignments, or source-class resource links.</p>
      <div class="phase18-flex"><label>Source class<select class="select" v-model="copySource" @change="copyPreview=null"><option value="">Choose an assigned class</option><option v-for="course in sourceClasses" :key="course.offering_id" :value="course.offering_id">{{course.course_code}} · {{course.section_code}} ({{course.course_name}})</option></select></label><button type="button" class="btn btn-secondary" :disabled="copyBusy||!copySource||visible.length>0" @click="previewCopy">Preview copy</button><button type="button" class="btn btn-primary" :disabled="copyBusy||!copyPreview||visible.length>0" @click="commitCopy">Create draft learning path</button></div>
      <p v-if="visible.length" class="help">This class already has modules. Copying an entire learning path into it is disabled to avoid duplicates.</p>
      <p v-if="copyPreview" class="notice notice-info" role="status">Preview: {{copyPreview.module_count}} modules and {{copyPreview.lesson_count}} lessons. No records have been created.</p>
    </section>
    <section v-if="instructor" class="section-card" aria-label="Student visibility simulation"><h3>New learner preview</h3><p class="help">Read-only simulation of currently released modules with no recorded completion. Does not impersonate a student.</p><button class="btn btn-secondary" type="button" @click="showLearnerPreview">Preview student access</button><div v-if="learnerPreview" role="status"><p>{{learnerPreview.simulation}}</p><article v-for="(m,i) in learnerPreview.modules" :key="i"><strong>{{m.title}}</strong> · {{m.locked?'Locked':`${m.lesson_count} available lessons`}}<ul v-if="!m.locked"><li v-for="(t,j) in m.lesson_titles" :key="j">{{t}}</li></ul></article></div></section>
    <section v-if="instructor" class="section-card" aria-label="Portable learning blueprints">
      <h3>Portable course content blueprint</h3>
      <p class="help">Export structured modules, prerequisites and lesson bodies. No student records, grades, question answers, deadlines, or source-class resource links are included. Imports create drafts in an empty class only.</p>
      <div v-if="visible.length" class="phase18-actions"><button class="btn btn-secondary" type="button" @click="downloadBlueprint" :disabled="data.modules_truncated||data.lessons_truncated">Export learning blueprint JSON</button></div>
      <div v-else class="form-grid"><label class="field">Import a blueprint JSON file<input class="input" type="file" accept=".json,application/json" :disabled="blueprintBusy" @change="chooseBlueprint"/></label><div class="phase18-actions"><button class="btn btn-secondary" type="button" :disabled="blueprintBusy||!blueprintDraft" @click="previewBlueprint">Validate on server</button><button class="btn btn-primary" type="button" :disabled="blueprintBusy||!blueprintPreview" @click="commitBlueprint">Create draft content</button></div></div>
      <p v-if="blueprintMessage" class="help" role="status">{{blueprintMessage}}</p>
      <p v-if="blueprintPreview" class="help">{{blueprintPreview.module_count}} modules · {{blueprintPreview.lesson_count}} lessons · destination empty</p>
    </section>
    <section v-if="visible.length" class="section-card" aria-label="Explore learning modules">
      <div class="phase18-flex"><div><h3>Explore course lessons</h3><p class="help">Search visible modules and lessons, filter by progress, or export your syllabus.</p></div><button class="btn btn-secondary btn-sm" type="button" @click="exportSyllabus">Export syllabus CSV</button><button class="btn btn-secondary btn-sm" type="button" @click="showSyllabus=!showSyllabus">{{showSyllabus?'Hide syllabus':'View printable syllabus'}}</button></div>
      <div v-if="showSyllabus" class="rc3a-syllabus"><h3>Course syllabus</h3><p class="help">{{instructor?'Teaching plan includes drafts.':'Currently released modules only.'}}</p><article v-for="m in visible" :key="m.module_id"><h4>{{m.title}} · {{stateLabel(m)}}</h4><p v-if="m.outcome_label">Outcome: {{m.outcome_label}}</p><ol v-if="instructor||!m.locked"><li v-for="l in m.lessons" :key="l.lesson_id">{{l.title}}</li></ol></article><button class="btn btn-secondary" type="button" @click="printSyllabus">Print page</button></div>
      <div class="form-grid form-grid-3">
        <div class="field" style="grid-column:span 2"><label for="path-search">Search modules, outcomes, and lesson text</label><input id="path-search" v-model="searchModules" class="input" type="search" maxlength="160" placeholder="Search visible course content" /></div>
        <div class="field"><label for="path-filter">Module state</label><select id="path-filter" v-model="moduleFilter" class="select"><option v-for="item in moduleChoices" :key="item.value" :value="item.value">{{item.label}}</option></select></div>
      </div><p class="help" role="status" aria-live="polite">Showing {{filteredModules.length}} of {{visible.length}} modules. This search never reveals unpublished or locked lesson bodies.</p>
    </section>
    <p v-if="!visible.length" class="notice notice-info">No published modules are available yet. Instructors can build the first module here.</p>
    <p v-if="visible.length && !filteredModules.length" class="notice notice-info">No modules match your search and filter.</p>
    <div v-for="(module,index) in filteredModules" :key="module.module_id" class="section-card phase18-module">
      <div class="phase18-flex"><div><span class="eyebrow">MODULE {{index+1}} · {{module.status}}</span><h3>{{module.title}}</h3><p class="help">{{stateLabel(module)}} · {{modulePercent(module)}}% of {{module.lessons_truncated?'returned lessons':'lessons'}} marked complete</p><p>{{module.description}}</p><p v-if="module.outcome_label" class="help">Outcome: {{module.outcome_label}}</p><p v-if="module.publish_at" class="help">Scheduled visibility: {{new Date(module.publish_at).toLocaleString()}}</p><p v-if="module.prerequisite_module_id" class="help">Prerequisite module #{{module.prerequisite_module_id}}</p></div>
        <div v-if="instructor" class="phase18-actions"><button class="btn btn-soft btn-sm" :disabled="busy" @click="updateModule(module)">Edit title</button><button class="btn btn-soft btn-sm" :disabled="busy" @click="cloneModule(module)">Copy module</button><label v-if="module.status==='DRAFT'" class="p24-schedule-field">Visible from<input :value="draftSchedule(module)" @input="scheduleDraft[module.module_id]=$event.target.value" type="datetime-local" class="input" :aria-label="`Visibility date for ${module.title}`" /></label><button v-if="module.status==='DRAFT'" class="btn btn-soft btn-sm" :disabled="busy" @click="saveSchedule(module)">Save schedule</button><button v-if="module.status==='DRAFT'" class="btn btn-primary btn-sm" :disabled="busy" @click="publish(module)">Publish</button></div>
      </div>
      <p v-if="module.lessons_truncated" class="notice notice-warning">Only part of this module is available in the current response.</p>
      <div v-if="module.locked" class="notice notice-info">Complete the prerequisite module before these lessons become available.</div>
      <div v-else-if="!module.lessons.length" class="help">No lessons in this module yet.</div>
      <div v-else class="phase18-lessons"><article v-for="(lesson,lessonIndex) in module.lessons" :key="lesson.lesson_id" class="phase18-lesson"><div class="phase18-flex"><div><strong>{{lesson.title}}</strong><div class="phase18-lesson-body"><LessonDocument :text="lesson.body||''" /></div><RouterLink v-if="pathLink(lesson.resource_path)" :to="lesson.resource_path" class="btn btn-soft btn-sm">Open related course section</RouterLink></div><div class="phase18-actions"><template v-if="instructor && module.status==='DRAFT'">
                <button class="btn btn-soft btn-sm" type="button" :disabled="busy||lessonIndex===0" :aria-label="`Move ${lesson.title} up`" @click="moveLesson(module,lessonIndex,-1)">↑</button>
                <button class="btn btn-soft btn-sm" type="button" :disabled="busy||lessonIndex===module.lessons.length-1" :aria-label="`Move ${lesson.title} down`" @click="moveLesson(module,lessonIndex,1)">↓</button>
                <button class="btn btn-soft btn-sm" type="button" :disabled="busy" @click="beginLessonEdit(lesson)">{{editLessonId===lesson.lesson_id?'Editing…':'Edit lesson'}}</button>
              </template><template v-if="instructor && visible.some(m=>m.status==='DRAFT')"><label :for="`copy-lesson-${lesson.lesson_id}`" class="help">Copy to</label><select :id="`copy-lesson-${lesson.lesson_id}`" v-model="copyTargets[lesson.lesson_id]" class="select" style="max-width:185px" :disabled="busy"><option value="">Choose draft…</option><option v-for="draft in visible.filter(m=>m.status==='DRAFT')" :key="draft.module_id" :value="draft.module_id">{{draft.title}}</option></select><button type="button" class="btn btn-soft btn-sm" :disabled="busy||!copyTargets[lesson.lesson_id]" @click="duplicateLesson(lesson,module.module_id)">Copy lesson</button></template><button v-if="isStudent" class="btn btn-sm" :class="lesson.completed?'btn-secondary':'btn-primary'" :disabled="busy" :aria-pressed="!!lesson.completed" @click="complete(lesson)">{{lesson.completed?'✓ Completed':'Mark complete'}}</button></div></div>
          <form v-if="instructor && module.status==='DRAFT' && editLessonId===lesson.lesson_id" class="p25-inline-lesson-edit" @submit.prevent="updateLesson(lesson)">
            <div class="field"><label :for="`p25-title-${lesson.lesson_id}`">Lesson title</label><input :id="`p25-title-${lesson.lesson_id}`" v-model="editLessonTitle" class="input" maxlength="160" required /></div>
            <div class="field"><label>Lesson text</label><LessonComposer v-model="editLessonBody" :disabled="busy" /></div>
            <div class="field"><label>Related course section</label><select v-model="editLessonResource" class="select"><option value="">None</option><option v-for="section in ['materials','assignments','quizzes','exams','community']" :key="section" :value="`/offerings/${offeringId}?tab=${section}`">{{section}}</option></select></div>
            <div class="phase18-actions"><button type="submit" class="btn btn-primary btn-sm" :disabled="busy||!editLessonTitle.trim()">Save lesson</button><button type="button" class="btn btn-secondary btn-sm" :disabled="busy" @click="cancelLessonEdit">Cancel</button></div>
          </form>
        </article></div>
      <div v-if="instructor && module.status==='DRAFT'" class="phase18-add-lesson">
        <button class="btn btn-soft btn-sm" type="button" @click="bulkTarget=bulkTarget===module.module_id?null:module.module_id;bulkPreview=null;bulkTitles=''">{{bulkTarget===module.module_id?'Close bulk creator':'Bulk add lessons'}}</button>
        <form v-if="bulkTarget===module.module_id" style="margin-top:10px;padding:14px" @submit.prevent="commitBulk(module.module_id)">
          <label :for="`bulk-titles-${module.module_id}`">Lesson titles (one per line, 30 maximum)</label>
          <textarea :id="`bulk-titles-${module.module_id}`" v-model="bulkTitles" class="textarea" rows="6" maxlength="4800" placeholder="Introduction&#10;Guided exercise&#10;Self-check" @input="bulkPreview=null" />
          <p class="help">Only draft lessons are created. You can edit their bodies, links, and order before publishing.</p>
          <div class="phase18-actions"><button type="button" class="btn btn-secondary btn-sm" :disabled="busy" @click="validateBulk(module.module_id)">Preview and validate</button>
          <button type="submit" class="btn btn-primary btn-sm" :disabled="busy||!bulkPreview">Create {{bulkPreview?.valid_count||0}} lessons</button></div>
          <p v-if="bulkPreview" class="help" role="status">Valid: {{bulkPreview.valid_count}} lessons · Available slots before import: {{bulkPreview.available_slots}}. Nothing has been saved yet.</p>
        </form>
      </div>
      <div v-if="instructor && module.status==='DRAFT'" class="phase18-add-lesson"><button class="btn btn-soft btn-sm" @click="selected=selected===module.module_id?null:module.module_id">{{selected===module.module_id?'Cancel':'Add lesson'}}</button>
        <form v-if="selected===module.module_id" class="form-grid" @submit.prevent="addLesson(module.module_id)"><div class="field"><label>Lesson title</label><input v-model="lessonTitle" class="input" maxlength="160" required /></div><div class="field"><label>Link to existing class section (optional)</label><select v-model="lessonResource" class="select"><option value="">None</option><option v-for="section in ['materials','assignments','quizzes','exams','community']" :key="section" :value="`/offerings/${offeringId}?tab=${section}`">{{section}}</option></select></div><div class="field full"><label>Lesson text</label><LessonComposer v-model="lessonBody" :disabled="busy" /></div><button type="submit" class="btn btn-primary" :disabled="busy||!lessonTitle.trim()">Save lesson</button></form>
      </div>
    </div>
  </template>
</section>
</template>
<style scoped>
.phase18-path{max-width:1100px}.phase18-flex{display:flex;align-items:flex-start;justify-content:space-between;gap:20px;flex-wrap:wrap}.phase18-module{margin-bottom:16px}.phase18-actions{display:flex;gap:8px;flex-wrap:wrap;align-items:center}.phase18-lessons{display:grid;gap:12px;margin-top:16px}.phase18-lesson{padding:16px;border-radius:12px;border:1px solid var(--border, #d4dae4)}.phase18-lesson-body{white-space:pre-wrap;overflow-wrap:anywhere;max-width:650px;margin:8px 0}.phase18-add-lesson{margin-top:16px}.phase18-add-lesson form{padding:14px;margin-top:12px;border:1px solid var(--border, #d4dae4);border-radius:10px}@media(max-width:700px){.phase18-flex{display:block}.phase18-actions{margin-top:12px}}
</style>

<style scoped>
.p25-inline-lesson-edit{display:grid;gap:12px;border:1px solid var(--border,#cbd5e1);border-radius:10px;padding:16px;margin:14px 0;background:var(--surface,#fff)}
</style>
