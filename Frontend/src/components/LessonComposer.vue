<script setup>
import {ref,computed,nextTick,watch} from 'vue'
import LessonDocument from './LessonDocument.vue'
import {insertLessonTool,lessonTools,lessonWordCount,MAX_LESSON_CHARS} from '../utils/phase25LessonDocument.js'
const props=defineProps({modelValue:{type:String,default:''},disabled:Boolean})
const emit=defineEmits(['update:modelValue'])
const textarea=ref(null),preview=ref(true),message=ref('')
const body=computed({get:()=>props.modelValue,set:value=>emit('update:modelValue',String(value).slice(0,MAX_LESSON_CHARS))})
const words=computed(()=>lessonWordCount(body.value))
async function insert(kind){
 try{
  const input=textarea.value
  const result=insertLessonTool(body.value,kind,input?.selectionStart,input?.selectionEnd)
  body.value=result.text;message.value='';await nextTick();input?.focus();input?.setSelectionRange(result.caret,result.caret)
 }catch(e){message.value=e.message}
}
watch(()=>props.modelValue,()=>{message.value=''})
</script>
<template>
<div class="p25-composer">
  <div class="p25-composer-tools" role="toolbar" aria-label="Lesson formatting tools"><button v-for="tool in lessonTools" :key="tool.key" type="button" class="btn btn-soft btn-sm" :disabled="disabled" @click="insert(tool.key)">{{tool.label}}</button><button type="button" class="btn btn-secondary btn-sm" :aria-pressed="preview" @click="preview=!preview">{{preview?'Hide':'Show'}} preview</button></div>
  <textarea ref="textarea" v-model="body" class="textarea" :disabled="disabled" rows="10" maxlength="4000" aria-label="Lesson content editor" placeholder="Write a lesson. Add headings, lists, explanations, code, equations in text notation, and HTTPS reading links."/>
  <div class="p25-composer-meta"><span>{{body.length}}/4000 characters · {{words}} words</span><span>Safe formatted text; no embedded HTML or executable content</span></div>
  <p v-if="message" role="alert" class="notice notice-error">{{message}}</p>
  <div v-if="preview" class="p25-composer-preview" aria-label="Preview of lesson content"><strong>Student reading preview</strong><LessonDocument :text="body"/></div>
</div>
</template>
<style scoped>
.p25-composer-tools{display:flex;gap:6px;flex-wrap:wrap;margin-bottom:8px}.p25-composer .textarea{width:100%;min-height:180px}
.p25-composer-meta{display:flex;justify-content:space-between;gap:10px;flex-wrap:wrap;color:var(--muted,#64748b);font-size:12px;margin:5px 0 10px}
.p25-composer-preview{border:1px solid var(--border,#cbd5e1);padding:14px;border-radius:10px;max-height:420px;overflow:auto}
</style>
