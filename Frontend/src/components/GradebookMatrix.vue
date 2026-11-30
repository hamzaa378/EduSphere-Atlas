<script setup>
import {computed,ref,watch} from 'vue'
import {matrixCell,matrixPage} from '../utils/gradebookMatrix.js'
const props=defineProps({rows:{type:Array,default:()=>[]},components:{type:Array,default:()=>[]}})
const emit=defineEmits(['inspect'])
const page=ref(1),columnPage=ref(1)
const visible=computed(()=>matrixPage(props.rows,page.value,25))
const columns=computed(()=>matrixPage(props.components,columnPage.value,10))
watch(()=>props.rows,()=>{page.value=1})
watch(()=>props.components,()=>{columnPage.value=1})
</script>
<template>
 <section class="matrix" aria-label="Recorded assessment marks matrix">
  <h3>Assessment marks matrix</h3>
  <p class="help">Read-only recorded marks, matching your current enrollment filters. Missing is not zero, even when the selected grade scenario counts it as zero.</p>
  <div class="toolbar"><button type="button" class="btn btn-soft btn-sm" :disabled="visible.page<=1" @click="page=visible.page-1">Previous students</button><span>Students page {{visible.page}} / {{visible.pages}}</span><button type="button" class="btn btn-soft btn-sm" :disabled="visible.page>=visible.pages" @click="page=visible.page+1">Next students</button></div>
  <div class="toolbar"><button type="button" class="btn btn-soft btn-sm" :disabled="columns.page<=1" @click="columnPage=columns.page-1">Previous assessments</button><span>Assessments page {{columns.page}} / {{columns.pages}}</span><button type="button" class="btn btn-soft btn-sm" :disabled="columns.page>=columns.pages" @click="columnPage=columns.page+1">Next assessments</button></div>
  <p v-if="!visible.rows.length||!columns.rows.length" role="status">No matching recorded gradebook grid to display.</p>
  <div v-else class="matrix-scroll" tabindex="0" aria-label="Scrollable assessment marks table"><table class="data-table"><thead><tr><th scope="col">Enrollment / student ID</th><th v-for="c in columns.rows" :key="c.component_id" scope="col">{{c.component_name}}</th></tr></thead><tbody><tr v-for="r in visible.rows" :key="r.enrollment_id"><th scope="row"><button class="btn btn-soft btn-sm" type="button" @click="emit('inspect',r.enrollment_id)">{{r.enrollment_id}} / {{r.student_id}}</button></th><td v-for="c in columns.rows" :key="c.component_id" :class="matrixCell(r,c.component_id).state">{{matrixCell(r,c.component_id).label}}</td></tr></tbody></table></div>
 </section>
</template>
<style scoped>
.matrix{margin:1rem 0}.toolbar{display:flex;align-items:center;gap:.5rem;flex-wrap:wrap;margin:.5rem 0}.matrix-scroll{overflow-x:auto;max-width:100%}.matrix-scroll th,.matrix-scroll td{white-space:nowrap}.missing{font-style:italic}.unknown{opacity:.7}
</style>
