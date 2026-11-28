<script setup>
import {computed,ref} from 'vue'
import {scenarioProjection} from '../utils/gradeScenarios.js'
const props=defineProps({components:{type:Array,default:()=>[]}})
const selected=ref(''),scenario=ref({})
const courses=computed(()=>{
 const map=new Map()
 for(const component of props.components){
   const key=String(component.offering_id)
   if(!map.has(key))map.set(key,{key,label:`${component.course_code} · ${component.course_name}`,rows:[]})
   map.get(key).rows.push(component)
 }
 return [...map.values()]
})
const current=computed(()=>courses.value.find(c=>c.key===selected.value)||courses.value[0])
const projection=computed(()=>scenarioProjection(current.value?.rows||[],scenario.value))
function clear(){scenario.value={}}
</script>
<template><section class="section-card">
 <h3>What-if marks simulator</h3><p class="help">Plan future assessment scores using your published component weights. All changes are temporary, stay in this browser session and never modify official marks.</p>
 <div class="field"><label for="scenario-course">Course</label><select id="scenario-course" v-model="selected" class="select"><option v-for="course in courses" :key="course.key" :value="course.key">{{course.label}}</option></select></div>
 <p v-if="!courses.length" class="notice notice-info">Select a semester containing assessment components to use this simulator.</p>
 <template v-else><div class="table-wrap"><table class="data-table"><thead><tr><th>Component</th><th>Weight</th><th>Maximum</th><th>Actual visibility</th><th>Scenario score</th></tr></thead><tbody>
 <tr v-for="row in current.rows" :key="row.component_id"><td>{{row.component_name}}</td><td>{{row.weight_percentage}}%</td><td>{{row.max_marks}}</td><td>{{row.mark_status==='RECORDED'?'Recorded':row.mark_status==='HIDDEN'?'Not released':'Pending'}}</td><td><input class="input" type="number" :min="0" :max="Number(row.max_marks)" step="0.1" :placeholder="row.mark_status==='RECORDED'?String(row.marks_obtained):'Enter estimate'" :value="scenario[String(row.component_id)]??''" style="max-width:130px" :aria-label="`Scenario score for ${row.component_name}`" @input="scenario={...scenario,[String(row.component_id)]:$event.target.value}"/></td></tr>
 </tbody></table></div>
 <div class="phase18-scenario-total"><strong>{{projection.weighted.toFixed(2)}} / {{projection.configuredWeight.toFixed(2)}} weighted points</strong><span>Accounted for {{projection.coveredWeight.toFixed(2)}}% of component weight</span><button class="btn btn-secondary btn-sm" @click="clear">Reset estimates</button></div>
 <p class="help">{{projection.fullyProjected?'All configured component weights have a valid score in this scenario.':'Some components do not have an available score or valid estimate, so the result is partial.'}} This is not a course grade prediction: rounding, moderation, grade boundaries, extra credit and institutional rules may differ. Hidden marks are never inferred.</p>
 </template></section></template>
<style scoped>.phase18-scenario-total{display:flex;align-items:center;flex-wrap:wrap;gap:12px;margin-top:14px}.phase18-scenario-total strong{font-size:17px}</style>
