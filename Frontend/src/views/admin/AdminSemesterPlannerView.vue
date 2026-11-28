<script setup>
import { ref, computed, onMounted, watch, onBeforeUnmount } from 'vue'
import AppShell from '../../components/AppShell.vue'
import StudentClashPreview from '../../components/university/StudentClashPreview.vue'
import { api } from '../../services/api.js'
import { filteredOfferings, localRollover, enrollPct, planCsv, safeCsvCell, previewSlot } from '../../utils/semesterPlanning.js'

import { getAuthEpoch } from '../../services/http.js'
const candidate=ref(''),day=ref('MONDAY'),start=ref('09:00'),end=ref('10:00')
const simulation=computed(()=>previewSlot(report.value?.offerings||[],candidate.value,day.value,start.value,end.value))
const busy = ref(false)
const error = ref('')
const report = ref(null)
const selected = ref('')
const source = ref('')
const target = ref('')
const query = ref('')
const issuesOnly = ref(false)
const mode = ref('overview')
const terms = computed(() => report.value?.semesters || [])
const classes = computed(() => filteredOfferings(report.value?.offerings || [], selected.value, query.value, issuesOnly.value, report.value?.findings || []))
const termFindings = computed(() => {
  const ids = new Set((report.value?.offerings || []).filter(o => Number(o.semester_id) === Number(selected.value)).map(o=>Number(o.offering_id)))
  return (report.value?.findings || []).filter(f=>(f.offering_ids||[]).some(id=>ids.has(Number(id))))
})
const plan = computed(() => localRollover(report.value?.offerings || [], source.value, target.value, terms.value))
const activeTerm = computed(() => terms.value.find(t=>String(t.semester_id) === String(selected.value)))
const statusCounts = computed(() => {
  const items = (report.value?.offerings || []).filter(o => Number(o.semester_id) === Number(selected.value))
  return {offerings:items.length,enrolled:items.reduce((s,o)=>s+Number(o.enrolled_count || 0),0),
    waitlisted:items.reduce((s,o)=>s+Number(o.waitlisted_count || 0),0),
    open:items.filter(o=>o.offering_status==='OPEN').length}
})
let generation=0;onBeforeUnmount(()=>{generation++});watch(selected,()=>{candidate.value=''})
async function refresh() {
  const g=++generation,epoch=getAuthEpoch(),current=()=>g===generation&&epoch===getAuthEpoch()
  busy.value=true;error.value='';report.value=null;candidate.value=''
  try {
    const d=await api.adminManagement.semesterPlanner()
    if(!d?.read_only || !Array.isArray(d?.semesters) || !Array.isArray(d?.offerings)) throw new Error('Unexpected planner response')
    if(!current())return
    report.value=d
    if(!terms.value.some(t=>String(t.semester_id)===String(selected.value))) selected.value=String(terms.value[0]?.semester_id ?? '')
    if(!terms.value.some(t=>String(t.semester_id)===String(source.value))) source.value=String(terms.value[1]?.semester_id ?? terms.value[0]?.semester_id ?? '')
    if(!terms.value.some(t=>String(t.semester_id)===String(target.value))) target.value=String(terms.value[0]?.semester_id ?? '')
  } catch(e) {if(!current())return;error.value='Unable to load semester planner: '+(e?.message || 'request failed');report.value=null}
  finally {if(current())busy.value=false}
}
function download(name, contents, mime='text/csv;charset=utf-8') {
  const url=URL.createObjectURL(new Blob([contents],{type:mime}));const a=document.createElement('a');a.href=url;a.download=name;a.click();URL.revokeObjectURL(url)
}
function exportPlan(){download('edusphere-rollover-review.csv',planCsv(plan.value))}
function exportInventory(){
  const cols=['course_code','section_code','slot_day','start_time','end_time','capacity','enrolled_count','waitlisted_count','instructor_names','offering_status']
  const content='\uFEFF'+cols.map(safeCsvCell).join(',')+'\r\n'+classes.value.map(r=>cols.map(k=>safeCsvCell(Array.isArray(r[k])?r[k].join('; '):r[k])).join(',')).join('\r\n')+'\r\n'
  download('edusphere-semester-inventory.csv',content)
}
onMounted(refresh)
</script>
<template>
  <AppShell>
    <template #title>Semester planning</template>
    <div class="page-heading">
      <div><div class="eyebrow">ADMINISTRATION / REVIEW ONLY</div><h1>Semester planning center</h1><p>Review teaching coverage, course capacity, timetable clashes and next-term offerings before making changes.</p></div>
      <div class="page-actions"><button class="btn btn-soft" type="button" :disabled="busy" @click="refresh">{{busy?'Loading…':'Refresh inventory'}}</button><RouterLink class="btn btn-soft" to="/admin/management">Academic setup</RouterLink></div>
    </div>
    <p class="term-alert" role="status"><strong>No database changes:</strong> this is a read-only planning tool. Rollover exports are proposals, not create/import commands. Students, enrollments, grades and materials are never copied.</p>
    <p v-if="error" role="alert" class="notice notice-error">{{error}}</p>
    <p v-if="busy" role="status">Loading authorized academic inventory…</p>
    <template v-if="report">
      <div class="term-tabs"><button type="button" :class="{active:mode==='overview'}" @click="mode='overview'">Semester overview</button><button type="button" :class="{active:mode==='rollover'}" @click="mode='rollover'">Rollover preview</button></div>
      <section v-if="mode==='overview'" class="term-panel">
        <div class="term-controls"><label>Semester<select v-model="selected" class="select"><option v-for="t in terms" :key="t.semester_id" :value="String(t.semester_id)">{{t.semester_name}} · {{t.academic_year}}</option></select></label>
          <label>Search course, section or instructor<input v-model="query" type="search" class="input" placeholder="Find an offering" /></label>
          <label class="term-check"><input v-model="issuesOnly" type="checkbox" /> Only offerings with warnings</label>
          <button class="btn btn-soft" type="button" :disabled="!classes.length" @click="exportInventory">Export filtered CSV</button></div>
        <p v-if="activeTerm" class="term-muted">{{activeTerm.semester_start_date}} to {{activeTerm.semester_end_date}} · {{activeTerm.academic_year}}</p>
        <div class="term-stats"><div v-for="[name,n] in Object.entries(statusCounts)" :key="name" class="term-stat"><small>{{name}}</small><strong>{{n}}</strong></div><div class="term-stat"><small>Warnings</small><strong>{{termFindings.length}}</strong></div></div>
        <h2>Teaching and timetable alerts</h2><div v-if="!termFindings.length" class="term-muted">No schedule or capacity issues detected in this semester's stored slots. Room conflicts and student schedule conflicts are not checked.</div>
        <div v-for="(f,i) in termFindings" :key="`${i}:${f.kind}`" class="term-warning"><strong>{{f.kind.replaceAll('_',' ')}}</strong> · Offering {{f.offering_ids.join(' & ')}} · {{f.detail}}</div>
        <h2>Try a proposed weekly slot</h2><p class="term-muted">Advisory simulation against all loaded offerings in this semester, including those hidden by filters. No writes; room and student conflicts are not checked.</p><div class="term-controls"><label>Offering<select v-model="candidate"><option value="">Choose offering</option><option v-for="o in (report.offerings||[]).filter(o=>String(o.semester_id)===String(selected)&&['OPEN','PLANNED'].includes(o.offering_status))" :key="o.offering_id" :value="String(o.offering_id)">{{o.course_code}} · {{o.section_code}}</option></select></label><label>Day<select v-model="day"><option v-for="d in ['MONDAY','TUESDAY','WEDNESDAY','THURSDAY','FRIDAY','SATURDAY','SUNDAY']" :key="d">{{d}}</option></select></label><label>Start<input type="time" v-model="start"></label><label>End<input type="time" v-model="end"></label></div><div v-if="simulation" class="term-warning" role="status">{{simulation.clashes.length}} detected clashes · {{simulation.unknown.length}} related offerings with unknown slots. <span v-if="!simulation.has_instructor">No assigned instructor; coverage cannot be established.</span><p v-for="f in simulation.clashes" :key="f.offering_id">{{f.kind}} · Offering {{f.offering_id}}</p><p v-if="simulation.unknown.length">Review missing slots: {{simulation.unknown.join(', ')}}</p></div><p v-else-if="candidate" class="term-muted">Enter a valid ordered time range.</p><StudentClashPreview :semester="selected" :candidate="candidate" :day="day" :start="start" :end="end" :valid-proposal="!!simulation"/>
        <div class="term-scroll"><table class="term-table"><thead><tr><th>Course</th><th>Section</th><th>Stored slot</th><th>Instructor(s)</th><th>Enrolled / capacity</th><th>Waitlist</th><th>Status</th></tr></thead><tbody>
          <tr v-for="o in classes" :key="o.offering_id"><td><strong>{{o.course_code}}</strong><small>{{o.course_name}}</small></td><td>{{o.section_code}}</td><td>{{o.slot_day || 'Not set'}} {{o.start_time||''}} {{o.end_time?'– '+o.end_time:''}}</td><td>{{o.instructor_names?.join(', ')||'Unassigned'}}</td><td><strong>{{o.enrolled_count}} / {{o.capacity}}</strong><small>{{enrollPct(o)===null?'Unknown':enrollPct(o)+'% filled'}}</small></td><td>{{o.waitlisted_count}}</td><td>{{o.offering_status}}</td></tr>
        </tbody></table><p v-if="!classes.length" class="term-muted">No matching offerings.</p></div>
      </section>
      <section v-else class="term-panel">
        <h2>Next-semester offering proposal</h2><p class="term-muted">Select two different existing semesters. This tool checks course/section matches in the target and flags missing source schedules; it does not create classes or move existing students.</p>
        <div class="term-controls"><label>Copy planning metadata from<select v-model="source" class="select"><option v-for="t in terms" :key="t.semester_id" :value="String(t.semester_id)">{{t.semester_name}} · {{t.academic_year}}</option></select></label>
          <label>Review against target semester<select v-model="target" class="select"><option v-for="t in terms" :key="t.semester_id" :value="String(t.semester_id)">{{t.semester_name}} · {{t.academic_year}}</option></select></label>
          <button class="btn btn-primary" type="button" :disabled="!plan.length || source===target" @click="exportPlan">Download review CSV</button></div>
        <div v-if="source===target" class="term-warning">Choose a different destination semester to generate a preview.</div>
        <p class="term-muted">{{plan.length}} candidate offering(s); {{plan.filter(p=>p.review_status==='ALREADY_PRESENT').length}} matching course sections already exist in the target.</p>
        <div class="term-scroll"><table class="term-table"><thead><tr><th>Course</th><th>Section</th><th>Suggested schedule</th><th>Capacity</th><th>Review status</th></tr></thead><tbody><tr v-for="p in plan" :key="p.source_offering_id"><td>{{p.course_code}} · {{p.course_name}}</td><td>{{p.section_code}}</td><td>{{p.slot_day||'Missing'}} {{p.start_time}}–{{p.end_time}}</td><td>{{p.capacity}}</td><td>{{p.review_status.replaceAll('_',' ')}}</td></tr></tbody></table></div>
        <p class="term-alert"><strong>Manual review required:</strong> exported instructor IDs are suggestions only. Verify staff availability, semester dates, course capacity and all enrollment policies in Academic setup before creating any new offering.</p>
      </section>
      <p class="term-muted">Snapshot checked {{report.checked_at_utc}}. {{report.limitations}}</p>
    </template>
  </AppShell>
