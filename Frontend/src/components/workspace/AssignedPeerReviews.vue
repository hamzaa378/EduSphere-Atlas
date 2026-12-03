<script setup>
import {ref, computed, watch, onBeforeUnmount} from 'vue'
import {api} from '../../services/api.js'
import {auth} from '../../stores/auth.js'
import {getAuthEpoch} from '../../services/http.js'
const props=defineProps({offeringId:{type:Number,required:true},topics:{type:Array,default:()=>[]},roster:{type:Array,default:()=>[]}})
const instructor=computed(()=>auth.state.user?.role==='INSTRUCTOR')
const result=ref(null),busy=ref(false),error=ref(''),notice=ref(''),topic=ref(''),reviewer=ref(''),instructions=ref(''),editing=ref(null),feedback=ref('')
let generation=0
function reset(){generation++;result.value=null;busy.value=false;error.value='';notice.value='';topic.value='';reviewer.value='';instructions.value='';editing.value=null;feedback.value=''}
watch(()=>[props.offeringId,auth.state.user],reset,{flush:'sync'})
onBeforeUnmount(reset)
async function perform(action,success){
 if(busy.value)return
 const id=props.offeringId,epoch=getAuthEpoch(),g=++generation
 const current=()=>g===generation&&id===props.offeringId&&epoch===getAuthEpoch()
 busy.value=true;error.value='';notice.value=''
 try{const data=await action(id);if(current())success(data)}catch(e){if(current())error.value=e.message||'Peer review unavailable.'}finally{if(current())busy.value=false}
}
function load(before=null){return perform(id=>api.collaboration.assignedReviews(id,before),data=>{result.value=data;editing.value=null;feedback.value=''})}
function assign(){return perform(id=>api.collaboration.createAssignedReview(id,{topic_id:topic.value,reviewer_student_id:reviewer.value,instructions:instructions.value}),()=>{topic.value='';reviewer.value='';instructions.value='';result.value=null;notice.value='Review assigned. Reload the list to see it.'})}
function submit(row){if(!window.confirm('Finalize this review? You cannot edit it after submission.'))return
 return perform(id=>api.collaboration.assignedReviewAction(id,row.review_id,{action:'submit',feedback:feedback.value}),()=>{result.value=null;editing.value=null;feedback.value='';notice.value='Feedback submitted. Reload the list to see it.'})}
function cancel(row){if(!window.confirm('Cancel this outstanding review?'))return
 return perform(id=>api.collaboration.assignedReviewAction(id,row.review_id,{action:'cancel'}),()=>{result.value=null;notice.value='Review cancelled. Reload the list to see it.'})}
</script>
<template>
<section class="community-card" :aria-busy="busy">
 <h3>Assigned peer reviews</h3>
 <p class="help">Formative reviews of public course discussion topics. Feedback is private to the assigned reviewer, topic author after submission, and assigned instructors. No marks or private assignment files are shared.</p>
 <button type="button" class="btn btn-soft" :disabled="busy" @click="load()">Load / refresh reviews</button>
 <p v-if="error" class="notice notice-error" role="alert">{{error}}</p><p v-if="notice" role="status">{{notice}}</p>
 <p v-if="result&&!result.enabled" class="help">Assigned reviews are not enabled on this host.</p>
 <template v-if="result?.enabled">
  <form v-if="instructor" class="peer-form" @submit.prevent="assign">
   <label>Student discussion topic ID<input list="peer-topic-options" v-model="topic" class="input" inputmode="numeric" pattern="[1-9][0-9]*" maxlength="10" required :disabled="busy" /></label>
   <label>Assigned reviewer's student ID<input list="peer-reviewer-options" v-model="reviewer" class="input" inputmode="numeric" pattern="[1-9][0-9]*" maxlength="10" required :disabled="busy" /></label>
   <datalist id="peer-topic-options"><option v-for="t in topics.filter(t=>t.post_kind==='DISCUSSION'&&t.post_status==='OPEN')" :key="t.post_id" :value="t.post_id">{{t.title}}</option></datalist>
   <datalist id="peer-reviewer-options"><option v-for="r in roster" :key="r.student_id" :value="r.student_id">{{r.student_name||r.student_id}}</option></datalist>
   <label>Review instructions<textarea v-model="instructions" class="textarea" maxlength="2000" required :disabled="busy"/></label>
   <button class="btn btn-primary" :disabled="busy">Assign review</button>
  </form>
  <p v-if="!result.items.length">No reviews on this page.</p>
  <article v-for="row in result.items" :key="row.review_id" class="peer-item">
   <h4>{{row.topic_title}} (topic {{row.topic_id}})</h4><p>{{row.status}} · Reviewer {{row.reviewer_student_id}} · Author {{row.author_student_id}}</p>
   <details><summary>Discussion work to review</summary><p class="peer-text">{{row.topic_body}}</p></details><p class="peer-text">{{row.instructions}}</p><p v-if="row.feedback" class="peer-text">{{row.feedback}}</p>
   <button v-if="row.can_cancel" type="button" class="btn btn-soft" :disabled="busy" @click="cancel(row)">Cancel assignment</button>
   <button v-if="row.can_submit&&editing!==row.review_id" type="button" class="btn btn-soft" :disabled="busy" @click="editing=row.review_id;feedback=''">Write review</button>
   <form v-if="row.can_submit&&editing===row.review_id" class="peer-form" @submit.prevent="submit(row)">
    <label>Private feedback<textarea v-model="feedback" class="textarea" maxlength="4000" required :disabled="busy" /></label>
    <button type="submit" class="btn btn-primary" :disabled="busy">Finalize review</button><button type="button" class="btn btn-soft" :disabled="busy" @click="editing=null;feedback=''">Discard draft</button>
   </form>
  </article>
  <button v-if="result.next_before" type="button" class="btn btn-soft" :disabled="busy" @click="load(result.next_before)">Older reviews</button>
 </template>
</section>
</template>
<style scoped>
.peer-form{display:grid;gap:.65rem;margin-block:1rem}.peer-form label{display:grid;gap:.3rem;min-width:0}.peer-item{border-top:1px solid var(--border,#cbd5e1);padding-block:.8rem;min-width:0}.peer-text{white-space:pre-wrap;overflow-wrap:anywhere}.peer-form button{justify-self:start;max-width:100%}.peer-item h4{overflow-wrap:anywhere}
</style>
