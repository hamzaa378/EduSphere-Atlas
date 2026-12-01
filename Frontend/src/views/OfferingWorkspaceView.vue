<script setup>
import { defineAsyncComponent, computed, onMounted, onUnmounted, ref, watch } from 'vue'
import { getAuthEpoch } from '../services/http.js'
import CourseDeliveryReadiness from '../components/workspace/CourseDeliveryReadiness.vue'
import { useRoute, useRouter } from 'vue-router'
import AppShell from '../components/AppShell.vue'
import StatusBadge from '../components/StatusBadge.vue'
import EmptyState from '../components/EmptyState.vue'
import LoadingState from '../components/LoadingState.vue'
import WorkspaceTabLoadError from '../components/workspace/WorkspaceTabLoadError.vue'
const lazyTab=loader=>defineAsyncComponent({loader,loadingComponent:LoadingState,errorComponent:WorkspaceTabLoadError,delay:150,timeout:30000,onError(error,retry,fail,attempts){if(attempts===1)retry();else fail()}})
import WorkspaceOverviewTab from '../components/workspace/WorkspaceOverviewTab.vue'
const WorkspaceInsightsTab=lazyTab(()=>import('../components/workspace/WorkspaceInsightsTab.vue'))
import WorkspaceMaterialsTab from '../components/workspace/WorkspaceMaterialsTab.vue'
import WorkspaceAnnouncementsTab from '../components/workspace/WorkspaceAnnouncementsTab.vue'
const WorkspaceCommunityTab=lazyTab(()=>import('../components/workspace/WorkspaceCommunityTab.vue'))
const WorkspaceLearningPathTab=lazyTab(()=>import('../components/workspace/WorkspaceLearningPathTab.vue'))
import WorkspaceSessionsTab from '../components/workspace/WorkspaceSessionsTab.vue'
const WorkspaceAssignmentsTab=lazyTab(()=>import('../components/workspace/WorkspaceAssignmentsTab.vue'))
const WorkspaceQuizzesTab=lazyTab(()=>import('../components/workspace/WorkspaceQuizzesTab.vue'))
import WorkspaceExamsTab from '../components/workspace/WorkspaceExamsTab.vue'
import WorkspaceAttendanceTab from '../components/workspace/WorkspaceAttendanceTab.vue'
const WorkspaceRosterGradingTab=lazyTab(()=>import('../components/workspace/WorkspaceRosterGradingTab.vue'))
const WorkspaceSchemeEditorTab=lazyTab(()=>import('../components/workspace/WorkspaceSchemeEditorTab.vue'))
const WorkspaceAttendanceReview=lazyTab(()=>import('../components/workspace/WorkspaceAttendanceReview.vue'))
const WorkspaceRecordAttendanceTab=lazyTab(()=>import('../components/workspace/WorkspaceRecordAttendanceTab.vue'))
import { api } from '../services/api.js'
import { displayLabel } from '../utils/format.js'
import { auth } from '../stores/auth.js'
import { createCourseSectionLoader, plannedCourseSections, requiredCourseSections } from '../utils/courseSectionLoader.js'
import { rememberCourse } from '../utils/learningWorkspace.js'
import StudioCourseNotes from '../components/StudioCourseNotes.vue'
import StudioCourseControlCenter from '../components/StudioCourseControlCenter.vue'
import StudioTopicProgress from '../components/StudioTopicProgress.vue'

const route = useRoute()
const router = useRouter()
const offeringId = computed(() => Number(route.params.offeringId))
const role = computed(() => auth.state.user?.role)
const isStudent = computed(() => role.value === 'STUDENT')
const isInstructor = computed(() => role.value === 'INSTRUCTOR')
const isAdmin = computed(() => role.value === 'ADMIN')

const offering = ref(null)
const grading = ref(null)
const materials = ref([])
const announcements = ref([])
const sessions = ref([])
const exams = ref([])
const assignments = ref([])
const quizzes = ref([])
const roster = ref([])
const attendance = ref([])
const accessLimited = ref(false)
const error = ref('')
const loading = ref(true)
const sectionState=ref({}), sectionErrors=ref({})
const partialErrors=computed(()=>Object.entries(sectionErrors.value).map(([label,message])=>`${label}: ${message}`))
const unavailableSections=computed(()=>['Assignments','Quizzes','Materials'].filter(label=>sectionState.value[label]!=='ready'))
const pendingSections=computed(()=>['Assignments','Quizzes','Materials'].filter(label=>sectionState.value[label]==='loading'||!sectionState.value[label]))
const requiredSections=computed(()=>requiredCourseSections(activeTab.value,role.value))
const panelFailed=computed(()=>requiredSections.value.some(label=>sectionState.value[label]==='error'))
const panelLoading=computed(()=>requiredSections.value.some(label=>sectionState.value[label]!=='ready'))
let controller=null, sectionLoader=null
const activeTab = ref('overview')
const loadVersion=ref(0)

