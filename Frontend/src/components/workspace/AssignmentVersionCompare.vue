<script setup>
import { computed, ref, watch, onUnmounted } from 'vue'
import { api } from '../../services/api.js'
import { getAuthEpoch } from '../../services/http.js'
import { auth } from '../../stores/auth.js'
import { groupVersions, comparablePair, summarizeText, lineDiff } from '../../utils/phase52Review.js'
const props=defineProps({rows:{type:Array,default:()=>[]},assignmentId:{required:true},isInstructor:Boolean})
const groups=computed(()=>groupVersions(props.rows,props.assignmentId).filter(g=>g.versions.length>=2))
const student=ref(''),first=ref(''),second=ref(''),busy=ref(false),error=ref(''),result=ref(null)
const group=computed(()=>groups.value.find(g=>g.student===student.value))
const valid=computed(()=>comparablePair(group.value,first.value,second.value))
const summary=computed(()=>result.value?summarizeText(result.value.versions[0].text,result.value.versions[1].text):null)
const differences=computed(()=>result.value?lineDiff(result.value.versions[0].text,result.value.versions[1].text):null)
const changedOnly=ref(true)
const visibleDiff=computed(()=>(differences.value||[]).filter(r=>!changedOnly.value||r.kind!=='SAME'))
let generation=0
function clear(){generation++;result.value=null;error.value='';busy.value=false}
watch(()=>[props.assignmentId,props.rows,auth.state.user],()=>{clear();student.value=groups.value[0]?.student||''},{immediate:true,flush:'sync'})
watch(group,g=>{clear();first.value=String(g?.versions[1]?.submission_id||'');second.value=String(g?.versions[0]?.submission_id||'')},{immediate:true,flush:'sync'})
watch([first,second],clear,{flush:'sync'})
onUnmounted(clear)
async function compare(){
  if(!valid.value||busy.value)return
  clear();busy.value=true;const token=generation,epoch=getAuthEpoch()
  const current=()=>generation===token&&getAuthEpoch()===epoch
  try{
    const data=await api.assignments.compareVersions(props.assignmentId,first.value,second.value)
    if(!current())return
    if(!data||String(data.assignment_id)!==String(props.assignmentId)||!Array.isArray(data.versions)||data.versions.length!==2||!data.versions.some(v=>String(v.submission_id)===first.value)||!data.versions.some(v=>String(v.submission_id)===second.value))throw new Error('Unexpected comparison response.')
    result.value=data
  }catch(e){if(current())error.value=e.message||'Comparison unavailable.'}
  finally{if(current())busy.value=false}
}
</script>
<template>
  <section class="version-compare" aria-label="Compare saved submission versions">
    <h3>Compare saved versions</h3>
    <p class="muted">Read-only comparison within one student and assignment. No marks or feedback are changed.</p>
    <p v-if="!groups.length">At least two saved versions from the same student are required.</p>
    <template v-else>
      <div v-if="isInstructor" class="field"><label for="compare-student">Student</label><select id="compare-student" v-model="student" class="select"><option v-for="g in groups" :key="g.student" :value="g.student">{{g.versions[0].student_name||'Student'}} #{{g.student}} · {{g.versions.length}} versions</option></select></div>
      <div class="compare-grid">
        <div class="field"><label for="compare-first">First version</label><select id="compare-first" v-model="first" class="select"><option v-for="r in group?.versions||[]" :key="r.submission_id" :value="String(r.submission_id)">Version {{r.submission_version}} · {{r.submission_kind}}</option></select></div>
        <div class="field"><label for="compare-second">Second version</label><select id="compare-second" v-model="second" class="select"><option v-for="r in group?.versions||[]" :key="r.submission_id" :value="String(r.submission_id)">Version {{r.submission_version}} · {{r.submission_kind}}</option></select></div>
      </div>
      <button type="button" class="btn btn-soft" :disabled="!valid||busy" @click="compare">{{busy?'Loading versions…':'Compare versions'}}</button>
      <p v-if="error" role="alert" class="notice notice-error">{{error}}</p>
      <div v-if="result" aria-live="polite">
        <p v-if="summary">{{summary.identical?'Stored text is identical.':`Matching leading lines: ${summary.prefix}; trailing lines: ${summary.suffix}. Remaining lines: ${summary.oldMiddle} vs ${summary.newMiddle}.`}} This is a textual comparison, not an edit distance or originality score.</p>
        <p v-else class="muted">File and historical link versions show metadata only. Use the existing submission viewer to retrieve an authorized file.</p>
        <div class="compare-grid"><article v-for="v in result.versions" :key="v.submission_id"><h4>Version {{v.version}} · {{v.kind}}</h4><p>{{v.submitted_at}} {{v.language||''}} {{v.file_name||''}}</p><pre v-if="v.text!==null" class="output-panel">{{v.text}}</pre></article></div>
        <template v-if="differences"><h4>Line changes (older to newer)</h4><label><input type="checkbox" v-model="changedOnly"> Show changes only</label><p>{{differences.filter(r=>r.kind==='ADDED').length}} added · {{differences.filter(r=>r.kind==='REMOVED').length}} removed</p><div class="diff-panel" role="region" aria-label="Line changes" tabindex="0"><p v-if="!visibleDiff.length">No changed lines.</p><div v-for="(r,i) in visibleDiff" :key="i" :class="['diff-line',r.kind.toLowerCase()]"><span>{{r.oldLine??'–'}} / {{r.newLine??'–'}} · {{r.kind}}</span><code>{{r.text}}</code></div></div></template><p v-else-if="summary">Detailed line comparison unavailable beyond 400 lines per version or 80,000 combined characters; original text and summary remain available.</p><button type="button" class="btn btn-soft" @click="clear">Close comparison</button>
      </div>
    </template>
  </section>
</template>
<style scoped>
.version-compare{border:1px solid var(--border,#cbd5e1);border-radius:12px;padding:1rem;margin:1rem 0}.compare-grid{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:1rem}.compare-grid article{min-width:0}.compare-grid pre{white-space:pre-wrap;overflow-wrap:anywhere;max-height:25rem;overflow:auto}@media(max-width:700px){.compare-grid{grid-template-columns:1fr}}
.diff-panel{max-height:25rem;overflow:auto;border:1px solid var(--border,#cbd5e1)}.diff-line{padding:.35rem .6rem;display:grid;grid-template-columns:8rem minmax(0,1fr);gap:.5rem;border-bottom:1px solid var(--border,#cbd5e1)}.diff-line code{white-space:pre-wrap;overflow-wrap:anywhere}.diff-line.added{border-left:4px solid #15803d}.diff-line.removed{border-left:4px solid #b45309}</style>
