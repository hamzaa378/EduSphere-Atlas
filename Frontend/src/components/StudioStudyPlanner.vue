<script setup>
import { computed, onMounted, onUnmounted, ref, watch } from 'vue'
import { persistTasks, loadWorkspace } from '../utils/learningWorkspace.js'
import { getAuthEpoch } from '../services/http.js'
import { exportStudyTasks, importStudyTasks, addScheduledTask } from '../utils/studyPlanner.js'
const props = defineProps({ username: { type: String, required: true } })
const title = ref(''), date = ref(''), tasks = ref([]), showingDone = ref(false), saved = ref(true), importError=ref(''), importMessage=ref(''), fileInput=ref(null)
let generation=0
const pending = computed(() => tasks.value.filter(t => !t.done).sort((a,b) => (a.date || '9999').localeCompare(b.date || '9999')))
const completed = computed(() => tasks.value.filter(t => t.done))
function sync() { tasks.value = loadWorkspace(props.username).tasks }
function save() { saved.value = persistTasks(props.username, tasks.value); window.dispatchEvent(new Event('edusphere:workspace-changed')) }
function add() {
  const trimmed = title.value.trim()
  if (!trimmed || tasks.value.length >= 100) return
  tasks.value = [{ id: `${Date.now()}_${Math.random().toString(36).slice(2, 7)}`, title: trimmed.slice(0, 140), date: date.value || '', done: false }, ...tasks.value]
  title.value = ''; date.value = ''; save()
}
function toggle(id) { tasks.value = tasks.value.map(t => t.id === id ? { ...t, done: !t.done } : t); save() }
function remove(id) { tasks.value = tasks.value.filter(t => t.id !== id); save() }
function exportTasks() {
  const blob = new Blob([exportStudyTasks(tasks.value)], {type:'application/json'})
  const url = URL.createObjectURL(blob)
  const a = document.createElement('a'); a.href = url; a.download = 'edusphere-study-planner.json';a.click()
  setTimeout(() => URL.revokeObjectURL(url), 0)
}
function addAcademicTask(event,timezone){
  importError.value='';importMessage.value=''
  try { const result=addScheduledTask(tasks.value,event,timezone);if(result.added){tasks.value=result.tasks;save()};importMessage.value=result.added?'Academic activity copied to your local checklist.':'This activity is already in your local checklist.' }
  catch(e){importError.value=e.message}
}
defineExpose({addAcademicTask})
async function importTasks(event) {
  const ticket=++generation,owner=props.username,epoch=getAuthEpoch(),current=()=>ticket===generation&&owner===props.username&&epoch===getAuthEpoch()
  importError.value = ''; importMessage.value = ''
  const file = event.target.files?.[0]
  if (!file) return
  try {
    if (file.size > 150000) throw new Error('Planner file is too large.')
    const text=await file.text();if(!current())return
    const result = importStudyTasks(text, tasks.value)
    tasks.value = result.tasks
    save()
    importMessage.value = `${result.added} task(s) imported. Existing tasks were preserved.`
  } catch(e) { if(current())importError.value = e.message }
  finally { if(current())event.target.value = '' }
}
watch(() => props.username,()=>{generation++;title.value='';date.value='';showingDone.value=false;importError.value='';importMessage.value='';saved.value=true;if(fileInput.value)fileInput.value.value='';sync()},{flush:'sync'})
onUnmounted(()=>{generation++})
onMounted(sync)
</script>
<template>
  <section class="studio-panel studio-planner">
    <div class="studio-section-heading"><div><span class="studio-section-kicker">YOUR PLAN</span><h2>Study checklist</h2></div><span class="studio-count-tag">{{ pending.length }} left</span></div>
    <p class="studio-section-desc">Break a big week into smaller wins. Saved in this browser only.</p>
    <form class="studio-task-form" @submit.prevent="add"><input v-model="title" maxlength="140" aria-label="New study task" placeholder="What will you work on?" required><input v-model="date" type="date" aria-label="Optional due date"><button class="studio-task-add" type="submit" aria-label="Add study task" :disabled="tasks.length >= 100">+</button></form>
    <div class="studio-planner-tools"><button type="button" class="studio-text-control" @click="exportTasks">↧ Export tasks</button><button type="button" class="studio-text-control" @click="fileInput?.click()">↥ Import tasks</button><input ref="fileInput" class="studio-visually-hidden" type="file" accept="application/json,.json" aria-label="Import study tasks JSON" @change="importTasks" /></div>
    <div v-if="importError" class="notice notice-error" role="alert">{{importError}}</div>
    <div v-if="importMessage" class="notice notice-info" role="status">{{importMessage}}</div>
    <div v-if="!saved" class="notice notice-warning">Browser storage is unavailable; your task changes may not persist.</div>
    <div v-if="pending.length" class="studio-task-list"><div v-for="task in pending" :key="task.id" class="studio-task"><button type="button" class="studio-check" :aria-label="`Complete ${task.title}`" @click="toggle(task.id)"></button><div class="studio-task-copy"><strong>{{ task.title }}</strong><small v-if="task.date">Target {{ task.date }}</small></div><button type="button" class="studio-task-delete" :aria-label="`Remove ${task.title}`" @click="remove(task.id)">×</button></div></div>
    <div v-else class="studio-soft-empty">Add your first task to plan a focused study session.</div>
    <button v-if="completed.length" type="button" class="studio-text-control" @click="showingDone = !showingDone">{{ showingDone ? 'Hide' : 'View' }} completed ({{ completed.length }})</button>
    <div v-if="showingDone" class="studio-task-list"><div v-for="task in completed" :key="task.id" class="studio-task studio-task-done"><button type="button" class="studio-check checked" :aria-label="`Reopen ${task.title}`" @click="toggle(task.id)">✓</button><div class="studio-task-copy"><strong>{{ task.title }}</strong></div><button type="button" class="studio-task-delete" :aria-label="`Remove ${task.title}`" @click="remove(task.id)">×</button></div></div>
  </section>
</template>
