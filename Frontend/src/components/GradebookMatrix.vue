<script setup>
import {computed,ref,watch} from 'vue'
import {matrixCell,matrixPage,matrixCoverage,enrollmentExceptions} from '../utils/gradebookMatrix.js'
const props=defineProps({rows:{type:Array,default:()=>[]},components:{type:Array,default:()=>[]}})
const emit=defineEmits(['inspect'])
const page=ref(1),columnPage=ref(1),coveragePage=ref(1),exceptionPage=ref(1),showEnrollments=ref(false)
const exceptionRows=computed(()=>matrixPage(showEnrollments.value?enrollmentExceptions(props.rows,props.components):[],exceptionPage.value,25))
const coverage=computed(()=>matrixCoverage(props.rows,props.components))
const exceptionsOnly=ref(false)
const coverageRows=computed(()=>matrixPage(coverage.value.byComponent.filter(c=>!exceptionsOnly.value||c.missing||c.unknown),coveragePage.value,10))
watch(exceptionsOnly,()=>coveragePage.value=1)
const visible=computed(()=>matrixPage(props.rows,page.value,25))
const columns=computed(()=>matrixPage(props.components,columnPage.value,10))
watch(()=>props.rows,()=>{page.value=1;coveragePage.value=1;exceptionPage.value=1})
watch(()=>props.components,()=>{columnPage.value=1;coveragePage.value=1;exceptionPage.value=1})
</script>
<template>
 <section class="matrix" aria-label="Recorded assessment marks matrix">
  <h3>Assessment marks matrix</h3>
  <p class="help">Read-only recorded marks, matching your current enrollment filters. Missing is not zero, even when the selected grade scenario counts it as zero.</p>
  <details v-if="coverage.byComponent.length"><summary>Recorded marks coverage (all matching enrollments)</summary>
   <p role="status">{{coverage.totals.recorded}} recorded · {{coverage.totals.missing}} explicitly missing · {{coverage.totals.unknown}} unavailable or ambiguous cells. No marks are inferred or changed.</p>
   <label><input v-model="exceptionsOnly" type="checkbox"/> Show only assessments with missing or unavailable marks</label><div class="matrix-scroll" tabindex="0" aria-label="Assessment coverage summary"><table class="data-table"><thead><tr><th scope="col">Assessment</th><th scope="col">Recorded</th><th scope="col">Missing</th><th scope="col">Unavailable</th></tr></thead><tbody><tr v-for="c in coverageRows.rows" :key="c.id"><th scope="row">{{c.name}}</th><td>{{c.recorded}}</td><td>{{c.missing}}</td><td>{{c.unknown}}</td></tr></tbody></table></div>
   <div class="toolbar"><button type="button" class="btn btn-soft btn-sm" :disabled="coverageRows.page<=1" @click="coveragePage=coverageRows.page-1">Previous coverage</button><span>Coverage page {{coverageRows.page}} / {{coverageRows.pages}}</span><button type="button" class="btn btn-soft btn-sm" :disabled="coverageRows.page>=coverageRows.pages" @click="coveragePage=coverageRows.page+1">Next coverage</button></div>
   <label><input v-model="showEnrollments" type="checkbox" @change="exceptionPage=1"/> Show enrollment discrepancy queue</label>
   <template v-if="showEnrollments"><p class="help">Only loaded enrollments with missing or unavailable component cells. Missing does not mean overdue.</p><div class="matrix-scroll" tabindex="0" role="region" aria-label="Enrollment discrepancy queue"><table class="data-table"><thead><tr><th scope="col">Enrollment / student ID</th><th scope="col">Missing</th><th scope="col">Unavailable</th><th scope="col">Review</th></tr></thead><tbody><tr v-for="r in exceptionRows.rows" :key="r.enrollment_id"><th scope="row">{{r.enrollment_id}} / {{r.student_id}}</th><td>{{r.missing}}</td><td>{{r.unknown}}</td><td><button type="button" class="btn btn-soft btn-sm" @click="emit('inspect',r.enrollment_id)">Inspect enrollment {{r.enrollment_id}}</button></td></tr></tbody></table></div><p v-if="!exceptionRows.rows.length" role="status">No exceptions in loaded records.</p><div class="toolbar"><button type="button" class="btn btn-soft btn-sm" :disabled="exceptionRows.page<=1" @click="exceptionPage=exceptionRows.page-1">Previous enrollment exceptions</button><span>Page {{exceptionRows.page}} / {{exceptionRows.pages}}</span><button type="button" class="btn btn-soft btn-sm" :disabled="exceptionRows.page>=exceptionRows.pages" @click="exceptionPage=exceptionRows.page+1">Next enrollment exceptions</button></div></template>
  </details>
  <div class="toolbar"><button type="button" class="btn btn-soft btn-sm" :disabled="visible.page<=1" @click="page=visible.page-1">Previous students</button><span>Students page {{visible.page}} / {{visible.pages}}</span><button type="button" class="btn btn-soft btn-sm" :disabled="visible.page>=visible.pages" @click="page=visible.page+1">Next students</button></div>
  <div class="toolbar"><button type="button" class="btn btn-soft btn-sm" :disabled="columns.page<=1" @click="columnPage=columns.page-1">Previous assessments</button><span>Assessments page {{columns.page}} / {{columns.pages}}</span><button type="button" class="btn btn-soft btn-sm" :disabled="columns.page>=columns.pages" @click="columnPage=columns.page+1">Next assessments</button></div>
  <p v-if="!visible.rows.length||!columns.rows.length" role="status">No matching recorded gradebook grid to display.</p>
  <div v-else class="matrix-scroll" tabindex="0" aria-label="Scrollable assessment marks table"><table class="data-table"><thead><tr><th scope="col">Enrollment / student ID</th><th v-for="c in columns.rows" :key="c.component_id" scope="col">{{c.component_name}}</th></tr></thead><tbody><tr v-for="r in visible.rows" :key="r.enrollment_id"><th scope="row"><button class="btn btn-soft btn-sm" type="button" @click="emit('inspect',r.enrollment_id)">{{r.enrollment_id}} / {{r.student_id}}</button></th><td v-for="c in columns.rows" :key="c.component_id" :class="matrixCell(r,c.component_id).state">{{matrixCell(r,c.component_id).label}}</td></tr></tbody></table></div>
 </section>
</template>
<style scoped>
.matrix{margin:1rem 0}.toolbar{display:flex;align-items:center;gap:.5rem;flex-wrap:wrap;margin:.5rem 0}.matrix-scroll{overflow-x:auto;max-width:100%}.matrix-scroll th,.matrix-scroll td{white-space:nowrap}.missing{font-style:italic}.unknown{opacity:.7}
</style>