</template>
<style scoped>
.term-alert{padding:1rem;border-radius:.7rem;background:var(--surface-subtle,#edf5f3);color:var(--text,#15283d);border:1px solid var(--border,#cbd5df);line-height:1.5}.term-tabs{display:flex;gap:.6rem;margin:1rem 0}.term-tabs button{border:1px solid var(--border,#cbd5df);background:var(--surface,#fff);color:var(--text,#24364c);border-radius:.6rem;padding:.7rem 1rem;cursor:pointer;font-weight:600}.term-tabs button.active{background:#285c89;color:#fff}.term-tabs button:focus-visible,.term-controls button:focus-visible{outline:3px solid #e4a64a;outline-offset:2px}.term-panel{border:1px solid var(--border,#cbd5df);border-radius:.8rem;padding:1.1rem;background:var(--surface,#fff)}.term-panel h2{font-size:1.05rem;margin:1.3rem 0 .8rem}.term-controls{display:flex;flex-wrap:wrap;align-items:end;gap:1rem}.term-controls label{min-width:180px;flex:1;display:grid;gap:.4rem;font-weight:600;font-size:.86rem}.term-controls .term-check{display:flex;align-items:center;flex:0 1 auto;min-width:0}.term-stats{display:grid;grid-template-columns:repeat(5,minmax(0,1fr));gap:.7rem;margin:1rem 0}.term-stat{border:1px solid var(--border,#cbd5df);border-radius:.65rem;padding:.85rem;display:grid;gap:.35rem}.term-stat small{text-transform:capitalize;color:var(--text-secondary,#65758a)}.term-stat strong{font-size:1.35rem}.term-muted{color:var(--text-secondary,#65758a);line-height:1.5;font-size:.86rem}.term-warning{padding:.68rem .85rem;background:var(--surface-subtle,#f5f7fb);border-left:3px solid #ce8a21;margin:.4rem 0;font-size:.86rem;overflow-wrap:anywhere}.term-scroll{overflow-x:auto;margin-top:1rem}.term-table{border-collapse:collapse;width:100%;min-width:800px;font-size:.85rem}.term-table th,.term-table td{text-align:left;padding:.72rem;border-bottom:1px solid var(--border,#d8dee5);vertical-align:top}.term-table th{background:var(--surface-subtle,#f5f7fb)}.term-table td small{display:block;font-size:.76rem;color:var(--text-secondary,#65758a);margin-top:.2rem}@media(max-width:900px){.term-stats{grid-template-columns:repeat(2,minmax(0,1fr))}.term-panel{padding:.7rem}}
</style>
