<script setup>
import { ref, computed, watch } from 'vue'
import { getAuthEpoch } from '../services/http.js'
import { auth } from '../stores/auth.js'
import { toast } from '../stores/toast.js'
import { loadPresets, savePreset, deletePreset, cleanPreset, importPresetBundle } from '../utils/assessmentPresets.js'
const props=defineProps({kind:{type:String,required:true},value:{type:Object,required:true}})
const emit=defineEmits(['apply'])
const owner=computed(()=>auth.state.user?.role==='INSTRUCTOR'?auth.state.user?.username:null)
const name=ref(''), selected=ref(''), list=ref([])
function reload(){list.value=loadPresets(owner.value,props.kind)}
watch([owner,()=>props.kind],reload,{immediate:true})
function save(){
  const result=savePreset(owner.value,props.kind,name.value,props.value)
  if (!result.ok){toast.error(result.error);return}
  name.value='';reload();toast.success('Local practice preset saved on this device.')
}
function apply(){const chosen=list.value.find(x=>x.name===selected.value);if(!chosen)return
  emit('apply',{...chosen.value});toast.success('Preset loaded. Review the fields before creating the activity.')}
function exportPresets(){const safe=list.value.map(x=>({name:x.name,value:cleanPreset(props.kind,x.value)}));const blob=new Blob([JSON.stringify({format:'edusphere-practice-presets-v1',kind:props.kind,items:safe},null,2)],{type:'application/json'});const url=URL.createObjectURL(blob);const link=document.createElement('a');link.href=url;link.download=`edusphere-${props.kind}-presets.json`;link.click();setTimeout(()=>URL.revokeObjectURL(url),1000)}
async function importPresets(event){const file=event.target.files?.[0];event.target.value='';if(!file)return;const epoch=getAuthEpoch(),currentOwner=owner.value,kind=props.kind;try{if(file.size>25000)throw new Error('Maximum import size: 25 KB.');const doc=JSON.parse(await file.text());if(epoch!==getAuthEpoch()||currentOwner!==owner.value||kind!==props.kind)return;if(doc.format!=='edusphere-practice-presets-v1'||doc.kind!==props.kind||!Array.isArray(doc.items)||doc.items.length>20)throw new Error('Invalid preset file or assessment kind.');if(!window.confirm(`Import ${doc.items.length} local practice presets? Names matching existing presets will be replaced.`))return;const result=importPresetBundle(owner.value,props.kind,doc);if(!result.ok)throw new Error(result.error);reload();toast.success(`${result.imported_count} local presets imported. Review before using.`)}catch(e){reload();toast.error(e.message)}}
function remove(){if(!selected.value)return
  if(!window.confirm(`Delete the local preset "${selected.value}"?`))return
  if(deletePreset(owner.value,props.kind,selected.value)){selected.value='';reload();toast.success('Preset deleted from this browser.')}
}
</script>
<template>
  <div v-if="owner" class="field full" style="padding:12px;border:1px solid var(--border-color,#ccd8e4);border-radius:10px">
    <strong>Reusable practice presets</strong>
    <p class="help">Saved only in this browser. Presets never include due dates, official grading components, hidden coding tests or student information. Review fields before publishing.</p>
    <div style="display:flex;flex-wrap:wrap;align-items:end;gap:8px">
      <label style="flex:1 1 170px">New preset name<input v-model="name" maxlength="65" class="input" placeholder="e.g. Weekly practice" /></label>
      <button type="button" class="btn btn-secondary" :disabled="!name.trim()" @click="save">Save preset</button>
      <label style="flex:1 1 180px">Existing preset<select v-model="selected" class="select"><option value="">Choose preset</option><option v-for="p in list" :key="p.name" :value="p.name">{{p.name}}</option></select></label>
      <button type="button" class="btn btn-soft" :disabled="!selected" @click="apply">Apply preset</button>
      <button type="button" class="btn btn-soft" :disabled="!selected" @click="remove">Delete</button><button type="button" class="btn btn-secondary" :disabled="!list.length" @click="exportPresets">Export templates</button><label class="btn btn-soft" style="cursor:pointer">Import templates<input type="file" accept=".json,application/json" style="display:none" @change="importPresets" /></label>
    </div>
  </div>
</template>