const tabs = computed(() => {
  const list = [
    ['overview','Overview','◈'], ['path','Learning path','↗'], ['materials','Materials','▤'], ['announcements','Updates','◉'], ['community','Community','♧'],
    ['sessions','Sessions','◷'], ['assignments','Assignments','✎'], ['quizzes','Quizzes','◇'], ['exams','Exams','▣'],
  ]
  if (isStudent.value) list.push(['attendance','My attendance','◎'])
  if (isInstructor.value || isAdmin.value) list.push(['insights','Insights & integrity','◉'], ['roster','Roster & grading','▦'], ['scheme','Grading scheme','⚙'], ['record-attendance','Record attendance','✓'], ['attendance-review','Attendance review','◎'])
  return list
})
function setTab(tab) {
  if(!tabs.value.some(t=>t[0]===tab)) return
  activeTab.value=tab
  const query={...route.query,tab}
  if(tab!=='assignments'){delete query.assignment;delete query.review_assignment}
  router.replace({query})
}
function tabKeydown(event,index){
  let next=index
  if(event.key==='ArrowRight') next=(index+1)%tabs.value.length
  else if(event.key==='ArrowLeft') next=(index+tabs.value.length-1)%tabs.value.length
  else if(event.key==='Home') next=0
  else if(event.key==='End') next=tabs.value.length-1
  else return
  event.preventDefault()
  setTab(tabs.value[next][0])
  event.currentTarget.parentElement?.querySelectorAll('[role=tab]')?.[next]?.focus()
}
const components = computed(() => grading.value?.components || [])
function unconfigured(c, childKey) {
  const child = c?.[childKey]
  if (child !== null && child !== undefined && child !== '') return false
  return String(c?.configured || 'N').toUpperCase() !== 'Y'
}
const assignmentComponents = computed(() => components.value.filter((c) => c.component_type === 'ASSIGNMENT' && unconfigured(c, 'assignment_id')))
const quizComponents = computed(() => components.value.filter((c) => c.component_type === 'QUIZ' && unconfigured(c, 'quiz_id')))
const examComponents = computed(() => components.value.filter((c) => c.component_type === 'EXAM' && unconfigured(c, 'exam_id')))
const offeringStatus = computed(() => String(offering.value?.offering_status || '').toUpperCase())
const creationAllowed = computed(() => ['PLANNED','OPEN'].includes(offeringStatus.value))
const studentSubmissionAllowed = computed(() => offeringStatus.value === 'OPEN')
const displayClassStatus = computed(() => displayLabel(offeringStatus.value))
const lifecycleBlockedMessage = computed(() => creationAllowed.value ? '' : `New teaching content cannot be created while this class is ${displayClassStatus.value || 'not active'}. Existing content and grading remain available.`)
const submissionBlockedMessage = computed(() => studentSubmissionAllowed.value ? '' : `New assignment submissions are unavailable because this class is ${displayClassStatus.value || 'not open'}. Existing submissions and results remain visible.`)
function rows(data) { return Array.isArray(data) ? data : (data?.results || data?.items || []) }

