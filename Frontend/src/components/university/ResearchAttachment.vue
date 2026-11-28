<script setup>
import {ref,onBeforeUnmount,onMounted} from 'vue'
import {university as u} from '../../services/university.js'
import {getAuthEpoch} from '../../services/http.js'
const props=defineProps({student:Number,semester:Number,milestone:Number,version:Number})
const emit=defineEmits(['changed'])
const meta=ref(null),file=ref(null),busy=ref(false),error=ref('');let active=true
onBeforeUnmount(()=>{active=false})
const args=()=>[props.student,props.semester,props.milestone,props.version]
async function run(fn){if(busy.value)return;const epoch=getAuthEpoch(),ok=()=>active&&epoch===getAuthEpoch();busy.value=true;error.value='';try{await fn(ok)}catch(x){if(ok())error.value=x.message||'Attachment request failed.'}finally{if(ok())busy.value=false}}
async function load(){await run(async ok=>{const d=await u.researchAttachment(...args());if(ok())meta.value=d})}
function choose(e){const f=e.target.files?.[0];file.value=f&&f.size<=2097152&&f.name.toLowerCase().endsWith('.pdf')?f:null;if(f&&!file.value)error.value='Choose a PDF of at most 2 MiB.'}
async function upload(){if(!file.value||!meta.value?.upload_allowed||!window.confirm('Attach this immutable PDF to this evidence version?'))return;await run(async ok=>{const data=new FormData();data.append('file',file.value);data.append('expected_revision',String(meta.value.project_revision));data.append('confirm','true');await u.uploadResearchAttachment(...args(),data);if(ok()){file.value=null;emit('changed')}})}
async function download(){if(!window.confirm('Save a private unscanned PDF to this device? Open only if you trust the sender.'))return;await run(async ok=>{const blob=await u.downloadResearchAttachment(...args());if(!ok())return;const url=URL.createObjectURL(blob),a=document.createElement('a');a.href=url;a.download='research-evidence.pdf';document.body.appendChild(a);a.click();a.remove();setTimeout(()=>URL.revokeObjectURL(url),1000)})}
onMounted(load)
</script>
<template><div class="attachment"><strong>Research PDF</strong><p v-if="error" role="alert">{{error}}</p><p v-if="busy" role="status">Working…</p><template v-if="meta?.attachment"><p>{{meta.attachment.size_bytes}} bytes · {{meta.attachment.created_at}}</p><small>SHA-256: {{meta.attachment.sha256}}</small><button class="btn btn-soft" :disabled="busy" @click="download">Download PDF</button></template><template v-else-if="meta?.upload_allowed"><label>PDF (max 2 MiB; no malware scan)<input type="file" accept="application/pdf,.pdf" :disabled="busy" @change="choose"></label><button class="btn btn-soft" :disabled="busy||!file" @click="upload">Attach PDF</button></template><p v-else-if="meta">No PDF attached.</p><button v-else class="btn btn-soft" :disabled="busy" @click="load">Reload attachment</button></div></template>
<style scoped>.attachment{display:grid;gap:.3rem;border-top:1px solid #8795a54f;padding-top:.5rem;overflow-wrap:anywhere}button{justify-self:start}</style>
