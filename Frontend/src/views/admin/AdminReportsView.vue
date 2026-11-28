<script setup>
import { computed, onMounted, onBeforeUnmount, watch, reactive, ref } from 'vue'
import InstitutionPortfolio from '../../components/InstitutionPortfolio.vue'
import AppShell from '../../components/AppShell.vue'
import SectionCard from '../../components/SectionCard.vue'
import DataTable from '../../components/DataTable.vue'
import StatCard from '../../components/StatCard.vue'
import LoadingState from '../../components/LoadingState.vue'
import BarChart from '../../components/BarChart.vue'
import CalendarMonth from '../../components/CalendarMonth.vue'
import StatusBadge from '../../components/StatusBadge.vue'
import { api } from '../../services/api.js'
import {getAuthEpoch} from '../../services/http.js'
import { displayLabel } from '../../utils/format.js'
import { toast } from '../../stores/toast.js'

const overview = ref(null)
const directoryError=ref('')
let alive=true,rosterGeneration=0,studentGeneration=0,directoryGeneration=0
onBeforeUnmount(()=>{alive=false;rosterGeneration++;studentGeneration++;directoryGeneration++})
const semesters = ref([])
const offerings = ref([])
const students = ref([])
const directorySearch=ref(''),appliedDirectorySearch=ref(''),directoryCursor=ref(null),directoryBusy=ref(false)
async function loadDirectory(more=false){
 if(more&&(directoryBusy.value||directoryCursor.value===null))return
 const token=++directoryGeneration,epoch=getAuthEpoch(),valid=()=>alive&&token===directoryGeneration&&epoch===getAuthEpoch()
 if(!more){appliedDirectorySearch.value=directorySearch.value;students.value=[];form.student_id='';directoryCursor.value=null}
 directoryBusy.value=true
 try{const params={search:appliedDirectorySearch.value};if(more)params.after_id=directoryCursor.value;const data=await api.adminManagement.reportStudentsPage(params);if(valid()){students.value=more?[...students.value,...data.items]:data.items;directoryCursor.value=data.next_cursor}}catch(e){if(valid())toast.error(e.message||'Student directory unavailable.')}finally{if(valid())directoryBusy.value=false}
}
const roster = ref(null)
const progress = ref(null)
const studentExams = ref(null)
const studentGpa = ref(null)
const loading = ref(true)
const pending = reactive({ roster:false, student:false })
const form = reactive({ offering_id:'', student_id:'', semester_id:'' })

function rows(data){return Array.isArray(data)?data:(data?.results||data?.items||[])}
const overviewChart = computed(() => overview.value ? [
  {label:'Students',value:overview.value.total_students}, {label:'Instructors',value:overview.value.total_instructors},
  {label:'Classes',value:overview.value.total_offerings}, {label:'Active enrollments',value:overview.value.active_enrollments},
  {label:'Published grades',value:overview.value.published_grades},
] : [])
const progressRows = computed(() => progress.value?.courses || [])
const progressChart = computed(() => progressRows.value.filter(c=>c.course_percentage!=null&&c.course_percentage!==''&&Number.isFinite(Number(c.course_percentage))).map(c => ({ key:c.enrollment_id, label:c.course_code, value:Number(c.course_percentage), hint:`Attendance ${c.attendance_percentage ?? '—'}%` })))
const attendanceChart = computed(() => progressRows.value.filter(c=>c.attendance_percentage!=null&&c.attendance_percentage!==''&&Number.isFinite(Number(c.attendance_percentage))).map(c => ({ key:c.enrollment_id, label:c.course_code, value:Number(c.attendance_percentage), hint:`Course ${c.course_percentage ?? '—'}%` })))
const gpaRows = computed(() => studentGpa.value?.semesters || [])
const gpaChart = computed(() => gpaRows.value.filter(s=>s.sgpa!=null&&s.sgpa!==''&&Number.isFinite(Number(s.sgpa))).map(s => ({key:s.semester_id,label:`${s.semester_name} ${s.academic_year}`,value:Number(s.sgpa)})))
const examRows = computed(() => Array.isArray(studentExams.value) ? studentExams.value : (studentExams.value?.exams || []))
const examEvents = computed(() => examRows.value.map(e => ({key:e.exam_id,date:e.exam_date,label:`${e.start_time||''} ${e.course_code||''}`.trim(),detail:`${e.course_code||''} · ${e.exam_title||'Exam'} · ${e.exam_type||''} · ${e.start_time||'—'}${e.end_time?`–${e.end_time}`:''}`})))
const selectedStudent = computed(() => students.value.find(s=>String(s.student_id)===String(form.student_id)))

