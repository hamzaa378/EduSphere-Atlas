<script setup>
import { computed, ref, watch } from 'vue'
import { analyticsCsv, analyticsRows, assessmentColumns, assessmentFollowupRows, assessmentFollowupOptions } from '../../utils/assessmentAnalytics.js'
import DataTable from '../DataTable.vue'
import SectionCard from '../SectionCard.vue'
const props=defineProps({report:{type:Object,required:true}})
const section=ref('assignments'), kind=ref('ALL'), followup=ref('ALL')
const scopedRows=computed(()=>analyticsRows(props.report,section.value,kind.value))
const rows=computed(()=>assessmentFollowupRows(scopedRows.value,section.value,followup.value))
watch(section,()=>{followup.value='ALL'},{flush:'sync'})
const columns=computed(()=>assessmentColumns[section.value].map(([key,label])=>({key,label})))
watch(()=>props.report.offering_id,()=>{section.value='assignments';kind.value='ALL';followup.value='ALL'})
function download(){
  const csv=analyticsCsv(props.report,section.value,rows.value,{kind:kind.value,followup:followup.value})
  const url=URL.createObjectURL(new Blob([csv],{type:'text/csv;charset=utf-8'}))
  const a=document.createElement('a');a.href=url;a.download=`course-${props.report.offering_id}-${section.value}.csv`;a.click();setTimeout(()=>URL.revokeObjectURL(url),1000)
}
const pct=v=>v==null?'—':`${Number(v).toFixed(1)}%`
</script>
<template>
  <SectionCard title="Assessment performance and participation" subtitle="Read-only course reports · Assignment participation and recorded quiz scores">
    <div class="toolbar" style="flex-wrap:wrap">
      <label>Report <select v-model="section" class="select"><option value="assignments">Assignment participation</option><option value="quizzes">Quiz score distribution</option><option value="questions">Question difficulty</option></select></label>
      <label>Scope <select v-model="kind" class="select"><option value="ALL">All</option><option value="GRADED">Graded</option><option value="PRACTICE">Practice</option></select></label>
      <label>Follow-up <select v-model="followup" class="select"><option value="ALL">All records</option><option :value="assessmentFollowupOptions[section][0]">{{assessmentFollowupOptions[section][1]}}</option></select></label>
      <button type="button" class="btn btn-secondary btn-sm" :disabled="!rows.length" @click="download">Export selected scope (CSV)</button>
    </div>
    <p class="muted">{{rows.length}} of {{scopedRows.length}} loaded records in this scope. Export includes the selected scope and follow-up filter, regardless of table search or page.</p>
    <p v-if="report.truncated?.[section]" class="notice notice-info" role="status">Partial report: only {{report.limit}} records included. Do not interpret this as a complete course report.</p>
    <p v-if="followup!=='ALL'" class="muted">Follow-up suggestions are based on returned records only; missing submissions are not necessarily overdue, missing scores may be awaiting evaluation, and low observed means are not evidence of intrinsic difficulty.</p>
    <p v-if="section==='quizzes'" class="muted">Score bands: 0–&lt;25%, 25–&lt;50%, 50–&lt;75%, 75–100%. Attempts with no recorded score are not in the bands.</p>
    <p v-if="section==='questions'" class="muted">Mean percentage and full-credit rate describe observed scored responses, not intrinsic difficulty. Retakes and provisional scores are included.</p>
    <DataTable :key="section" :rows="rows" :columns="columns" :page-size="10" empty="No records in this report scope.">
      <template #cell-participation_percent="{value}">{{pct(value)}}</template>
      <template #cell-mean_percent="{value,row}">{{row.scored===0?'No recorded scores':row.suppressed?'Small cohort hidden':pct(value)}}</template>
      <template #cell-full_credit_percent="{value,row}">{{row.suppressed?'Small cohort hidden':pct(value)}}</template>
      <template #cell-bands="{value}">
        <div v-if="value" style="min-width:120px">
          <div style="display:flex;height:9px;overflow:hidden;border-radius:4px" aria-hidden="true"><span v-for="(n,i) in value" :key="i" :style="{flex:n,background:['#9c5555','#b28a42','#6089bb','#36816d'][i]}"></span></div>
          <small>{{value.join(' / ')}}</small>
        </div><span v-else>—</span>
      </template>
      <template #cell-suppressed="{value}">{{value?'Yes':'No'}}</template>
    </DataTable>
    <p class="studio-radar-note">{{report.note}}</p>
  </SectionCard>
</template>
