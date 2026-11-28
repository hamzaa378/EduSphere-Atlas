<script setup>
import { computed, onMounted, onUnmounted, ref } from 'vue'
import { readWorkspace, writeWorkspace } from '../utils/localWorkspace.js'
const duration = ref(25), left = ref(25*60), running = ref(false), completed = ref(0)
const label = computed(() => `${String(Math.floor(left.value/60)).padStart(2,'0')}:${String(left.value%60).padStart(2,'0')}`)
const progress = computed(() => Math.round((1-left.value/(duration.value*60))*100))
let interval = null, endAt = 0
function stopTicker() { if (interval !== null) {clearInterval(interval); interval=null} }
function tick() {
  left.value = Math.max(0,Math.ceil((endAt-Date.now())/1000))
  if(left.value===0) {stopTicker();running.value=false;completed.value+=1;writeWorkspace('focus-sessions',completed.value)}
}
function start() { if (running.value || left.value===0) return;endAt=Date.now()+left.value*1000;running.value=true;stopTicker();interval=setInterval(tick,250) }
function pause() { if(!running.value)return;tick();running.value=false;stopTicker() }
function reset() {running.value=false;stopTicker();left.value=duration.value*60}
function select(minutes) {duration.value=minutes;reset()}
onMounted(()=>{ const n=Number(readWorkspace('focus-sessions',0));completed.value=Number.isInteger(n)&&n>=0?n:0 })
onUnmounted(stopTicker)
</script>
<template>
<section class="studio-panel studio-focus-panel">
  <div class="studio-section-heading"><div><span class="studio-section-kicker">DEEP WORK</span><h2>Focus studio</h2></div><span class="studio-count-tag">{{completed}} sessions</span></div>
  <p class="studio-section-desc">A distraction-free timer for reading, revision, and coding practice.</p>
  <div class="studio-focus-clock" role="timer" :aria-label="`${label} remaining in focus session`" :style="{'--focus-progress': `${progress}%`}"><span>FOCUS SESSION</span><strong>{{label}}</strong><small>{{progress}}% completed</small></div>
  <div class="studio-focus-presets" role="group" aria-label="Focus duration"><button v-for="m in [15,25,45]" :key="m" type="button" :aria-pressed="duration===m" :disabled="running" @click="select(m)">{{m}} min</button></div>
  <div class="studio-focus-actions"><button type="button" class="btn btn-primary" @click="running?pause():start()">{{running?'Pause':'Start focus'}}</button><button type="button" class="btn btn-soft" @click="reset">Reset</button></div>
  <small class="studio-focus-disclaimer">Keep this tab open for the active session. The completed-session count is saved on this device.</small>
</section>
</template>
