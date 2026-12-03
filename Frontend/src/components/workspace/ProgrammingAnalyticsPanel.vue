<script setup>
import { computed, ref, watch, onBeforeUnmount } from 'vue'
import { auth } from '../../stores/auth.js'
import { getAuthEpoch } from '../../services/http.js'
import { api } from '../../services/api.js'
import { programmingColumns, programmingRows, programmingCsv, outcomePercent } from '../../utils/programmingAnalytics.js'
import PrivateVerdictHistory from "./PrivateVerdictHistory.vue"
import DataTable from '../DataTable.vue'
import SectionCard from '../SectionCard.vue'
const props=defineProps({offeringId:{type:Number,required:true}})
const report=ref(null), busy=ref(false), error=ref(''), section=ref('weekly'), kind=ref('ALL')
let generation=0, controller=null
function reset(){++generation;controller?.abort();controller=null;report.value=null;busy.value=false;error.value='';section.value='weekly';kind.value='ALL'}
watch(()=>[props.offeringId,auth.state.user],reset,{flush:'sync'})
onBeforeUnmount(reset)
async function load(){
  if(busy.value||!['ADMIN','INSTRUCTOR'].includes(auth.state.user?.role))return
  const ticket=++generation, user=auth.state.user, epoch=getAuthEpoch(), offering=props.offeringId
  controller?.abort();const request=new AbortController();controller=request
  const current=()=>ticket===generation&&user===auth.state.user&&epoch===getAuthEpoch()&&offering===props.offeringId&&!request.signal.aborted
  report.value=null;error.value='';busy.value=true
  try{const value=await api.insights.programmingReport(offering,request.signal);if(current())report.value=value}
  catch(e){if(current())error.value=e?.message||'Programming report unavailable.'}
  finally{if(current()){busy.value=false;controller=null}}
}
const rows=computed(()=>programmingRows(report.value,section.value,kind.value))
const columns=computed(()=>programmingColumns(section.value).map(([key,label])=>({key,label})))
function download(){
  if(!report.value)return
  const url=URL.createObjectURL(new Blob([programmingCsv(report.value,section.value,kind.value)],{type:'text/csv;charset=utf-8'}))
  const a=document.createElement('a');a.href=url;a.download=`course-${props.offeringId}-programming-${section.value}.csv`;a.click();setTimeout(()=>URL.revokeObjectURL(url),1000)
}
</script>
<template>
  <SectionCard title="Programming submission outcomes" subtitle="Recorded assignment judge statuses · Last 84 days · Read-only">
    <button type="button" class="btn btn-secondary btn-sm" :disabled="busy" @click="load">{{busy?'Loading…':report?'Refresh programming report':'Load programming report'}}</button>
    <p v-if="busy" role="status" class="muted">Retrieving recorded outcomes…</p>
    <p v-if="error" role="alert" class="notice notice-error">{{error}}</p>
    <template v-if="report">
      <div class="toolbar" style="flex-wrap:wrap">
        <label>Group by <select v-model="section" class="select"><option value="weekly">ISO week</option><option value="languages">Language</option></select></label>
        <label>Scope <select v-model="kind" class="select"><option value="ALL">All</option><option value="PRACTICE">Practice</option><option value="GRADED">Graded</option></select></label>
        <button type="button" class="btn btn-secondary btn-sm" :disabled="!rows.length" @click="download">Export loaded scope (CSV)</button>
      </div>
      <p v-if="report.truncated?.[section]" role="status" class="notice notice-info">Partial report. Only a bounded set of groups is included.</p>
      <DataTable :key="section" :rows="rows" :columns="columns" :page-size="10" empty="No submitted code versions in this scope and period.">
        <template v-for="key in ['graded','compile_error','unclassified']" :key="key" #[`cell-${key}`]="{value,row}">{{row.suppressed?'Hidden':value==null?'—':value}}</template>
        <template #cell-compile_error_percent="{value,row}">{{row.suppressed?'Hidden':outcomePercent(value)}}</template>
        <template #cell-suppressed="{value}">{{value?'Yes':'No'}}</template>
      </DataTable>
      <p class="studio-radar-note">{{report.note}} Export includes all loaded rows matching the scope, independent of table pagination or search.</p>
    </template>
    <PrivateVerdictHistory :offering-id="offeringId" />
  </SectionCard>
</template>
