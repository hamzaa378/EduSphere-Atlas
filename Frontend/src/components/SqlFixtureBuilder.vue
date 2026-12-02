<script setup>
import {ref} from 'vue'
import {validateFixture,fixtureCell} from '../utils/structuredDraft.js'
const props=defineProps({modelValue:{type:String,default:''}})
const emit=defineEmits(['update:modelValue'])
const tables=ref([]),error=ref(''),source=ref(null),open=ref(false)
function begin(){error.value='';try{const value=String(props.modelValue??'').trim()?validateFixture(JSON.parse(props.modelValue)):{tables:[{name:'items',columns:['id'],rows:[[1]]}]};tables.value=value.tables.map(t=>({name:t.name,columns:[...t.columns],rows:t.rows.map(r=>r.map(v=>JSON.stringify(v)))}));source.value=props.modelValue;open.value=true}catch(e){error.value='Fix the existing JSON before opening the builder: '+e.message}}
function addTable(){if(tables.value.length<4)tables.value.push({name:'table'+(tables.value.length+1),columns:['id'],rows:[]})}
function addColumn(t){if(t.columns.length<12){t.columns.push('column'+(t.columns.length+1));t.rows.forEach(r=>r.push('null'))}}
function removeColumn(t,i){if(t.columns.length>1){t.columns.splice(i,1);t.rows.forEach(r=>r.splice(i,1))}}
function apply(){error.value='';try{if(source.value!==props.modelValue)throw new Error('Input changed while the builder was open. Reopen before applying.');const value=validateFixture({tables:tables.value.map(t=>({name:t.name,columns:t.columns,rows:t.rows.map(r=>r.map(fixtureCell))}))});emit('update:modelValue',JSON.stringify(value));open.value=false}catch(e){error.value=e.message}}
</script>
<template>
 <div class="fixture-builder"><button type="button" class="btn btn-soft btn-sm" v-if="!open" @click="begin">Open table builder</button>
 <div v-if="open" class="field"><p class="help">Cells use JSON: 42, "text", or null. Changes are local until Apply fixture.</p>
 <fieldset v-for="(t,ti) in tables" :key="ti"><legend>Table {{ti+1}}</legend><label>Table name <input v-model="t.name" class="input" maxlength="40"/></label>
 <div class="table-wrap" tabindex="0" role="region" :aria-label="`Fixture table ${ti+1}`"><table class="data-table"><thead><tr><th v-for="(c,ci) in t.columns" :key="ci"><input v-model="t.columns[ci]" class="input" :aria-label="`Column ${ci+1} name`" maxlength="40"/><button type="button" class="btn btn-soft btn-sm" :disabled="t.columns.length<=1" @click="removeColumn(t,ci)">Remove column {{ci+1}}</button></th><th>Actions</th></tr></thead><tbody><tr v-for="(r,ri) in t.rows" :key="ri"><td v-for="(c,ci) in r" :key="ci"><input v-model="r[ci]" class="input" :aria-label="`Row ${ri+1}, column ${ci+1} JSON value`"/></td><td><button type="button" class="btn btn-soft btn-sm" @click="t.rows.splice(ri,1)">Remove row {{ri+1}}</button></td></tr></tbody></table></div>
 <div class="toolbar"><button type="button" class="btn btn-soft btn-sm" :disabled="t.columns.length>=12" @click="addColumn(t)">Add column</button><button type="button" class="btn btn-soft btn-sm" :disabled="t.rows.length>=100" @click="t.rows.push(t.columns.map(()=> 'null'))">Add row</button><button type="button" class="btn btn-soft btn-sm" :disabled="tables.length<=1" @click="tables.splice(ti,1)">Remove table {{ti+1}}</button></div></fieldset>
 <div class="toolbar"><button type="button" class="btn btn-soft btn-sm" :disabled="tables.length>=4" @click="addTable">Add table</button><button type="button" class="btn btn-primary btn-sm" @click="apply">Apply fixture</button><button type="button" class="btn btn-soft btn-sm" @click="open=false;error=''">Cancel</button></div></div><p v-if="error" role="alert" class="notice notice-error">{{error}}</p></div>
</template>
<style scoped>.fixture-builder{min-width:0}.fixture-builder fieldset{min-width:0;border:1px solid var(--line,#aaa);border-radius:8px;padding:10px;margin:8px 0}.fixture-builder .input{min-width:7rem}.toolbar{flex-wrap:wrap}</style>
