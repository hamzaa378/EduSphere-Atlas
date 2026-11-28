<script setup>
import {ref,watch,onBeforeUnmount} from 'vue'
import {university} from '../../services/university.js'
import {getAuthEpoch} from '../../services/http.js'
const props=defineProps({studentId:{type:[Number,String],default:null}})
const repeat=ref('REVIEW'),point=ref(''),credits=ref(''),required=ref(''),result=ref(null),error=ref(''),busy=ref(false)
let generation=0
function invalidate(){generation++;result.value=null;error.value='';busy.value=false}
watch([repeat,point,credits,required,()=>props.studentId],invalidate,{flush:'sync'})
onBeforeUnmount(invalidate)
async function preview(){
 if(busy.value)return
 result.value=null;error.value='';busy.value=true
 const g=++generation,epoch=getAuthEpoch(),current=()=>g===generation&&epoch===getAuthEpoch()
 try{const d=await university.progressPreview({repeat_policy:repeat.value,pass_point:point.value,target_credits:credits.value,required_courses:required.value.split(',').map(s=>s.trim()).filter(Boolean)},props.studentId);if(current())result.value=d}
 catch(e){if(current())error.value=e?.message||'Preview unavailable.'}
 finally{if(current())busy.value=false}
}
</script>
<template>
<section class="progress"><h3>Academic progress policy preview</h3><p>Choose hypothetical policy inputs. No institutional graduation or GPA rule is assumed. Only published, completed enrollments qualify for this scenario.</p>
<div class="inputs"><label>Repeated courses<select v-model="repeat"><option value="REVIEW">Require review</option><option value="HIGHEST_GRADE">Highest published completed grade per course</option></select></label><label>Minimum qualifying grade point (0–10)<input type="number" min="0.01" max="10" step="0.01" v-model="point" placeholder="Enter policy threshold"></label><label>Illustrative credit target<input type="number" min="0.01" max="1000" step="0.01" v-model="credits" placeholder="Enter credit target"></label><label>Required course codes (comma separated, optional)<input v-model="required" maxlength="6500" placeholder="e.g. CS101, MA101"></label></div>
<button class="btn btn-soft" :disabled="busy||!point||!credits" @click="preview">{{busy?'Checking…':'Calculate policy scenario'}}</button><p v-if="error" role="alert">{{error}}</p>
<div v-if="result" role="status"><p>{{result.note}}</p><p>{{result.excluded_noncompleted_records}} published non-completed records excluded.</p><template v-if="result.status==='REVIEW_REQUIRED'"><strong>Review required — totals withheld</strong><p v-for="(r,i) in result.blocked_courses" :key="i">{{r.course_code}} · {{r.reason.replaceAll('_',' ')}}</p></template><template v-else><p>Scenario weighted mean: <strong>{{result.weighted_mean??'Unavailable'}}</strong> · qualifying credits: <strong>{{result.qualifying_credits}}</strong> · credit gap: <strong>{{result.credit_gap}}</strong></p><p>{{result.scenario_targets_met?'Entered scenario targets met':'Entered scenario targets not met'}} — not a graduation decision.</p><p v-for="r in result.required_courses" :key="r.course_code">{{r.course_code}} · {{r.qualifying_published_completion?'Qualifying published completion':'No qualifying published completion'}}</p><details><summary>Selected published attempts ({{result.selected_attempts.length}})</summary><p v-for="r in result.selected_attempts" :key="r.enrollment_id">{{r.course_code}} · {{r.grade_code}} · {{r.credits}} credits · Semester {{r.semester_id}}</p></details></template></div></section>
</template>
<style scoped>
.progress{border:1px solid var(--border,#cbd5df);border-radius:.7rem;padding:1rem;margin:1rem 0}.inputs{display:grid;grid-template-columns:repeat(auto-fit,minmax(210px,1fr));gap:.7rem;margin:.8rem 0}.inputs label{display:grid;gap:.3rem}.inputs input,.inputs select{min-width:0;width:100%}
</style>
