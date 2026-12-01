<script setup>
import { computed, ref, onMounted, onUnmounted, watch } from 'vue'
import AppShell from '../../components/AppShell.vue'
import { api } from '../../services/api.js'
import { getAuthEpoch } from '../../services/http.js'
import { auth } from '../../stores/auth.js'
import { MAX_QUEUE_OFFERINGS, projectActivityRows, projectTeachingQueue } from '../../utils/phase35TeachingQueue.js'

const busy=ref(false), error=ref(''), warning=ref(''), rows=ref([])
const search=ref(''), mode=ref('ALL'), term=ref('ALL'), timing=ref('ALL'), classes=ref([])
let generation=0
const filtered=computed(()=>rows.value.filter(r=>
  (mode.value==='ALL'||r.type===mode.value)&&
  (timing.value==='ALL'||r.timing===timing.value)&&
  (term.value==='ALL'||String(r.offeringId)===term.value)&&
  `${r.title} ${r.code} ${r.name} ${r.section}`.toLowerCase().includes(search.value.trim().toLowerCase())))
const total=computed(()=>({quizzes:rows.value.filter(r=>r.type==='QUIZ').length,assignments:rows.value.filter(r=>r.type==='ASSIGNMENT').length,coming:rows.value.filter(r=>r.timing==='COMING_SOON').length}))
async function load(){
  const current=++generation, account=auth.state.user?.username, epoch=getAuthEpoch(), selected=term.value
  busy.value=true;error.value='';warning.value='';rows.value=[]
  try {
    const offerings=await api.academics.instructorOfferings()
    if(current!==generation||auth.state.user?.username!==account||epoch!==getAuthEpoch())return
    if(!Array.isArray(offerings)) throw new Error('Invalid assigned-class response.')
    classes.value=offerings.filter(o=>Number.isSafeInteger(Number(o.offering_id))&&Number(o.offering_id)>0)
    const selectedClasses=selected==='ALL'?classes.value:classes.value.filter(o=>String(o.offering_id)===selected)
    if(selectedClasses.length>MAX_QUEUE_OFFERINGS){warning.value='Choose one class to load activities; all-class preview is limited to 40.';return}
    if(selected!=='ALL'&&!selectedClasses.length)throw new Error('Selected class is unavailable.')
    const activity=[], problems=[]
    // Four bounded workers; no unbounded Promise.all across institution-wide offerings.
    let index=0
    await Promise.all(Array.from({length:Math.min(4,selectedClasses.length)},async()=>{
      while(index<selectedClasses.length){
        if(current!==generation||epoch!==getAuthEpoch())return
        const o=selectedClasses[index++], oid=o.offering_id
        const [quizzes,assignments]=await Promise.allSettled([api.quizzes.listOffering(oid),api.assignments.listOffering(oid)])
        for(const [type,res] of [['QUIZ',quizzes],['ASSIGNMENT',assignments]]){
          if(res.status!=='fulfilled'){problems.push(`${o.course_code || 'Course'}: ${type.toLowerCase()} list unavailable`);continue}
          try{activity.push(...projectActivityRows(type,oid,res.value))}
          catch(_e){problems.push(`${o.course_code || 'Course'}: ${type.toLowerCase()} list exceeded safe limits`)}
        }
      }
    }))
    if(current!==generation||auth.state.user?.username!==account||epoch!==getAuthEpoch())return
    rows.value=projectTeachingQueue(selectedClasses,activity)
    if(problems.length)warning.value=`Partial data: ${problems.slice(0,5).join('; ')}${problems.length>5?' (additional errors omitted)':''}`
  }catch(_e){if(current===generation&&epoch===getAuthEpoch()){error.value='Teaching queue could not be loaded. Use your individual course workspaces.';rows.value=[]}}
  finally{if(current===generation&&epoch===getAuthEpoch())busy.value=false}
}
onMounted(load)
watch(term,load)
watch(()=>auth.state.user?.username,()=>{classes.value=[];if(term.value!=='ALL')term.value='ALL';else load()})
onUnmounted(()=>{generation++})
</script>
<template>
  <AppShell>
    <template #title>Teaching queue</template>
    <div class="page-heading"><div><div class="eyebrow">INSTRUCTOR / READ ONLY</div><h1>Teaching activity queue</h1><p>Find quizzes and assignments across the classes assigned to you. Open the existing grading or course workspace to take action.</p></div><div class="page-actions"><button type="button" class="btn btn-soft" :disabled="busy" @click="load">{{busy?'Loading…':'Refresh queue'}}</button></div></div>
    <p class="notice notice-info">Dates are scheduling indicators, not counts of ungraded submissions. This page does not publish marks, display student grades, or make academic changes.</p>
    <p v-if="error" class="notice notice-error" role="alert">{{error}}</p><p v-if="warning" class="notice notice-info" role="status">{{warning}}</p><p v-if="busy" role="status">Loading authorized teaching activities…</p>
    <template v-if="!busy">
      <div class="queue-stats"><div><small>Quizzes</small><strong>{{error||warning?`≥ ${total.quizzes} (partial)`:total.quizzes}}</strong></div><div><small>Assignments</small><strong>{{error||warning?`≥ ${total.assignments} (partial)`:total.assignments}}</strong></div><div><small>Closing within 7 days</small><strong>{{error||warning?`≥ ${total.coming} (partial)`:total.coming}}</strong></div></div>
      <div class="queue-controls"><label>Timing<select v-model="timing" class="select"><option value="ALL">All dates</option><option value="COMING_SOON">Next 7 days</option><option value="PAST_DATE">Past dates</option><option value="UNSCHEDULED">No date</option><option value="LATER">Later</option></select></label><label>Find activity<input v-model="search" class="input" type="search" placeholder="Title, code or section" /></label><label>Kind<select v-model="mode" class="select"><option value="ALL">All types</option><option value="QUIZ">Quizzes</option><option value="ASSIGNMENT">Assignments</option></select></label><label>Class<select v-model="term" class="select"><option value="ALL">All assigned classes</option><option v-for="o in classes" :key="o.offering_id" :value="String(o.offering_id)">{{o.course_code}} · {{o.section_code}}</option></select></label></div>
      <div v-if="!filtered.length" class="queue-empty">{{error||warning?'Preview unavailable or incomplete. Choose a class or retry.':'No activities match your filters.'}}</div>
      <div v-else class="queue-list"><article v-for="a in filtered" :key="`${a.type}:${a.id}`" class="queue-item"><div><small>{{a.code}} · {{a.section}} · {{a.type==='QUIZ'?'Quiz':'Assignment'}} {{a.isPractice?'· Practice':'· Graded'}}</small><h2>{{a.title}}</h2><p>{{a.dueAt?new Date(a.dueAt).toLocaleString():'No end date recorded'}} · {{a.timing.replaceAll('_',' ').toLowerCase()}}</p></div><RouterLink class="btn btn-soft" :to="a.route">{{a.type==='ASSIGNMENT'?'Review assignment':a.type==='QUIZ'&&!a.isPractice?'Open grading':'Open quizzes'}}</RouterLink></article></div>
      <p class="queue-small">Choose an individual class for focused loading. At most 40 authorized classes and 150 activities per type per class are loaded to keep the workspace responsive. If your assignment exceeds the preview limit, use individual course pages.</p>
    </template>
  </AppShell>