function loadSections(retry=false) {
  if (!sectionLoader) return
  for(const label of plannedCourseSections(activeTab.value,role.value)) void sectionLoader.ensure(label,retry)
}
function retrySections(){
  if(!sectionLoader)return
  for(const label of Object.keys(sectionErrors.value)) void sectionLoader.ensure(label,true)
  loadSections(true)
}
async function load() {
  const ticket=++loadVersion.value, id=offeringId.value, epoch=getAuthEpoch()
  controller?.abort(); controller=new AbortController(); sectionLoader=null
  const signal=controller.signal
  const current=()=>ticket===loadVersion.value&&id===offeringId.value&&epoch===getAuthEpoch()&&!signal.aborted
  loading.value=true; error.value=''; accessLimited.value=false; sectionState.value={};sectionErrors.value={}
  offering.value=null; grading.value=null; materials.value=[]; announcements.value=[]; sessions.value=[]; exams.value=[]; assignments.value=[]; quizzes.value=[]; roster.value=[]; attendance.value=[]
  if(!auth.state.user){loading.value=false;return}
  try {
    const nextOffering=await api.academics.offering(id,signal)
    if(!current())return
    let nextGrading
    try { nextGrading=await api.academics.grading(id,signal) }
    catch(e){if(!current())return;if(e.status===403&&isStudent.value){accessLimited.value=true;return}throw e}
    if(!current())return
    const fetchers={
      Materials:s=>api.materials.list(id,s), Announcements:s=>api.announcements.list(id,s),
      Sessions:s=>api.attendance.sessions(id,s), Exams:s=>api.exams.list(id,s),
      Assignments:s=>api.assignments.listOffering(id,s), Quizzes:s=>api.quizzes.listOffering(id,s),
    }
    if(isStudent.value)fetchers.Attendance=s=>api.attendance.myOffering(id,s)
    if(isInstructor.value||isAdmin.value)fetchers.Roster=s=>api.academics.roster(id,s)
    const targets={Materials:materials,Announcements:announcements,Sessions:sessions,Exams:exams,Assignments:assignments,Quizzes:quizzes,Attendance:attendance,Roster:roster}
    sectionLoader=createCourseSectionLoader({fetchers,current,signal,
      onState(label,state,cause){
        sectionState.value[label]=state
        if(state==='error')sectionErrors.value[label]=cause?.message||'Unable to load'
        else delete sectionErrors.value[label]
      },
      onValue(label,value){targets[label].value=label==='Roster'?(value?.students||[]):rows(value)},
    })
    offering.value=nextOffering;grading.value=nextGrading
    rememberCourse(auth.state.user?.username,offering.value)
    loadSections()
  }catch(e){if(current())error.value=e.message}finally{if(current())loading.value=false}
}
function syncTab(){const tab=String(route.query.tab||'overview');activeTab.value=tabs.value.some(t=>t[0]===tab)?tab:'overview'}
onMounted(()=>{syncTab();load()})
watch([offeringId,()=>auth.state.user],()=>{syncTab();load()},{flush:'sync'})
onUnmounted(()=>{loadVersion.value++;controller?.abort();sectionLoader=null})
watch(activeTab,()=>loadSections())
watch(()=>route.query.tab,syncTab)
</script>

