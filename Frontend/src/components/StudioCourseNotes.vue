<script setup>
import { ref, watch, onMounted } from 'vue'
import { readWorkspace, writeWorkspace } from '../utils/localWorkspace.js'
const props = defineProps({ offeringId: {type:Number,required:true}, courseName: {type:String,default:'this course'} })
const value = ref(''), status = ref(''), savedAt = ref('')
const key = () => `course-notes:${props.offeringId}`
function load() { const raw = readWorkspace(key(), '');value.value = typeof raw === 'string' ? raw.slice(0,12000) : '';status.value='';savedAt.value='' }
function save() { status.value = writeWorkspace(key(), value.value) ? 'Saved on this device' : 'Could not save (storage unavailable)';savedAt.value = new Date().toLocaleTimeString(undefined,{hour:'2-digit',minute:'2-digit'}) }
function clearNote() { if (value.value && !window.confirm('Clear your private notes for this course?')) return;value.value='';save() }
watch(()=>props.offeringId,load)
onMounted(load)
</script>
<template>
  <section class="studio-panel studio-notes-panel" aria-label="Private course notes">
    <div class="studio-section-heading"><div><span class="studio-section-kicker">JUST FOR YOU</span><h2>Class notebook</h2></div><span class="studio-count-tag">PRIVATE</span></div>
    <p class="studio-section-desc">Jot down reminders for {{courseName}}. Only visible in this browser account; never submitted to your instructor.</p>
    <label class="field"><span class="studio-notes-label">Your notes</span><textarea v-model="value" class="textarea studio-notes" maxlength="12000" rows="7" placeholder="Important concepts, questions for next lecture, revision notes…" @blur="save" /></label>
    <div class="studio-note-footer"><span role="status">{{status}}{{savedAt?' · '+savedAt:''}} <small>{{value.length}} / 12,000</small></span><div><button type="button" class="btn btn-soft btn-sm" @click="clearNote">Clear</button><button type="button" class="btn btn-primary btn-sm" @click="save">Save notes</button></div></div>
  </section>
</template>
