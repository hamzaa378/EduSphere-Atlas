<script setup>
import {ref,computed} from 'vue'
const props=defineProps({row:{required:true}})
const emit=defineEmits(['save','cancel'])
const kinds=['MCQ_SINGLE','MCQ_MULTI','TRUE_FALSE','CODING']
const initial=props.row&&typeof props.row==='object'&&!Array.isArray(props.row)?JSON.parse(JSON.stringify(props.row)):{}
const advanced=['NUMERICAL','SHORT_TEXT','FILL_BLANK','LONG_TEXT','ORDERING','MATCHING']
const draft=ref(initial),raw=ref(advanced.includes(initial.question_type)),json=ref(advanced.includes(initial.question_type)?JSON.stringify(initial,null,2):''),error=ref('')
function setup(){
 if(!kinds.includes(draft.value.question_type))draft.value.question_type='MCQ_SINGLE'
 if(!Array.isArray(draft.value.options))draft.value.options=[]
 draft.value.options=draft.value.options.slice(0,12).map(o=>({text:typeof o?.text==='string'?o.text:'',correct:o?.correct===true}))
 while(draft.value.options.length<2)draft.value.options.push({text:'',correct:false})
 if(typeof draft.value.question_text!=='string')draft.value.question_text=''
 if(typeof draft.value.topic!=='string')draft.value.topic=''
 if(!['YES','NO'].includes(draft.value.true_false_correct))draft.value.true_false_correct='YES'
 if(!draft.value.coding_config||typeof draft.value.coding_config!=='object')draft.value.coding_config={languages:['python'],tests:[{input:'',expected_output:'',weight:1,hidden:false}]}
}
if(!raw.value)setup()
const isChoice=computed(()=>['MCQ_SINGLE','MCQ_MULTI'].includes(draft.value.question_type))
function markCorrect(i){if(draft.value.question_type==='MCQ_SINGLE')draft.value.options.forEach((option,index)=>option.correct=index===i)}
function formRow(){const v=draft.value;const row={question_type:v.question_type,question_text:v.question_text||'',topic:v.topic||''};if(isChoice.value)row.options=v.options;else if(v.question_type==='TRUE_FALSE')row.true_false_correct=v.true_false_correct;else row.coding_config=v.coding_config;return row}
function switchRaw(){if(raw.value){try{const value=JSON.parse(json.value);if(!value||typeof value!=='object'||Array.isArray(value))throw new Error('Expected one question object.');if(advanced.includes(value.question_type))throw new Error('This question type uses the JSON editor.');draft.value=value;setup();raw.value=false;error.value=''}catch(e){error.value=e.message}}else{json.value=JSON.stringify(formRow(),null,2);raw.value=true;error.value=''}}
function save(){try{const row=raw.value?JSON.parse(json.value):formRow();if(!row||typeof row!=='object'||Array.isArray(row))throw new Error('Expected one question object.');delete row.import_row_error;emit('save',row)}catch(e){error.value=e.message}}
</script>
<template>
 <div class="notice notice-info" aria-label="Staged question editor">
  <p v-if="initial.import_row_error" role="status">Original CSV problem: {{initial.import_row_error}}. Repair the question here; nothing is saved until import.</p>
  <div class="toolbar"><button type="button" class="btn btn-secondary" @click="switchRaw">{{raw?'Use form':'Edit JSON instead'}}</button></div>
  <textarea v-if="raw" v-model="json" rows="12" class="textarea" aria-label="Question JSON"/>
  <div v-else class="form-grid">
   <div class="field"><label>Question type</label><select v-model="draft.question_type" class="select"><option v-for="kind in kinds" :key="kind" :value="kind">{{kind.replaceAll('_',' ')}}</option></select></div>
   <div class="field"><label>Topic (optional)</label><input v-model="draft.topic" class="input" maxlength="80"/></div>
   <div class="field full"><label>Question text</label><textarea v-model="draft.question_text" class="textarea" rows="4" maxlength="12000"/></div>
   <template v-if="isChoice">
    <div v-for="(option,i) in draft.options" :key="i" class="field full"><div class="toolbar"><input v-if="draft.question_type==='MCQ_SINGLE'" type="radio" name="import-correct" :checked="option.correct" @change="markCorrect(i)" :aria-label="`Correct choice ${i+1}`"/><input v-else type="checkbox" v-model="option.correct" :aria-label="`Correct choice ${i+1}`"/><input class="input" v-model="option.text" :placeholder="`Choice ${i+1}`" maxlength="1000"/><button class="btn btn-soft" type="button" :disabled="draft.options.length<=2" @click="draft.options.splice(i,1)">Remove</button></div></div>
    <button class="btn btn-secondary" type="button" :disabled="draft.options.length>=12" @click="draft.options.push({text:'',correct:false})">Add choice</button>
   </template>
   <div v-else-if="draft.question_type==='TRUE_FALSE'" class="field"><label>Correct answer</label><select v-model="draft.true_false_correct" class="select"><option value="YES">True</option><option value="NO">False</option></select></div>
   <template v-else><div class="field full"><p>Use the JSON editor to repair the coding test configuration and allowed languages. Existing configuration is retained.</p></div></template>
  </div>
  <p v-if="error" class="notice notice-error" role="alert">{{error}}</p>
  <div class="toolbar"><button class="btn btn-primary" type="button" @click="save">Save row and revalidate</button><button class="btn btn-soft" type="button" @click="emit('cancel')">Cancel</button></div>
 </div>
</template>
