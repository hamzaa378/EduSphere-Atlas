<script setup>
import { ref,watch,onBeforeUnmount } from 'vue'
import { auth } from '../../stores/auth.js'
import { getAuthEpoch } from '../../services/http.js'
import { api } from '../../services/api.js'
const props=defineProps({offeringId:{type:Number,required:true}})
const data=ref(null),summary=ref(null),busy=ref(false),error=ref('')
let generation=0,controller=null
function reset(){generation++;controller?.abort();controller=null;data.value=null;summary.value=null;busy.value=false;error.value=''}
watch(()=>[props.offeringId,auth.state.user],reset,{flush:'sync'});onBeforeUnmount(reset)
async function load(before=null,aggregate=false){
 if(busy.value||!['INSTRUCTOR','ADMIN'].includes(auth.state.user?.role))return
 const ticket=++generation,epoch=getAuthEpoch(),oid=props.offeringId
 controller?.abort();const req=new AbortController();controller=req
 const current=()=>ticket===generation&&epoch===getAuthEpoch()&&oid===props.offeringId&&!req.signal.aborted
 busy.value=true;error.value='';if(aggregate)summary.value=null;else data.value=null
 try{const result=aggregate?await api.insights.verdictSummary(oid,req.signal):await api.insights.verdictHistory(oid,before,req.signal);if(current()){if(aggregate)summary.value=result;else data.value=result}}
 catch(e){if(current())error.value=e.message||'Verdict history unavailable.'}
 finally{if(current())busy.value=false}
}
</script>
<template>
 <section v-if="['INSTRUCTOR','ADMIN'].includes(auth.state.user?.role)" class="card" style="padding:16px;margin-top:12px">
  <h3>Private programming verdict history</h3><p class="help">Optional recorded evidence only. Page totals are not whole-course totals. Never share this report with students.</p>
  <button type="button" class="btn btn-secondary" :disabled="busy" @click="load()">{{busy?'Loading…':'Load latest recorded verdicts'}}</button>
  <button type="button" class="btn btn-soft" :disabled="busy" @click="load(null,true)">Summarize course evidence (84 days)</button>
  <div v-if="summary"><p>{{summary.valid_records}} valid records · {{summary.learners}} learners</p><p v-if="summary.truncated" role="status">Partial: latest 2,000 matching records only.</p><dl><template v-for="(count,outcome) in summary.counts" :key="outcome"><dt>{{outcome.replaceAll('_',' ')}}</dt><dd>{{count}}</dd></template></dl><p class="help">{{summary.note}}</p></div>
  <p v-if="error" role="alert" class="notice notice-error">{{error}}</p>
  <template v-if="data">
    <p role="status">{{data.items.length}} records · {{data.page_learners}} learners on this page · {{data.invalid_records}} rejected evidence records</p>
    <dl><template v-for="(count,outcome) in data.page_counts" :key="outcome"><dt>{{outcome.replaceAll('_',' ')}}</dt><dd>{{count}}</dd></template></dl>
    <p v-if="!data.items.length">No validated records in this page. Private verdict capture may not have been enabled.</p>
    <details v-for="item in data.items" :key="item.log_id"><summary>{{item.kind}} · learner {{item.student_id}} · record {{item.log_id}} · {{item.recorded_at}}</summary>
      <p>{{item.kind==='assignment'?`Assignment ${item.assignment_id}, version ${item.version}`:`Attempt ${item.attempt_id}, question ${item.question_id}`}}</p>
      <ul><li v-for="c in item.cases" :key="c.case_number">Case {{c.case_number}} · {{c.hidden?'Hidden':'Public'}} · {{c.outcome}} · {{c.earned_weight}}/{{c.weight}}</li></ul>
    </details>
    <button v-if="data.next_before!=null" class="btn" type="button" :disabled="busy" @click="load(data.next_before)">Older evidence</button><p class="help">{{data.note}}</p>
  </template>
 </section>
</template>