<template>
  <AppShell>
    <template #title>{{ offering?.course_code || 'Class' }} Workspace</template>
    <div v-if="error" class="notice notice-error" role="alert">{{ error }} <button type="button" class="btn btn-soft btn-sm" @click="load">Try again</button></div>
    <LoadingState v-else-if="loading" message="Loading class workspace…" />
    <div v-else-if="accessLimited" class="section-card">
      <EmptyState title="Enrollment required" message="You can view the catalog entry, but class workspace data is available only after enrollment."><RouterLink class="btn btn-primary" to="/catalog">Back to catalog</RouterLink></EmptyState>
    </div>
    <template v-else-if="grading && offering">
      <StudioCourseControlCenter :offering="offering" :assignments="assignments" :quizzes="quizzes" :materials="materials" :announcements="announcements" :unavailable-sections="unavailableSections" :pending-sections="pendingSections" :is-student="isStudent" :is-instructor="isInstructor" @navigate="setTab" />
      <div v-if="partialErrors.length" class="atlas-retry-banner" role="status"><div><strong>Some course sections couldn't load.</strong><p>{{partialErrors.join(' · ')}}</p></div><button class="btn btn-soft btn-sm" type="button" @click="retrySections">Retry loading</button></div>
      <div class="atlas-tabs-header"><div><span class="atlas-overline">NAVIGATE THE CLASS</span><h2>Course workspace</h2></div><span class="atlas-tab-count">{{tabs.length}} sections</span></div>
      <div class="tabs atlas-workspace-tabs" role="tablist" aria-label="Course sections"><button v-for="(tab,index) in tabs" :key="tab[0]" :id="`atlas-tab-${tab[0]}`" type="button" role="tab" :aria-selected="activeTab===tab[0]" aria-controls="atlas-course-panel" :tabindex="activeTab===tab[0]?0:-1" :class="['tab',{active:activeTab===tab[0]}]" @keydown="tabKeydown($event,index)" @click="setTab(tab[0])"><span class="atlas-tab-icon" aria-hidden="true">{{tab[2]}}</span>{{tab[1]}}</button></div>

      <div id="atlas-course-panel" role="tabpanel" :aria-labelledby="`atlas-tab-${activeTab}`" tabindex="0" class="atlas-course-panel">
      <div v-if="panelFailed" class="notice notice-error" role="alert">This section could not load. <button type="button" class="btn btn-soft btn-sm" @click="retrySections">Retry section</button></div>
      <LoadingState v-else-if="panelLoading" message="Loading course section…" />
      <template v-else-if="activeTab==='overview'">
        <WorkspaceOverviewTab :offering="offering" :grading="grading" :components="components" />
        <CourseDeliveryReadiness v-if="isInstructor||isAdmin" :offering-id="offeringId" />
        <StudioTopicProgress v-if="isStudent" :offering-id="offeringId" />
        <StudioCourseNotes :offering-id="offeringId" :course-name="offering.course_name" />
      </template>
      <WorkspaceLearningPathTab v-else-if="activeTab==='path'" :offering-id="offeringId" :is-student="isStudent" :is-instructor="isInstructor" />
      <WorkspaceInsightsTab v-else-if="activeTab==='insights' && (isInstructor||isAdmin)" :offering-id="offeringId" />
      <WorkspaceMaterialsTab v-else-if="activeTab==='materials'" :offering-id="offeringId" :materials="materials" :can-create="isInstructor&&creationAllowed" :blocked-message="isInstructor?lifecycleBlockedMessage:''" @refresh="load" />
      <WorkspaceCommunityTab v-else-if="activeTab==='community'" :offering-id="offeringId" :assignments="assignments" :roster="roster" />
      <WorkspaceAnnouncementsTab v-else-if="activeTab==='announcements'" :offering-id="offeringId" :announcements="announcements" :can-create="(isInstructor||isAdmin)&&creationAllowed" :blocked-message="(isInstructor||isAdmin)?lifecycleBlockedMessage:''" @refresh="load" />
      <WorkspaceSessionsTab v-else-if="activeTab==='sessions'" :offering-id="offeringId" :sessions="sessions" :can-create="(isInstructor||isAdmin)&&creationAllowed" :blocked-message="(isInstructor||isAdmin)?lifecycleBlockedMessage:''" @refresh="load" />
      <WorkspaceAssignmentsTab v-else-if="activeTab==='assignments'" :assignments="assignments" :assignment-components="assignmentComponents" :offering-id="offeringId" :roster="roster" :is-instructor="isInstructor" :is-student="isStudent" :can-create="creationAllowed" :can-submit="studentSubmissionAllowed" :create-blocked-message="lifecycleBlockedMessage" :submit-blocked-message="submissionBlockedMessage" @refresh="load" />
      <WorkspaceQuizzesTab v-else-if="activeTab==='quizzes'" :quizzes="quizzes" :quiz-components="quizComponents" :offering-id="offeringId" :is-instructor="isInstructor" :is-student="isStudent" :can-create="creationAllowed" :create-blocked-message="lifecycleBlockedMessage" @refresh="load" />
      <WorkspaceExamsTab v-else-if="activeTab==='exams'" :exams="exams" :exam-components="examComponents" :can-create="(isInstructor||isAdmin)&&creationAllowed" :blocked-message="(isInstructor||isAdmin)?lifecycleBlockedMessage:''" @refresh="load" />
      <WorkspaceAttendanceTab v-else-if="activeTab==='attendance'" :attendance="attendance" />
      <WorkspaceSchemeEditorTab v-else-if="activeTab==='scheme'" :offering-id="offeringId" @refresh="load" />
      <WorkspaceRosterGradingTab v-else-if="activeTab==='roster'" :components="components" :roster="roster" :assignments="assignments" @refresh="load" />
      <WorkspaceAttendanceReview v-else-if="activeTab==='attendance-review' && (isInstructor||isAdmin)" :offering-id="offeringId" />
      <WorkspaceRecordAttendanceTab v-else-if="activeTab==='record-attendance'" :sessions="sessions" :roster="roster" :can-record="creationAllowed" :blocked-message="lifecycleBlockedMessage" @refresh="load" />
      </div>
    </template>
  </AppShell>
</template>
