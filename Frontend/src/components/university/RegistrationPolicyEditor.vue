<script setup>
import { computed, ref, watch } from 'vue'
import { policyDraft, policyPayload } from '../../utils/phase49Policy.js'
const props=defineProps({policy:Object,revision:Number,offerings:Array,busy:Boolean})
const emit=defineEmits(['save'])
const draft=ref(policyDraft(props.policy))
watch(()=>[props.policy,props.revision],()=>{draft.value=policyDraft(props.policy)})
const catalog=computed(()=>[...new Map((props.offerings||[]).filter(o=>o.course_id).map(o=>[o.course_id,o])).values()].sort((a,b)=>String(a.course_code).localeCompare(String(b.course_code))))
const validation=computed(()=>{try{return {payload:policyPayload(draft.value)}}catch(e){return {error:e.message}}})
</script>
<template>
  <div class="policy-editor">
    <h2>Registration policy · revision {{revision}}</h2>
    <p>Set semester defaults, program credit limits and course-specific requirements. The server checks all referenced records before saving.</p>
    <label class="inline"><input type="checkbox" v-model="draft.useDefaults" :disabled="busy"> Use deployment defaults instead of a saved semester policy</label>
    <fieldset :disabled="busy||draft.useDefaults"><legend>Semester rules</legend>
      <label>Maximum credits (blank = no configured limit)<input v-model="draft.credit" inputmode="decimal" placeholder="e.g. 21"></label>
      <label class="inline"><input type="checkbox" v-model="draft.clash"> Block timetable conflicts and unverifiable schedules</label>
      <label class="inline"><input type="checkbox" v-model="draft.duplicate"> Request duplicate-course prevention in policy</label>
      <p>Application duplicate-course protection is mandatory regardless of this setting.</p>
      <h3>Program-specific credit limits</h3>
      <div class="policy-row" v-for="(p,i) in draft.programs" :key="i"><label>Program ID<input v-model="p.program" inputmode="numeric"></label><label>Credit limit<input v-model="p.credit" inputmode="decimal"></label><button type="button" class="btn btn-soft" @click="draft.programs.splice(i,1)">Remove</button></div>
      <button type="button" class="btn btn-soft" :disabled="draft.programs.length>=100" @click="draft.programs.push({program:'',credit:''})">Add program limit</button>
      <h3>Course prerequisites and co-requisites</h3>
      <p>Course IDs can be selected from the available offering inventory or entered for a course outside that inventory.</p>
      <datalist id="phase49-course-ids"><option v-for="o in catalog" :key="o.course_id" :value="o.course_id">{{o.course_code}} · {{o.course_name}}</option></datalist>
      <div v-for="(c,i) in draft.courses" :key="i" class="policy-course"><div class="policy-row"><label>Target course ID<input v-model="c.course" list="phase49-course-ids" inputmode="numeric"></label><button type="button" class="btn btn-soft" @click="draft.courses.splice(i,1)">Remove course rules</button></div>
        <div v-for="(p,j) in c.prerequisites" :key="j" class="policy-row"><label>Prerequisite course ID<input v-model="p.course" list="phase49-course-ids" inputmode="numeric"></label><label>Minimum grade point<input v-model="p.grade" inputmode="decimal"></label><button type="button" class="btn btn-soft" @click="c.prerequisites.splice(j,1)">Remove</button></div>
        <button type="button" class="btn btn-soft" :disabled="c.prerequisites.length>=30" @click="c.prerequisites.push({course:'',grade:''})">Add prerequisite</button>
        <div v-for="(p,j) in c.corequisites" :key="j" class="policy-row"><label>Co-requisite course ID<input v-model="p.course" list="phase49-course-ids" inputmode="numeric"></label><button type="button" class="btn btn-soft" @click="c.corequisites.splice(j,1)">Remove</button></div>
        <button type="button" class="btn btn-soft" :disabled="c.corequisites.length>=30" @click="c.corequisites.push({course:''})">Add co-requisite</button>
      </div>
      <button type="button" class="btn btn-soft" :disabled="draft.courses.length>=500" @click="draft.courses.push({course:'',prerequisites:[],corequisites:[]})">Add course rules</button>
    </fieldset>
    <p v-if="validation.error" role="alert" class="notice notice-error">{{validation.error}}</p>
    <details><summary>Review exact policy before saving</summary><pre>{{JSON.stringify(validation.payload,null,2)}}</pre></details>
    <button class="btn btn-primary" type="button" :disabled="busy||!!validation.error" @click="emit('save',validation.payload)">Review and save policy</button>
  </div>
</template>
<style scoped>
.policy-editor,fieldset,.policy-course{display:grid;gap:.65rem;min-width:0}fieldset,.policy-course{border:1px solid var(--border,#8795a5);padding:.8rem;border-radius:8px}fieldset:disabled{opacity:.65}.policy-row{display:flex;gap:.65rem;align-items:end;flex-wrap:wrap}.policy-row label{flex:1;min-width:130px}.inline{display:flex!important;align-items:center;gap:.5rem}pre{white-space:pre-wrap;overflow-wrap:anywhere;font-size:.8rem}button{justify-self:start}
</style>
