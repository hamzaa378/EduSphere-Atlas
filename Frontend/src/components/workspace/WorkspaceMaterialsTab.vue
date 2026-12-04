<script setup>
import { computed, reactive, ref } from 'vue'
import { filterMaterials } from '../../utils/lmsActivityFilters.js'
import VersionedResourceLibrary from './VersionedResourceLibrary.vue'
import SectionCard from '../SectionCard.vue'
import DataTable from '../DataTable.vue'
import FileUrlField from '../FileUrlField.vue'
import { api } from '../../services/api.js'
import { toast } from '../../stores/toast.js'
import { safeExternalUrl } from '../../utils/safeLinks.js'
import StatusBadge from '../StatusBadge.vue'
import { MATERIAL_TYPES, displayLabel } from '../../utils/format.js'
const props=defineProps({offeringId:Number,materials:{type:Array,default:()=>[]},canCreate:Boolean,blockedMessage:{type:String,default:''}})
const emit=defineEmits(['refresh'])
const pending=ref(false)
const query=ref(''),typeFilter=ref('ALL')
const filtered=computed(()=>filterMaterials(props.materials,{query:query.value,type:typeFilter.value}))
const form=reactive({material_title:'',material_type:'PDF',material_url:''})
async function create(){if(form.material_url && !safeExternalUrl(form.material_url)){toast.error('Use a valid http:// or https:// resource URL.');return}pending.value=true;try{await api.materials.create({offering_id:props.offeringId,...form});toast.success('Material created.');Object.assign(form,{material_title:'',material_type:'PDF',material_url:''});emit('refresh')}catch(e){toast.error(e.message)}finally{pending.value=false}}
</script>
<template>
  <VersionedResourceLibrary :offering-id="offeringId" :can-create="canCreate" />
  <div v-if="!canCreate && blockedMessage" class="notice notice-info">{{ blockedMessage }}</div>
  <SectionCard v-if="canCreate" title="Add course material">
    <form class="form-grid form-grid-3" @submit.prevent="create">
      <div class="field"><label>Title</label><input v-model="form.material_title" class="input" required /></div>
      <div class="field"><label>Type</label><select v-model="form.material_type" class="select"><option v-for="x in MATERIAL_TYPES" :key="x" :value="x">{{ displayLabel(x) }}</option></select></div>
      <div class="field"><label>Storage</label><div class="notice notice-info">Hosted resource link</div></div>
      <FileUrlField v-model="form.material_url" label="Resource URL" />
      <div class="field full"><button class="btn btn-primary" type="submit" :disabled="pending">{{pending?'Creating…':'Create material'}}</button></div>
    </form>
  </SectionCard>
  <SectionCard title="Course materials">
    <div class="form-grid form-grid-3"><label class="field">Find a resource<input v-model="query" type="search" class="input" placeholder="Resource title" /></label><label class="field">Material type<select v-model="typeFilter" class="select"><option value="ALL">All types</option><option v-for="t in MATERIAL_TYPES" :key="t" :value="t">{{displayLabel(t)}}</option></select></label></div>
    <p class="help" role="status">{{filtered.length}} of {{materials.length}} resources</p>
    <DataTable :rows="filtered" :searchable="false" :columns="[{key:'material_title',label:'Title'},{key:'material_type',label:'Material type'},{key:'uploaded_at',label:'Uploaded'},{key:'material_url',label:'Resource'}]">
      <template #cell-material_type="{value}"><StatusBadge :value="value" /></template><template #cell-material_url="{ value }"><a v-if="safeExternalUrl(value)" :href="safeExternalUrl(value)" target="_blank" rel="noopener noreferrer" class="table-link">Open resource</a><span v-else>—</span></template>
    </DataTable>
  </SectionCard>
</template>
