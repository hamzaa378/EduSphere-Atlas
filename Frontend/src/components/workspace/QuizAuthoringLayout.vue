<script setup>
import { ref, watch, onUnmounted } from 'vue'
import { api } from '../../services/api.js'
import { getAuthEpoch } from '../../services/http.js'
import { auth } from '../../stores/auth.js'
import SectionCard from '../SectionCard.vue'
const props=defineProps({quizId:{type:[Number,String],required:true}})
const report=ref(null),error=ref(''),busy=ref(false)
let generation=0
async function load(){
  const ticket=++generation,epoch=getAuthEpoch(),id=Number(props.quizId)
  const current=()=>ticket===generation&&epoch===getAuthEpoch()&&id===Number(props.quizId)
  report.value=null;error.value='';busy.value=true
  try{const result=await api.quizzes.authoringLayout(id);if(current()){
    if(Number(result?.quiz_id)!==id||!Array.isArray(result.questions))throw Error('Invalid assessment layout.')
    report.value=result
  }}catch(e){if(current())error.value=e.message||'Layout unavailable.'}finally{if(current())busy.value=false}
}
watch(()=>[props.quizId,auth.state.user?.username,auth.state.user?.role],load,{immediate:true})
onUnmounted(()=>generation++)
</script>
<template>
  <SectionCard title="Assessment layout preview" subtitle="Instructor-only static authoring preview; no attempt is started, no answers are saved and no grades are generated.">
    <button class="btn btn-secondary" type="button" :disabled="busy" @click="load">Refresh layout</button>
    <p v-if="busy" role="status">Loading layout…</p><p v-if="error" class="notice notice-error" role="alert">{{error}}</p>
    <template v-if="report">
      <h3>{{report.quiz_title}}</h3>
      <p>{{report.questions.length}} attached questions · {{report.duration_minutes??'Not specified'}} minutes · {{report.draw_count??'All'}} questions per attempt</p>
      <p class="notice notice-info">This shows the attached source pool, not an actual student form. Choices are alphabetized without answer keys. Random ordering, variants, coding controls and actual attempt-specific selections are not simulated.</p>
      <p v-if="!report.questions.length">No attached questions.</p>
      <article v-for="q in report.questions" :key="q.question_id" class="layout-question">
        <h4>{{q.question_order}}. {{q.question_type}} · {{q.question_marks}} marks</h4>
        <p class="layout-text">{{q.question_text}}</p>
        <ul v-if="q.options.length"><li v-for="(o,i) in q.options" :key="i">{{o.side?`${o.side==='L'?'Left':'Right'}: `:''}}{{o.text}}</li></ul>
        <p v-else class="help">Response entered during the actual assessment.</p>
      </article>
    </template>
  </SectionCard>
</template>
<style scoped>.layout-question{border-top:1px solid var(--border,#cbd5e1);padding:12px 0}.layout-text{white-space:pre-wrap;overflow-wrap:anywhere}</style>
