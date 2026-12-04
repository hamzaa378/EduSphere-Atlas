<script setup>
import {ref,onMounted,onUnmounted,watch} from 'vue'
import {auth} from '../stores/auth.js'
import {getAuthEpoch} from '../services/http.js'
import {teaching} from '../services/teaching.js'
const enabled=ref(false),course=ref(''),data=ref(null),error=ref(''),busy=ref(false);let generation=0
function reset(){generation++;enabled.value=false;course.value='';data.value=null;error.value='';busy.value=false}
watch(()=>auth.state.user,reset,{flush:'sync'});onUnmounted(reset)
onMounted(async()=>{const g=++generation,u=auth.state.user,e=getAuthEpoch();try{const r=await teaching.capabilities();if(g===generation&&u===auth.state.user&&e===getAuthEpoch())enabled.value=r.support_enabled===true}catch{/* Optional feature remains hidden. */}})
watch(course,()=>{generation++;data.value=null;error.value='';busy.value=false},{flush:'sync'})
async function load(){if(busy.value||!enabled.value||auth.state.user?.role!=='STUDENT')return;const g=++generation,u=auth.state.user,e=getAuthEpoch(),current=()=>g===generation&&u===auth.state.user&&e===getAuthEpoch();busy.value=true;data.value=null;error.value='';try{const r=await teaching.assistant(course.value);if(current())data.value=r}catch(e){if(current())error.value=e.message||'No delegated access.'}finally{if(current())busy.value=false}}
</script>
<template><section v-if="enabled" class="studio-panel"><h2>Course assistant workspace</h2><p>Aggregate course support only, if explicitly assigned by your instructor.</p><label>Course ID<input v-model="course" class="input" inputmode="numeric" :disabled="busy"></label><button class="btn btn-soft" :disabled="busy||!course" @click="load">Check assigned access</button><p v-if="error" role="alert">{{error}}</p><div v-if="data"><p>Published modules: {{data.published_modules}}</p><p>Tutorial assignments: {{data.tutorial_assignments}}</p><p>My tutorial: {{data.tutorial_group||'Not assigned'}}</p><p>{{data.scope}}</p></div></section></template>
