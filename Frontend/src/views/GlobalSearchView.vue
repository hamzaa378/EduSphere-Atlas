<script setup>
import { computed,onMounted,onBeforeUnmount,ref,watch } from 'vue'
import { useRoute } from 'vue-router'
import AppShell from '../components/AppShell.vue'
import { api } from '../services/api.js'
import { auth } from '../stores/auth.js'
import { getAuthEpoch } from '../services/http.js'
import { pageAuthorizedResults } from '../utils/phase29SearchPaging.js'
import { academicId } from '../utils/lmsNavigation.js'
import { flattenAuthorizedCourse,searchAuthorized,searchQuestionInventory } from '../utils/phase24Search.js'
const route=useRoute()
const query=ref(typeof route.query.q==='string'?route.query.q.slice(0,140):''),kind=ref('All')
const results=ref([]),loading=ref(false),error=ref(''),partial=ref([]),searched=ref(false)
const scope=ref({courses:0,limited:false}),term=ref('')
const page=ref(1),pageSize=25,progress=ref({done:0,total:0})
let generation=0, controller=null
const filtered=computed(()=>searchAuthorized(results.value,term.value,{kind:kind.value,limit:500}))
const pageState=computed(()=>pageAuthorizedResults(filtered.value,page.value,pageSize))
const visible=computed(()=>pageState.value.items)
const kinds=['All','Course','Module','Lesson','Material','Assignment','Quiz','Announcement','Question']
const rows=data=>Array.isArray(data)?data:(Array.isArray(data?.results)?data.results:[])
async function authorizedCourses(role,signal){
 if(role==='STUDENT')return rows((await api.academics.studentDashboard(signal)).courses).filter(c=>c.enrollment_status==='ENROLLED')
 if(role==='INSTRUCTOR')return rows(await api.academics.instructorOfferings(signal))
 if(role==='ADMIN')return rows(await api.academics.offerings(1,100,signal))
 return []
}
async function search(){
 controller?.abort();controller=new AbortController();const signal=controller.signal
 const ticket=++generation
 if(!query.value.trim()){results.value=[];searched.value=false;loading.value=false;error.value='Enter a course, lesson or task keyword to search.';return}
 error.value='';partial.value=[];results.value=[];searched.value=false;loading.value=true;page.value=1;progress.value={done:0,total:0}
 const loginEpoch=getAuthEpoch(),principal=auth.state.user?.user_id,role=auth.state.user?.role
 const stillCurrent=()=>!signal.aborted && ticket===generation && getAuthEpoch()===loginEpoch && auth.state.user?.user_id===principal
 term.value=query.value.trim().slice(0,140)
 try{
  const courses=await authorizedCourses(role,signal)
  const unique=new Map()
  for(const course of courses){const id=academicId(course?.offering_id);if(id&&!unique.has(id))unique.set(id,course)}
  const limited=unique.size>25
  const group=[...unique.values()].slice(0,25)
  if(!stillCurrent())return
  scope.value={courses:group.length,limited}
  if(courses.some(c=>!academicId(c?.offering_id)))partial.value.push('Invalid class identifier omitted')
  progress.value={done:0,total:group.length}
  const found=[]
  // Controlled batches: no credentials or server records are written to browser storage.
  for(let start=0;start<group.length;start+=4){
   const batch=group.slice(start,start+4)
   const data=await Promise.allSettled(batch.map(async course=>{
    const fetches=await Promise.allSettled([
     api.learning.path(course.offering_id,signal),api.materials.list(course.offering_id,signal),
     api.assignments.listOffering(course.offering_id,signal),api.quizzes.listOffering(course.offering_id,signal),
     api.announcements.list(course.offering_id,signal),
    ])
    const names=['path','materials','assignments','quizzes','announcements']
    const extras={};let failed=0
    fetches.forEach((result,i)=>{if(result.status==='fulfilled')extras[names[i]]=result.value;else failed++})
    return {list:flattenAuthorizedCourse(course,extras.path,{materials:rows(extras.materials),assignments:rows(extras.assignments),quizzes:rows(extras.quizzes),announcements:rows(extras.announcements)},role),failed}
   }))
   if(!stillCurrent())return
   progress.value={done:Math.min(start+batch.length,group.length),total:group.length}
   for(const result of data){if(result.status==='fulfilled'){found.push(...result.value.list);if(result.value.failed)partial.value.push(`${result.value.failed} class sections unavailable`)}else partial.value.push('Some authorized course information could not be loaded')}
  }
  if(role==='INSTRUCTOR'||role==='ADMIN'){
   try{const questions=await api.quizzes.questions({},signal);if(!stillCurrent())return;found.push(...searchQuestionInventory(rows(questions)))}catch{if(stillCurrent())partial.value.push('Question bank unavailable')}
  }
  if(!stillCurrent())return
  results.value=found.slice(0,12000)
  searched.value=true
 }catch(e){if(stillCurrent())error.value=e.message||'Search could not load your authorized courses.'}
 finally{if(stillCurrent())loading.value=false}
}
// Immediately clear settled results when account changes, not when access tokens rotate.
watch(()=>auth.state.user,()=>{generation++;controller?.abort();results.value=[];searched.value=false;loading.value=false;error.value='';partial.value=[];scope.value={courses:0,limited:false};progress.value={done:0,total:0};page.value=1},{flush:'sync'})
onMounted(()=>{if(query.value.trim())search()})
watch(()=>route.query.q,value=>{query.value=typeof value==='string'?value.slice(0,140):'';search()})
onBeforeUnmount(()=>{generation++;controller?.abort()})
</script>
<template>
 <AppShell>
  <div class="page-heading"><div><div class="eyebrow">WORKSPACE SEARCH</div><h1>Find your work</h1><p>Search your accessible classes, lessons, materials, assignments and quizzes from one place.</p></div></div>
  <form class="p24-search-form section-card" @submit.prevent="search">
    <div class="field"><label for="p24-search">Search keywords</label><input id="p24-search" v-model="query" class="input" type="search" maxlength="140" autocomplete="off" placeholder="Course name, learning outcome, task title…" /></div>
    <div class="field"><label for="p24-kind">Content type</label><select id="p24-kind" v-model="kind" @change="page=1" class="select"><option v-for="type in kinds" :key="type">{{type}}</option></select></div>
    <button type="submit" class="btn btn-primary" :disabled="loading">{{loading?'Searching…':'Search workspace'}}</button>
  </form>
  <p class="help">Results are retrieved from authenticated, role-scoped APIs. Hidden answer keys, protected coding tests and locked lesson text are never indexed. Search is limited to the first 25 accessible classes and the up to 500 matches, displayed in pages of 25.</p>
  <p v-if="error" class="notice notice-error" role="alert">{{error}} <button type="button" class="btn btn-soft btn-sm" @click="search">Retry</button></p>
  <p v-if="scope.limited" class="notice notice-warning">You have more than 25 classes. Search currently covers the first 25; use your course dashboard for the others.</p>
  <p v-if="partial.length" class="notice notice-warning">Some sources were unavailable. Results may be incomplete ({{partial.length}} warnings).</p>
  <div v-if="loading" class="notice notice-info" role="status">Loading available course sections ({{progress.done}} / {{progress.total}} checked). No search data is saved to your browser.</div>
  <section v-else-if="searched" class="section-card" aria-label="Search results">
    <div class="p24-between"><h2>{{pageState.total}} matching items</h2><span class="help">{{scope.courses}} courses checked</span></div>
    <p v-if="!visible.length" class="studio-soft-empty">Nothing matched. Try fewer words, select All content, or search within a particular course.</p>
    <div v-else class="p24-result-list"><RouterLink v-for="(item,i) in visible" :key="`${item.to}:${i}`" :to="item.to" class="p24-search-result"><span class="p24-result-kind">{{item.kind}}</span><strong>{{item.title}}</strong><small>{{item.detail}}</small><span aria-hidden="true">↗</span></RouterLink></div>
    <nav v-if="pageState.totalPages>1" class="p30-pagination" aria-label="Search result pages"><button class="btn btn-soft" type="button" :disabled="pageState.page<=1" @click="page=pageState.page-1">Previous</button><span role="status" aria-live="polite">Page {{pageState.page}} of {{pageState.totalPages}}</span><button class="btn btn-soft" type="button" :disabled="pageState.page>=pageState.totalPages" @click="page=pageState.page+1">Next</button></nav>
  </section>
 </AppShell>
</template>
<style scoped>
.p24-search-form{display:grid;grid-template-columns:minmax(180px,2fr) minmax(120px,1fr) auto;align-items:end;gap:12px;padding:20px;margin:12px 0}.p24-result-list{display:grid;gap:8px}.p24-search-result{display:grid;grid-template-columns:100px minmax(0,1fr) minmax(80px,180px) 20px;gap:12px;align-items:center;text-decoration:none;padding:13px;border:1px solid var(--border,#ccd6e0);border-radius:10px;color:inherit}.p24-search-result:hover,.p24-search-result:focus-visible{outline:2px solid #267c83}.p24-result-kind{font-size:.76rem;font-weight:700;text-transform:uppercase;opacity:.7}.p24-search-result strong,.p24-search-result small{overflow-wrap:anywhere}.p30-pagination{display:flex;align-items:center;justify-content:center;gap:12px;flex-wrap:wrap;padding:16px}.p24-between{display:flex;justify-content:space-between;align-items:center;gap:10px}@media(max-width:760px){.p24-search-form{grid-template-columns:1fr}.p24-search-result{grid-template-columns:1fr 20px}.p24-result-kind,.p24-search-result small{grid-column:1}}
</style>
