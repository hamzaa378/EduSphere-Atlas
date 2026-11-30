<script setup>
import { comparisonLabels } from '../utils/outputComparison.js'
const props=defineProps({test:{type:Object,required:true}})
function changeMode(event){
 const mode=event.target.value
 props.test.comparison=mode
 if(mode==='numeric'){props.test.absolute_tolerance=1e-6;props.test.relative_tolerance=1e-6}
 else{delete props.test.absolute_tolerance;delete props.test.relative_tolerance}
}
</script>
<template>
 <label>Output comparison</label>
 <select class="select" :value="test.comparison||'exact'" @change="changeMode"><option v-for="(label,mode) in comparisonLabels" :key="mode" :value="mode">{{label}}</option></select>
 <template v-if="test.comparison==='numeric'">
  <label>Absolute tolerance</label><input v-model.number="test.absolute_tolerance" class="input" type="number" min="0" max="0.1" step="any"/>
  <label>Relative tolerance</label><input v-model.number="test.relative_tolerance" class="input" type="number" min="0" max="0.1" step="any"/>
  <small>All output tokens must be finite numbers in the same order. Default 0.000001 for each tolerance; set both to zero for exact numeric equality.</small>
 </template>
 <small v-if="test.comparison==='unordered_tokens'">Allows any token order, but preserves duplicate counts and case. Use only when ordering is not part of correctness.</small>
</template>
