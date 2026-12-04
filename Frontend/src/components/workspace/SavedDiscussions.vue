<script setup>
import {computed,ref,watch,onBeforeUnmount} from 'vue'
import {api} from '../../services/api.js'
import {auth} from '../../stores/auth.js'
import {getAuthEpoch} from '../../services/http.js'
const props=defineProps({offeringId:{type:Number,required:true},topics:{type:Array,default:()=>[]}})
const items=ref([]),enabled=ref(false),busy=ref(false),error=ref(''),selected=ref('')
const options=computed(()=>props.topics.filter(t=>!t.parent_post_id&&!items.value.some(r=>String(r.post_id)===String(t.post_id))))
let generation=0
const context=()=>({g:generation,oid:props.offeringId,u:auth.state.user,e:getAuthEpoch()})
const current=c=>c.g===generation&&c.oid===props.offeringId&&c.u===auth.state.user&&c.e===getAuthEpoch()
async function load(){const c=context();busy.value=true;error.value='';try{const r=await api.collaboration.topicFollows(c.oid);if(current(c)){enabled.value=r.enabled===true;items.value=r.items||[]}}catch(e){if(current(c)){items.value=[];enabled.value=false;error.value=e.message}}finally{if(current(c))busy.value=false}}
async function change(id,following){if(busy.value||!enabled.value||!id)return;const c=context();busy.value=true;error.value='';try{await api.collaboration.followTopic(c.oid,id,following);if(current(c)){selected.value='';await load()}}catch(e){if(current(c))error.value=e.message}finally{if(current(c))busy.value=false}}
watch(()=>[props.offeringId,auth.state.user],()=>{generation++;items.value=[];enabled.value=false;selected.value='';error.value='';busy.value=false;if(['STUDENT','INSTRUCTOR'].includes(auth.state.user?.role))load()},{immediate:true,flush:'sync'});onBeforeUnmount(()=>{generation++;items.value=[]})
</script>
<template><section class="community-card"><h3>Saved discussions</h3><p>Keep a private list of threads to revisit. No emails or push notifications are sent.</p><button class="btn btn-soft" :disabled="busy" @click="load">Refresh</button><p v-if="error" role="alert" class="notice notice-warning">{{error}}</p><p v-else-if="busy" role="status">Loading saved discussions…</p><p v-else-if="!enabled">Saved discussions are not enabled in this deployment.</p><template v-if="enabled"><form @submit.prevent="change(selected,true)"><label>Save a loaded topic<select class="select" v-model="selected" required><option value="">Select a discussion</option><option v-for="t in options" :key="t.post_id" :value="String(t.post_id)">{{t.title}}</option></select></label><button class="btn" :disabled="busy||!selected">Save thread</button></form><p v-if="!items.length">No saved discussions yet.</p><ul><li v-for="t in items" :key="t.post_id"><strong>{{t.title}}</strong> · {{t.post_status}} · {{t.reply_count}} replies <button class="btn btn-soft btn-sm" type="button" :disabled="busy" @click="change(t.post_id,false)">Remove</button></li></ul><p class="help">Saved entries expire 180 days after their last save. Use the discussion search to open a thread.</p></template></section></template>