watch(()=>form.offering_id,()=>{rosterGeneration++;roster.value=null;pending.roster=false},{flush:'sync'})
watch(()=>[form.student_id,form.semester_id],()=>{studentGeneration++;progress.value=null;studentExams.value=null;studentGpa.value=null;pending.student=false},{flush:'sync'})
onMounted(async () => {
  const auth=getAuthEpoch();const valid=()=>alive&&auth===getAuthEpoch()
  loading.value=true
  try {
    const result=await Promise.allSettled([api.reports.overview(),api.reports.semesters(),api.academics.offerings(1,200),loadDirectory()])
    if(!valid())return
    const values=result.map(r=>r.status==='fulfilled'?r.value:null)
    overview.value=values[0];semesters.value=values[1]||[];offerings.value=rows(values[2])
    if(result.some(r=>r.status==='rejected'))directoryError.value='Some reporting directories are unavailable. Available reports remain usable; student selection is limited to the authorized directory.'
  } finally{if(valid())loading.value=false}
})
async function loadRoster(){
  const ticket=++rosterGeneration,auth=getAuthEpoch(),id=Number(form.offering_id);const valid=()=>alive&&ticket===rosterGeneration&&auth===getAuthEpoch()&&Number(form.offering_id)===id
  pending.roster=true;roster.value=null
  try{const data=await api.reports.roster(id);if(valid())roster.value=data}catch(e){if(valid())toast.error(e.message)}finally{if(valid())pending.roster=false}
}
async function loadStudent(){
  const ticket=++studentGeneration,auth=getAuthEpoch(),id=Number(form.student_id),sem=Number(form.semester_id);const valid=()=>alive&&ticket===studentGeneration&&auth===getAuthEpoch()&&Number(form.student_id)===id&&Number(form.semester_id)===sem
  pending.student=true;progress.value=null;studentExams.value=null;studentGpa.value=null
  try{const result=await Promise.all([api.reports.progress(id,sem),api.reports.upcomingExams(id),api.gpa.student(id)]);if(valid())[progress.value,studentExams.value,studentGpa.value]=result}catch(e){if(valid())toast.error(e.message)}finally{if(valid())pending.student=false}
}
</script>

