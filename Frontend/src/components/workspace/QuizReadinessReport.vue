<script setup>
import { computed, ref } from 'vue'
import SectionCard from '../SectionCard.vue'
const props=defineProps({report:{type:Object,required:true}})
const filter=ref('issues')
const findings=computed(()=>Array.isArray(props.report.question_findings)?props.report.question_findings:[])
const visible=computed(()=>findings.value.filter(q=>filter.value==='all'||(filter.value==='issues'?q.issues.length:q.configuration_review_required)))
</script>
<template>
  <SectionCard :title="`Assessment readiness — ${report.quiz_title}`" subtitle="Read-only advisory checks. Not publication approval or certification.">
    <div class="audit-metrics">
      <div><span>Attached questions</span><strong>{{report.question_count}}</strong></div>
      <div><span>Pool raw marks</span><strong>{{report.total_marks??'Unavailable'}}</strong></div>
      <div><span>Questions per form</span><strong>{{report.form_question_count??'Unavailable'}}</strong></div>
      <div><span>Possible form raw maximum</span><strong>{{report.form_min_marks==null||report.form_max_marks==null?'Unavailable':report.form_min_marks===report.form_max_marks?report.form_max_marks:`${report.form_min_marks}–${report.form_max_marks}`}}</strong></div>
      <div v-if="report.component_max_marks!=null"><span>Official component maximum</span><strong>{{report.component_max_marks}}</strong></div>
    </div>
    <p v-if="report.has_attempts" class="notice notice-info">Attempts exist. Question membership and scoring changes are restricted.</p>
    <p class="help">{{Object.entries(report.type_counts||{}).map(([type,count])=>`${type}: ${count}`).join(' · ')}}</p>
    <p v-if="!report.issues?.length" class="notice notice-info">No structural issues reported by this advisory audit.</p>
    <details v-else open><summary>{{report.issues.length}} advisory findings</summary><ul><li v-for="(issue,i) in report.issues" :key="i">{{issue}}</li></ul></details>
    <label class="field">Question review filter<select class="select" v-model="filter"><option value="issues">Structural findings</option><option value="configuration">Separate configuration review required</option><option value="all">All questions</option></select></label>
    <p class="help">{{visible.length}} of {{findings.length}} questions shown. No answer keys or protected tests are included.</p>
    <div v-if="visible.length" class="table-wrap"><table class="data-table"><thead><tr><th>Question ID</th><th>Type</th><th>Raw marks</th><th>Review</th></tr></thead><tbody><tr v-for="q in visible" :key="q.question_id"><td>{{q.question_id}}</td><td>{{q.question_type}}</td><td>{{q.question_marks??'Unavailable'}}</td><td>{{q.issues.join('; ')||'No structural issue reported'}}<p v-if="q.configuration_review_required" class="help">Inspect grading configuration separately.</p></td></tr></tbody></table></div>
    <RouterLink class="btn btn-secondary" to="/question-bank">Open question bank</RouterLink>
    <p class="help">{{report.note}}</p>
  </SectionCard>
</template>
<style scoped>
.audit-metrics{display:grid;grid-template-columns:repeat(auto-fit,minmax(135px,1fr));gap:12px;margin-bottom:16px}.audit-metrics>div{display:grid;gap:4px;padding:12px;border:1px solid var(--border,#d6dce5);border-radius:10px}.audit-metrics span{font-size:.85rem}.audit-metrics strong{font-size:1.25rem}.table-wrap{margin:12px 0}
</style>
