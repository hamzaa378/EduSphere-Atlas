<script setup>
import {computed} from 'vue'
import {lessonDocument} from '../utils/phase25LessonDocument.js'
const props=defineProps({text:{type:String,default:''}})
const blocks=computed(()=>lessonDocument(props.text))
</script>
<template>
<div class="p25-lesson-document">
  <template v-for="(block,i) in blocks" :key="i">
    <div v-if="block.kind==='table'" class="p25-table-wrap"><table class="p25-lesson-table"><thead><tr><th v-for="(cell,j) in block.rows[0]" :key="j" scope="col">{{cell}}</th></tr></thead><tbody><tr v-for="(cells,r) in block.rows.slice(1)" :key="r"><td v-for="(cell,j) in cells" :key="j">{{cell}}</td></tr></tbody></table></div>
    <pre v-else-if="block.kind==='code'" class="p25-lesson-code"><code>{{block.text}}</code></pre>
    <div v-else-if="block.kind==='equation'" class="p25-lesson-equation" role="group" aria-label="Equation written in text notation">{{block.text}}</div>
    <div v-else :class="['p25-lesson-line',`p25-${block.kind}`,block.level?`p25-h${block.level}`:'']">
      <span v-if="block.kind==='bullet'" aria-hidden="true">• </span>
      <span v-if="block.kind==='number'">{{block.number}}. </span>
      <template v-for="(part,j) in block.parts" :key="j">
        <strong v-if="part.kind==='bold'">{{part.text}}</strong>
        <em v-else-if="part.kind==='italic'">{{part.text}}</em>
        <code v-else-if="part.kind==='code'">{{part.text}}</code>
        <a v-else-if="part.kind==='link'" :href="part.href" target="_blank" rel="noopener noreferrer">{{part.text}}</a>
        <span v-else>{{part.text}}</span>
      </template>
    </div>
  </template>
  <p v-if="!blocks.length" class="help">No lesson text yet.</p>
</div>
</template>
<style scoped>
.p25-lesson-document{max-width:100%;overflow-wrap:anywhere;line-height:1.65}
.p25-lesson-line{margin:.35em 0;white-space:pre-wrap}.p25-heading{font-weight:700;margin:1em 0 .4em}.p25-h1{font-size:1.35rem}.p25-h2{font-size:1.18rem}.p25-h3{font-size:1.05rem}
.p25-bullet,.p25-number{padding-left:14px}.p25-quote{border-left:3px solid var(--primary,#457acc);padding-left:12px;color:var(--muted,#64748b)}
.p25-lesson-code,.p25-lesson-equation{display:block;max-width:100%;white-space:pre-wrap;overflow-wrap:anywhere;overflow:auto;background:var(--surface-muted,#f1f5f9);padding:12px;border-radius:8px;margin:.6em 0;font:13px/1.6 Consolas,monospace}
.p25-lesson-equation{border-left:3px solid #64748b}
.p25-table-wrap{overflow-x:auto;max-width:100%;margin:10px 0}.p25-lesson-table{border-collapse:collapse;width:100%;min-width:280px;font-size:.93rem}
.p25-lesson-table th,.p25-lesson-table td{border:1px solid var(--border,#cbd5e1);text-align:left;padding:8px 10px}.p25-lesson-table th{background:var(--surface-muted,#f1f5f9)}
</style>