<template>
  <AppShell>
    <template #title>Administrative Reports</template>
    <div class="page-heading"><div><div class="eyebrow">Reporting</div><h1>Academic reporting center</h1><p>Select classes and students by name. Reports are rendered as structured tables, charts and calendars.</p></div></div>
    <LoadingState v-if="loading" message="Loading reporting directory…" />
    <template v-else>
      <p v-if="directoryError" role="alert" class="notice notice-error">{{directoryError}}</p>
      <div v-if="overview" class="stats-grid"><StatCard label="Total users" :value="overview.total_users" icon="U" /><StatCard label="Active users" :value="overview.active_users" icon="✓" /><StatCard label="Completed enrollments" :value="overview.completed_enrollments" icon="A" /><StatCard label="Published grades" :value="overview.published_grades" icon="G" /></div>
      <InstitutionPortfolio :semesters="semesters" />
      <SectionCard title="LMS activity overview"><BarChart :items="overviewChart" /></SectionCard>

      <SectionCard title="Offering roster report">
        <form class="form-grid" @submit.prevent="loadRoster"><div class="field"><label>Class</label><select v-model="form.offering_id" class="select" required><option value="" disabled>Select class</option><option v-for="o in offerings" :key="o.offering_id" :value="o.offering_id">{{o.course_code}} · {{o.course_name}} · Section {{o.section_code}} · {{displayLabel(o.offering_status)}}</option></select></div><div class="field" style="align-self:end"><button class="btn btn-primary" type="submit" :disabled="pending.roster">{{pending.roster?'Loading…':'Load roster'}}</button></div></form>
        <div v-if="roster" style="margin-top:18px"><div class="report-summary"><strong>{{roster.offering?.course_code}} · Section {{roster.offering?.section_code}}</strong><span>{{roster.roster_count}} student(s)</span></div><DataTable :rows="roster.students||[]" :columns="[{key:'admission_no',label:'Admission no'},{key:'student_name',label:'Student'},{key:'batch',label:'Batch'},{key:'student_status',label:'Student status'},{key:'enrollment_date',label:'Enrolled on'},{key:'enrollment_status',label:'Enrollment'}]"><template #cell-student_status="{value}"><StatusBadge :value="value" /></template><template #cell-enrollment_status="{value}"><StatusBadge :value="value" /></template></DataTable></div>
      </SectionCard>

      <SectionCard title="Student progress report">
        <form class="form-grid" @submit.prevent="loadDirectory()"><div class="field"><label for="report-directory-search">Find student by name or admission number</label><input id="report-directory-search" v-model="directorySearch" type="search" maxlength="160" class="input"/></div><div class="field" style="align-self:end"><button type="submit" class="btn btn-secondary" :disabled="directoryBusy">Search students</button><button v-if="directoryCursor!==null" type="button" class="btn btn-secondary" :disabled="directoryBusy" @click="loadDirectory(true)">Load more students</button></div></form><p class="help" role="status">{{students.length}} matching students loaded.</p>
        <form class="form-grid form-grid-3" @submit.prevent="loadStudent"><div class="field"><label>Student</label><select v-model="form.student_id" class="select" :disabled="directoryBusy" required><option value="" disabled>Select student</option><option v-for="s in students" :key="s.student_id" :value="s.student_id">{{s.student_name}} · {{s.admission_no}}</option></select></div><div class="field"><label>Semester</label><select v-model="form.semester_id" class="select" required><option value="" disabled>Select semester</option><option v-for="s in semesters" :key="s.semester_id" :value="s.semester_id">{{s.semester_name}} · {{s.academic_year}}</option></select></div><div class="field" style="align-self:end"><button class="btn btn-primary" type="submit" :disabled="pending.student">{{pending.student?'Loading…':'Load student report'}}</button></div></form>
      </SectionCard>

      <template v-if="progress || studentExams || studentGpa">
        <div class="page-heading compact-heading"><div><div class="eyebrow">Selected student</div><h2>{{selectedStudent?.student_name || progress?.student?.student_name}}</h2><p>{{progress?.semester?.semester_name}} · {{progress?.semester?.academic_year}}</p></div></div>
        <div class="stats-grid"><StatCard label="SGPA" :value="progress?.sgpa ?? '—'" icon="S" /><StatCard label="CGPA" :value="progress?.cgpa ?? studentGpa?.cgpa ?? '—'" icon="C" /><StatCard label="Courses" :value="progress?.course_count ?? 0" icon="▦" /><StatCard label="Upcoming exams" :value="examRows.length" icon="◷" /></div>
        <div class="grid grid-2"><SectionCard title="Course performance"><BarChart :items="progressChart" :max="100" suffix="%" /></SectionCard><SectionCard title="Attendance by course"><BarChart :items="attendanceChart" :max="100" suffix="%" /></SectionCard></div>
        <SectionCard title="Course progress"><DataTable :rows="progressRows" :columns="[{key:'course_code',label:'Course'},{key:'course_name',label:'Name'},{key:'credits',label:'Credits'},{key:'course_percentage',label:'Course %'},{key:'attendance_percentage',label:'Attendance %'},{key:'grade_code',label:'Grade'},{key:'grade_point',label:'Point'},{key:'enrollment_status',label:'Enrollment'}]"><template #cell-enrollment_status="{value}"><StatusBadge :value="value" /></template></DataTable></SectionCard>
        <div class="grid grid-2"><SectionCard title="SGPA history"><BarChart :items="gpaChart" :max="10" /></SectionCard><SectionCard title="GPA semesters"><DataTable :rows="gpaRows" :columns="[{key:'semester_name',label:'Semester'},{key:'academic_year',label:'Academic year'},{key:'sgpa',label:'SGPA'},{key:'graded_course_count',label:'Courses'},{key:'graded_credits',label:'Credits'},{key:'verification',label:'Verification'}]"><template #cell-verification="{value}"><StatusBadge :value="value" /></template></DataTable></SectionCard></div>
        <div class="grid grid-2 calendar-table-grid"><CalendarMonth :events="examEvents" title="Student exam calendar" /><SectionCard title="Upcoming exams"><DataTable :rows="examRows" :columns="[{key:'course_code',label:'Course'},{key:'course_name',label:'Course name'},{key:'exam_title',label:'Exam'},{key:'exam_type',label:'Type'},{key:'exam_date',label:'Date'},{key:'start_time',label:'Start'},{key:'end_time',label:'End'}]" /></SectionCard></div>
      </template>
    </template>
  </AppShell>
</template>
