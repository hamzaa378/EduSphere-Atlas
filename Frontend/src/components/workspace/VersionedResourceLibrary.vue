<script setup>
import {ref,watch,onBeforeUnmount} from 'vue'
import {api} from '../../services/api.js'
import {auth} from '../../stores/auth.js'
import {getAuthEpoch} from '../../services/http.js'
const props=defineProps({offeringId:Number,canCreate:Boolean})
const enabled=ref(false),items=ref([]),next=ref(null),after=ref(null),query=ref(''),applied=ref(''),busy=ref(false),error=ref(''),modules=ref([])
const title=ref(''),folder=ref(''),tag=ref(''),moduleId=ref(''),publishAt=ref(''),file=ref(null),fileKey=ref(0),revision=ref(null),revisionFile=ref(null),hist=ref(null)
let generation=0,disposed=false
const capture=()=>({id:props.offeringId,epoch:getAuthEpoch(),generation})
const current=c=>!disposed&&c.id===props.offeringId&&c.epoch===getAuthEpoch()&&c.generation===generation
async function load(cursor=null){
 const c=capture();busy.value=true;error.value='';hist.value=null;revision.value=null;revisionFile.value=null
 try{const p=await api.learning.resourceLibrary(c.id,cursor,applied.value);if(!current(c))return;enabled.value=p.enabled;items.value=p.items;next.value=p.next_cursor;after.value=cursor
  if(p.enabled&&props.canCreate&&!modules.value.length){const path=await api.learning.path(c.id);if(current(c))modules.value=path.modules||[]}
 }catch(e){if(current(c)){items.value=[];next.value=null;error.value=e.message}}finally{if(current(c))busy.value=false}
}
function search(){applied.value=query.value;load()}
function formData(values){const f=new FormData();for(const [k,v] of Object.entries(values))if(v!==null&&v!=='')f.append(k,v);return f}
async function create(){if(busy.value||!file.value)return;const c=capture();busy.value=true;error.value='';try{
 await api.learning.createResource(c.id,formData({title:title.value,folder_label:folder.value,tag_label:tag.value,module_id:moduleId.value,publish_at:publishAt.value,file:file.value}))
 if(!current(c))return;title.value='';folder.value='';tag.value='';moduleId.value='';publishAt.value='';file.value=null;fileKey.value++;await load()
 }catch(e){if(current(c))error.value=e.message}finally{if(current(c))busy.value=false}}
async function change(r,action){if(busy.value||!confirm(`${action} resource ${r.title}? ${action==='version'?'This replaces the current version visible to learners when published.':''}`))return;const c=capture();busy.value=true;error.value='';try{
 await api.learning.changeResource(c.id,r.resource_id,formData({action,expected_version:r.current_version,expected_status:r.status,file:action==='version'?revisionFile.value:null}));if(current(c))await load(after.value)
 }catch(e){if(current(c))error.value=e.message}finally{if(current(c))busy.value=false}}