</template>
<style scoped>
.queue-stats{display:grid;grid-template-columns:repeat(3,minmax(0,1fr));gap:1rem;margin:1rem 0}.queue-stats div{border:1px solid var(--border,#ddd);border-radius:.7rem;padding:1rem;display:grid;gap:.3rem}.queue-stats strong{font-size:1.5rem}.queue-stats small,.queue-small{color:var(--text-secondary,#64748b);font-size:.8rem}.queue-controls{display:flex;flex-wrap:wrap;gap:.8rem;margin:1rem 0}.queue-controls label{min-width:160px;flex:1;display:grid;gap:.3rem;font-weight:600;font-size:.85rem}.queue-item{padding:1rem;border:1px solid var(--border,#ddd);border-radius:.7rem;margin:.6rem 0;display:flex;align-items:center;justify-content:space-between;gap:1rem;background:var(--surface,#fff)}.queue-item h2{font-size:1rem;margin:.35rem 0}.queue-item small,.queue-item p{font-size:.8rem;color:var(--text-secondary,#64748b)}.queue-empty{padding:1.4rem;background:var(--surface-subtle,#f0f4f8);border-radius:.7rem}@media(max-width:780px){.queue-stats{grid-template-columns:1fr 1fr}.queue-item{align-items:start;flex-direction:column}}
</style>
