<script setup>
import {ref,watch} from 'vue'
import SectionCard from './SectionCard.vue'
import {api} from '../services/api.js'
const props=defineProps({offeringId:{type:Number,required:true}})
const result=ref(null),busy=ref(false),error=ref('')
let token=0
async function refresh(){
  const id=++token;busy.value=true;error.value='';result.value=null
  try{const response=await api.insights.topics(props.offeringId);if(id===token)result.value=response}
  catch(e){if(id===token)error.value=e.message||'Topic progress is temporarily unavailable.'}
  finally{if(id===token)busy.value=false}
}
watch(()=>props.offeringId,refresh,{immediate:true})
const score=value=>value==null?'N/A':`${Number(value).toFixed(1)}%`
</script>
<template>
  <SectionCard title="My practice topic progress" subtitle="Private, released practice results only. This never changes My Performance, GPA or official course marks.">
    <div class="toolbar"><button type="button" class="btn btn-soft btn-sm" :disabled="busy" @click="refresh">{{busy?'Loading…':'Refresh progress'}}</button></div>
    <p v-if="error" class="notice notice-error" role="alert">{{error}}</p>
    <p v-else-if="busy" class="muted">Loading released topic scores…</p>
    <p v-else-if="result&&!result.topics.length" class="muted">No released, closed practice quizzes with instructor topic tags yet.</p>
    <template v-else-if="result">
      <div class="atlas-topic-grid">
        <div v-for="row in result.topics" :key="`${row.topic}:${row.kind}`" class="atlas-topic-item">
          <strong>{{row.topic}}</strong><span>{{score(row.mean_percent)}} · {{row.responses}} graded answers</span>
          <small>{{row.guidance}}</small>
        </div>
      </div>
      <div v-if="result.recommended_quizzes?.length" class="atlas-topic-next">
        <h3>Try another practice quiz</h3>
        <ul><li v-for="item in result.recommended_quizzes" :key="`${item.topic}:${item.quiz_id}`">
          <RouterLink :to="`/student/quizzes/${item.quiz_id}`">{{item.title}}</RouterLink> <span>· {{item.topic}}</span>
        </li></ul>
      </div>
      <small class="help">Scores reflect released, closed practice quizzes only. Multiple attempts count separately, so small samples should not be treated as a diagnosis of ability.</small>
    </template>
  </SectionCard>
</template>
<style scoped>
.atlas-topic-grid{display:grid;grid-template-columns:repeat(auto-fit,minmax(170px,1fr));gap:12px;margin:12px 0}.atlas-topic-item{display:grid;gap:5px;padding:12px;border:1px solid var(--line,#cbd5e1);border-radius:10px}.atlas-topic-item small{opacity:.8}.atlas-topic-next{margin-top:16px}.atlas-topic-next ul{display:grid;gap:6px;padding-left:20px}.atlas-topic-next span{opacity:.7}
</style>