async function history(r){if(busy.value)return;const c=capture();busy.value=true;error.value='';try{const rows=await api.learning.resourceHistory(c.id,r.resource_id);if(current(c))hist.value={id:r.resource_id,rows}}catch(e){if(current(c))error.value=e.message}finally{if(current(c))busy.value=false}}
async function download(r,version=null){if(busy.value)return;const c=capture();busy.value=true;error.value='';try{const blob=await api.learning.resourceDownload(c.id,r.resource_id,version);if(!current(c))return;const url=URL.createObjectURL(blob);const a=document.createElement('a');a.href=url;a.download=r.file_name||'course-resource';document.body.append(a);a.click();a.remove();setTimeout(()=>URL.revokeObjectURL(url),1000)}catch(e){if(current(c))error.value=e.message}finally{if(current(c))busy.value=false}}
watch(()=>[props.offeringId,auth.state.user,props.canCreate],()=>{generation++;enabled.value=false;items.value=[];modules.value=[];hist.value=null;revision.value=null;revisionFile.value=null;file.value=null;fileKey.value++;title.value='';folder.value='';tag.value='';moduleId.value='';publishAt.value='';query.value='';applied.value='';busy.value=false;error.value='';if(auth.state.user&&props.offeringId)load()},{immediate:true,flush:'sync'})
onBeforeUnmount(()=>{disposed=true;generation++})
</script>
<template>
<section v-if="enabled||error" class="section-card rc3a-library" aria-label="Versioned course files">
  <h3>Versioned course files</h3><p class="help">Uploaded files are downloaded as attachments. Published resources respect their release date and selected learning module. Students can access the current visible version only.</p>
  <p v-if="error" role="alert" class="notice notice-error">{{error}}</p>
  <form v-if="enabled&&canCreate" class="form-grid" @submit.prevent="create">
    <label class="field">Resource title<input v-model="title" class="input" required maxlength="160" /></label>
    <label class="field">Folder label<input v-model="folder" class="input" maxlength="80" /></label>
    <label class="field">Tag<input v-model="tag" class="input" maxlength="80" /></label>
    <label class="field">Conditional release module<select v-model="moduleId" class="select"><option value="">Course-wide resource</option><option v-for="m in modules" :key="m.module_id" :value="m.module_id">{{m.title}}</option></select></label>
    <label class="field">Release date (optional, class local time)<input v-model="publishAt" class="input" type="datetime-local" /></label>
    <label class="field">Teaching file (max 4 MiB)<input :key="fileKey" type="file" class="input" required @change="file=$event.target.files[0]||null" /></label>
    <button class="btn btn-primary" :disabled="busy||!file||!title.trim()">Create draft file</button>
  </form>
  <form v-if="enabled" @submit.prevent="search" class="form-grid"><label class="field">Search files, folders and tags<input v-model="query" class="input" maxlength="80" type="search" /></label><button class="btn btn-secondary" :disabled="busy">Search</button></form>
  <p role="status" class="help">{{busy?'Loading…':`${items.length} resources on this page`}}</p>
  <article v-for="r in items" :key="r.resource_id" class="rc3a-row">
    <strong>{{r.title}}</strong><p class="help">{{r.folder_label||'General'}} · {{r.tag_label||'Untagged'}} · v{{r.current_version}} · {{r.status}} · {{r.file_name}}</p>
    <div class="rc3a-actions"><button class="btn btn-secondary" :disabled="busy" @click="download(r)">Download</button>
      <template v-if="canCreate"><button class="btn btn-secondary" :disabled="busy" @click="history(r)">Version history</button><button v-if="r.status==='DRAFT'" class="btn btn-primary" :disabled="busy" @click="change(r,'publish')">Publish</button><button v-if="r.status!=='ARCHIVED'" class="btn btn-secondary" :disabled="busy" @click="change(r,'archive')">Archive</button><button v-else class="btn btn-secondary" :disabled="busy" @click="change(r,'restore')">Restore as draft</button><button v-if="r.status!=='ARCHIVED'&&r.current_version<10" class="btn btn-secondary" :disabled="busy" @click="revision=r.resource_id;revisionFile=null">New version</button></template>
    </div>
    <div v-if="revision===r.resource_id"><label class="field">Replacement file<input type="file" class="input" @change="revisionFile=$event.target.files[0]||null" /></label><button class="btn btn-primary" :disabled="busy||!revisionFile" @click="change(r,'version')">Save new version</button></div>
    <div v-if="hist?.id===r.resource_id"><h4>Previous versions</h4><p v-for="v in hist.rows" :key="v.version_no">Version {{v.version_no}} · {{v.file_name}} <button class="btn btn-secondary" :disabled="busy" @click="download({...r,file_name:v.file_name},v.version_no)">Download version {{v.version_no}}</button></p></div>
  </article>
  <div class="rc3a-actions"><button v-if="after" class="btn btn-secondary" :disabled="busy" @click="load()">First page</button><button v-if="next" class="btn btn-secondary" :disabled="busy" @click="load(next)">Next page</button></div>
</section>
</template>
<style scoped>
.rc3a-library{overflow-wrap:anywhere}.rc3a-row{border-top:1px solid var(--border,#cbd5e1);padding:12px 0}.rc3a-actions{display:flex;flex-wrap:wrap;gap:8px;margin:8px 0}.rc3a-library input,.rc3a-library select{max-width:100%;min-width:0}
</style>
