<script setup>
import { computed, onMounted, onUnmounted, ref, watch } from 'vue'
import { loadWorkspace, saveWorkspace } from '../utils/learningWorkspace.js'
import { auth } from '../stores/auth.js'
const props = defineProps({ offeringId: { type: [String, Number], default: '' }, courseLabel: { type: String, default: '' } })
const username = computed(() => auth.state.user?.username || 'guest')
const memoKey = computed(() => props.offeringId ? `course_${props.offeringId}` : 'general')
function getNote() { return String(loadWorkspace(username.value).notes?.[memoKey.value] || '') }
const note = ref(getNote()), saveStatus = ref(''), totalSeconds = ref(25*60), remaining = ref(25*60), running = ref(false), sessionCount = ref(0)
const timeLabel = computed(() => `${String(Math.floor(remaining.value/60)).padStart(2,'0')}:${String(remaining.value%60).padStart(2,'0')}`)
let timer = null
function saveNote() {
  const value = loadWorkspace(username.value)
  value.notes = { ...(value.notes || {}), [memoKey.value]: note.value.slice(0, 5000) }
  saveStatus.value = saveWorkspace(username.value, value) ? 'Saved in this browser' : 'Could not save in this browser'
}
function setMinutes(mins) { pause(); totalSeconds.value = mins*60; remaining.value = totalSeconds.value }
function pause() { running.value = false; if (timer) { clearInterval(timer); timer = null } }
function start() {
  if (running.value) return
  running.value = true
  let last = Date.now()
  timer = setInterval(() => {
    const now = Date.now(); const elapsed = Math.floor((now-last)/1000)
    if (elapsed <= 0) return
    last += elapsed*1000; remaining.value = Math.max(0, remaining.value-elapsed)
    if (!remaining.value) { pause(); sessionCount.value++ }
  }, 250)
}
function reset() { pause(); remaining.value = totalSeconds.value }
watch([memoKey, username], () => { note.value = getNote(); saveStatus.value = '' })
onUnmounted(pause)
</script>
<template>
  <div class="studio-tools-grid" :class="{'studio-tools-course':offeringId}">
    <section class="studio-panel studio-note-panel"><div class="studio-section-heading"><div><span class="studio-section-kicker">PRIVATE SCRATCHPAD</span><h2>{{courseLabel ? 'Notes for this class' : 'My quick notes'}}</h2></div><span class="studio-count-tag">Local only</span></div><p class="studio-section-desc">Capture ideas or revision points. Notes are not submitted or shared with instructors.</p><label class="sr-only" :for="`note_${memoKey}`">Personal notes</label><textarea :id="`note_${memoKey}`" v-model="note" class="studio-note-input" maxlength="5000" placeholder="Write a short study note…" @blur="saveNote"></textarea><div class="studio-note-actions"><small>{{note.length}} / 5000 characters</small><span v-if="saveStatus" role="status">{{saveStatus}}</span><button type="button" class="btn btn-secondary btn-sm" @click="saveNote">Save notes</button></div></section>
    <section v-if="!offeringId" class="studio-panel studio-timer-panel"><div class="studio-section-heading"><div><span class="studio-section-kicker">A QUIET MOMENT</span><h2>Focus timer</h2></div><span class="studio-count-tag">{{sessionCount}} completed</span></div><p class="studio-section-desc">Use timed study blocks. The timer runs while this page is open.</p><div class="studio-timer-face" role="timer" :aria-label="`${timeLabel} remaining`">{{timeLabel}}</div><div class="studio-timer-presets"><button v-for="mins in [15,25,50]" :key="mins" type="button" :class="{active:totalSeconds===mins*60}" @click="setMinutes(mins)">{{mins}} min</button></div><div class="studio-timer-actions"><button type="button" class="btn btn-primary" @click="running ? pause() : start()">{{running?'Pause':'Start focus'}}</button><button type="button" class="btn btn-secondary" @click="reset">Reset</button></div><small class="studio-timer-tip">No notifications or tracking. Your academic records are unaffected.</small></section>
  </div>
</template>
