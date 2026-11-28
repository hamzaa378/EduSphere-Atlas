<script setup>
import {computed,onMounted,onUnmounted,ref} from 'vue'
import {buildPreviewSource} from '../utils/webStudio.js'
const props=defineProps({modelValue:{type:Object,default:()=>({html:'',css:'',js:''})},readonly:Boolean})
const emit=defineEmits(['update:modelValue'])
const tab=ref('html'),srcdoc=ref(''),error=ref(''),logs=ref([]),previewToken=ref(''),frame=ref(null)
const draft=computed({get:()=>props.modelValue?.[tab.value]||'',set:v=>emit('update:modelValue',{...props.modelValue,[tab.value]:v})})
function run(){
  error.value='';logs.value=[]
  const id=(typeof crypto!=='undefined'&&crypto.randomUUID)?crypto.randomUUID():'webassignment'+Date.now()
  try{srcdoc.value=buildPreviewSource(props.modelValue,id);previewToken.value=id}
  catch(e){error.value=e.message}
}
function onMessage(event){
  if(event.source!==frame.value?.contentWindow)return
  const data=event.data
  if(!data||data.edusphereWebStudio!==previewToken.value||!['log','warn','error'].includes(data.kind)||typeof data.message!=='string')return
  if(logs.value.length<80)logs.value.push(`${data.kind}: ${data.message.slice(0,1000)}`)
}
onMounted(()=>window.addEventListener('message',onMessage))
onUnmounted(()=>window.removeEventListener('message',onMessage))
</script>
<template>
  <div class="web-assignment-editor">
    <p>HTML, CSS and browser JavaScript. Preview runs in an isolated frame with a bounded console; the project is <strong>manually graded</strong>.</p>
    <div class="toolbar"><button v-for="name in ['html','css','js']" :key="name" class="btn btn-soft btn-sm" type="button" :aria-pressed="tab===name" @click="tab=name">{{name.toUpperCase()}}</button></div>
    <label :for="`web-assignment-${tab}`">{{tab.toUpperCase()}} source</label>
    <textarea :id="`web-assignment-${tab}`" v-model="draft" :readonly="readonly" class="textarea web-edit" rows="12" maxlength="40000" spellcheck="false"/>
    <div class="toolbar"><button type="button" class="btn btn-soft btn-sm" @click="run">Run isolated preview</button><span v-if="error" class="notice notice-error" role="alert">{{error}}</span></div>
    <iframe v-if="srcdoc" ref="frame" :srcdoc="srcdoc" sandbox="allow-scripts" title="Isolated web assignment preview" class="web-preview"/>
    <pre v-if="srcdoc" class="web-console" aria-live="polite">{{logs.length?logs.join('\n'):'No console messages yet.'}}</pre>
  </div>
</template>
<style scoped>
.web-assignment-editor{display:grid;gap:.7rem;min-width:0}.web-edit{font:13px/1.5 Consolas,monospace;background:#111827;color:#d5e9ed;max-width:100%;box-sizing:border-box}.web-preview{display:block;width:100%;min-height:280px;background:#fff;border:1px solid #93b0ae;border-radius:8px}.toolbar{display:flex;gap:.6rem;align-items:center;flex-wrap:wrap}.web-console{background:#111827;color:#d4ebe0;min-height:2rem;max-height:160px;overflow:auto;border-radius:8px;padding:.7rem;font:12px/1.5 Consolas,monospace}
</style>
