<script setup>
import {ref,onUnmounted,watch} from 'vue'
import {auth} from '../stores/auth.js'
import {getAuthEpoch} from '../services/http.js'
import {teaching} from '../services/teaching.js'
const status=ref(null),error=ref(''),busy=ref(false);let generation=0
function reset(){generation++;status.value=null;error.value='';busy.value=false}
watch(()=>auth.state.user,reset,{flush:'sync'});onUnmounted(reset)
async function load(){if(busy.value||auth.state.user?.role!=='ADMIN')return;const g=++generation,u=auth.state.user,e=getAuthEpoch(),current=()=>g===generation&&u===auth.state.user&&e===getAuthEpoch();status.value=null;error.value='';busy.value=true;try{const r=await teaching.sso();if(current())status.value=r}catch(e){if(current())error.value=e.message||'Readiness unavailable.'}finally{if(current())busy.value=false}}
</script>
<template><section class="studio-panel"><h2>Institutional sign-on readiness</h2><p>Planning and configuration only. Existing password and MFA sign-in is unchanged.</p><button class="btn btn-soft" :disabled="busy" @click="load">Check configuration</button><p v-if="error" role="alert">{{error}}</p><template v-if="status"><p>HTTPS issuer format: {{status.issuer_format_valid?'Configured':'Not ready'}}</p><p>Client identifier: {{status.client_identifier_configured?'Configured':'Not ready'}}</p><p>Provider verified: No · SSO login enabled: No</p><p>{{status.note}}</p></template></section></template>
