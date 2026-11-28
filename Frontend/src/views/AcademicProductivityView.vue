<script setup>
import {computed,onMounted,onUnmounted,ref,watch} from 'vue'
import AppShell from '../components/AppShell.vue'
import {auth} from '../stores/auth.js'
import {api} from '../services/api.js'
import {getAuthEpoch} from '../services/http.js'
import {safeExternalUrl} from '../utils/safeLinks.js'
import {MATERIAL_TYPES} from '../utils/format.js'
import {progressLabel} from '../utils/phase55Tasks.js'
import {bookmarkFilter} from '../utils/phase67Persistence.js'
const bookmarkEnabled=ref(false),savedOnly=ref(false),savingBookmark=ref(false)
const student=computed(()=>auth.state.user?.role==='STUDENT')
const tab=ref('resources'), search=ref(''), materialType=ref('ALL'), days=ref('90'), kind=ref('ALL'), progress=ref('ALL')
const result=ref(null), loading=ref(false), error=ref(''), active=ref(null), resourceCursors=ref([null]), page=ref(0)
let generation=0
function filters(){return tab.value==='resources'?{search:search.value,kind:materialType.value,...bookmarkFilter(bookmarkEnabled.value,savedOnly.value)}:{days:days.value,kind:kind.value,progress:progress.value}}
async function load(index=0, fresh=true){
 const token=++generation, epoch=getAuthEpoch(), which=tab.value
 if(fresh){active.value=filters();resourceCursors.value=[null];index=0}
 const params={...active.value}
 if(which==='resources'){const cursor=resourceCursors.value[index];if(cursor!==null&&cursor!==undefined)params.before_id=cursor}
 else params.offset=index*30
 loading.value=true;error.value='';result.value=null
 try{
  const data=await (which==='resources'?api.insights.resourceLibrary(params):api.insights.historicalTasks(params))
  if(token!==generation||epoch!==getAuthEpoch())return
  result.value=data;page.value=index
  if(which==='resources')bookmarkEnabled.value=data.bookmarks_enabled===true
  if(which==='resources'&&data.has_more)resourceCursors.value[index+1]=data.next_cursor
 }catch(e){if(token===generation&&epoch===getAuthEpoch())error.value=e.message||'Report unavailable.'}
 finally{if(token===generation&&epoch===getAuthEpoch())loading.value=false}
}
async function toggleBookmark(item){
 if(savingBookmark.value||loading.value)return
 const token=generation,epoch=getAuthEpoch();savingBookmark.value=true;error.value=''
 try{await api.insights.bookmark(item.material_id,!item.saved);if(token===generation&&epoch===getAuthEpoch())await load(0,true)}
 catch(e){if(token===generation&&epoch===getAuthEpoch())error.value=e.message||'Bookmark update failed.'}
 finally{if(epoch===getAuthEpoch())savingBookmark.value=false}
}
function switchTab(value){if(tab.value!==value){tab.value=value;load()}}
function reset(){++generation;bookmarkEnabled.value=false;savedOnly.value=false;savingBookmark.value=false;result.value=null;active.value=null;error.value='';loading.value=false;tab.value='resources';search.value='';materialType.value='ALL';kind.value='ALL';progress.value='ALL';days.value='90';if(auth.state.user)load()}
watch(()=>auth.state.user?.user_id,reset)
onMounted(()=>load());onUnmounted(()=>{++generation})
</script>
<template><AppShell><template #title>Academic productivity</template>
 <div class="page-heading"><div><h1>Academic productivity</h1><p>Find learning materials and review past deadlines across your authorized courses.</p></div></div>
 <div v-if="student" class="productivity-tabs" aria-label="Academic productivity sections"><button class="btn" :class="tab==='resources'?'btn-primary':'btn-secondary'" :aria-pressed="tab==='resources'" @click="switchTab('resources')">Resource library</button><button class="btn" :class="tab==='tasks'?'btn-primary':'btn-secondary'" :aria-pressed="tab==='tasks'" @click="switchTab('tasks')">Past deadlines</button></div>
 <section class="card productivity-card" :aria-busy="loading">
 <h2>{{tab==='resources'?'Resource library':'Past assignment and quiz deadlines'}}</h2>
 <form class="productivity-filter" @submit.prevent="load()">
  <template v-if="tab==='resources'"><label>Title or course<input v-model="search" class="input" maxlength="160" type="search"/></label><label>Resource type<select v-model="materialType" class="select"><option value="ALL">All types</option><option v-for="type in MATERIAL_TYPES" :key="type">{{type}}</option></select></label><label v-if="bookmarkEnabled"><span><input v-model="savedOnly" type="checkbox" style="width:auto"> Saved resources only</span></label></template>
  <template v-else><label>Lookback period<select v-model="days" class="select"><option v-for="n in [30,90,180,365]" :key="n" :value="String(n)">{{n}} days</option></select></label><label>Activity type<select v-model="kind" class="select"><option value="ALL">All activities</option><option value="ASSIGNMENT">Assignments</option><option value="QUIZ">Quizzes</option></select></label><label>Submission evidence<select v-model="progress" class="select"><option value="ALL">All statuses</option><option v-for="k in ['NO_SUBMISSION_RECORDED','STARTED_OR_DRAFT','SUBMISSION_RECORDED']" :key="k" :value="k">{{progressLabel[k]}}</option></select></label></template>
  <button type="submit" class="btn btn-primary" :disabled="loading">Apply filters</button>
 </form>
 <p class="help">{{tab==='resources'?'Search covers every authorized material record, not only loaded pages. Links point to external hosted resources.':'Current enrolled open/planned courses only, from the enrollment date onward. Practice activities are included. Submission evidence is not proof of on-time submission or official completion. Exams are excluded.'}}</p>
 <p v-if="error" role="alert" class="notice notice-error">{{error}}</p><p v-if="loading" role="status">Loading report…</p>
 <template v-if="result"><p role="status">Page {{page+1}} · {{result.items.length}} results</p>
 <p v-if="!result.items.length">No records match the applied filters.</p>
 <article v-for="item in result.items" :key="tab==='resources'?item.material_id:`${item.kind}:${item.activity_id}`" class="productivity-item">
 <div><strong>{{item.material_title||item.title}}</strong><p>{{item.course_code}} · {{item.course_name||item.kind}} · {{item.material_type||(item.is_practice==='Y'?'Practice':'Official activity')}}</p><p v-if="item.deadline">{{new Date(item.deadline).toLocaleString()}} · {{progressLabel[item.progress]}}</p><p v-if="item.individual_extension">Individual extension · Class deadline {{new Date(item.class_deadline).toLocaleString()}}</p></div>
 <div class="productivity-tabs"><RouterLink :to="`/offerings/${item.offering_id}?tab=${tab==='resources'?'materials':item.kind==='QUIZ'?'quizzes':'assignments'}`" class="btn btn-secondary btn-sm">Course workspace</RouterLink><a v-if="safeExternalUrl(item.material_url)" :href="safeExternalUrl(item.material_url)" target="_blank" rel="noopener noreferrer" class="btn btn-secondary btn-sm">Open resource</a><button v-if="tab==='resources'&&bookmarkEnabled" class="btn btn-secondary btn-sm" :disabled="loading||savingBookmark" :aria-pressed="item.saved===true" @click="toggleBookmark(item)">{{item.saved?'Remove bookmark':'Save resource'}}</button></div>
 </article>
 <p v-if="result.limit_reached" role="alert">Report paging limit reached. Narrow the lookback or activity filters.</p>
 <div class="productivity-tabs"><button class="btn btn-secondary" :disabled="page===0||loading" @click="load(page-1,false)">Previous page</button><button class="btn btn-secondary" :disabled="!result.has_more||loading" @click="load(page+1,false)">Next page</button></div>
 <p class="help">Records may change between page requests. Apply filters again to refresh.</p></template>
 </section></AppShell></template>
<style scoped>
.productivity-card{padding:1rem}.productivity-tabs{display:flex;flex-wrap:wrap;gap:.5rem;margin:.5rem 0}.productivity-filter{display:grid;grid-template-columns:repeat(auto-fit,minmax(min(100%,180px),1fr));gap:.7rem;align-items:end}.productivity-filter label{display:grid;gap:.25rem}.productivity-filter input,.productivity-filter select{min-width:0;width:100%}.productivity-item{border-top:1px solid var(--border,#8885);padding:.8rem 0;display:flex;flex-wrap:wrap;justify-content:space-between;gap:.5rem;overflow-wrap:anywhere}.productivity-item p{margin:.2rem 0}
</style>
