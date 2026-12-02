<script setup>
import {computed} from 'vue'
import {verdictSummary} from '../utils/verdictSummary.js'
const props=defineProps({note:{default:''}})
const summary=computed(()=>verdictSummary(props.note))
const labels={pass:'Passed',wrong_output:'Wrong output',runtime_error:'Runtime error',time_limit:'Time limit',output_limit:'Output limit',compile_error:'Compilation error'}
const total=computed(()=>Object.values(summary.value.counts||{}).reduce((a,b)=>a+b,0))
</script>
<template><div class="verdict-breakdown"><p>{{summary.note||'—'}}</p><details v-if="summary.counts"><summary>{{summary.counts.pass}} / {{total}} cases passed · automatic evidence</summary><div v-for="(value,key) in summary.counts" :key="key" class="verdict-row"><span>{{labels[key]}}</span><meter min="0" :max="total" :value="value" :aria-label="labels[key]"/><span>{{value}}</span></div><small>Case counts, not weighted marks. Instructor adjustments are separate.</small></details><small v-else>No detailed verdict evidence recorded.</small></div></template>
<style scoped>.verdict-row{display:grid;grid-template-columns:minmax(6rem,1fr) minmax(3rem,1fr) 2ch;gap:.4rem;align-items:center}.verdict-row meter{width:100%}.verdict-breakdown p{margin:0;white-space:pre-wrap;overflow-wrap:anywhere}</style>
