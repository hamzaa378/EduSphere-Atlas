<script setup>
import { computed, onMounted, onUnmounted, ref, watch } from 'vue'
import AppShell from '../components/AppShell.vue'
import { api } from '../services/api.js'
import { getAuthEpoch } from '../services/http.js'
import { auth } from '../stores/auth.js'
import { toast } from '../stores/toast.js'
import { notificationKinds } from '../utils/notificationFilters.js'
const empty=()=>({items:[],unread:0,has_more:false,next_cursor:null})
const data=ref(empty()),error=ref(''),loading=ref(true),busy=ref(null),onlyUnread=ref(false),loadingMore=ref(false)
const searchInbox=ref(''),kindFilter=ref('ALL'),applied=ref({search:'',kind:'ALL',unreadOnly:false}),knownKinds=ref([])
const kinds=computed(()=>[...new Set([...knownKinds.value,...notificationKinds(data.value.items)])].sort())
const items=computed(()=>data.value.items)
const emailEnabled=ref(false), preferenceBusy=ref(false), preferenceError=ref(''), preferenceLoaded=ref(false)
let requestVersion=0, lifetime=0
const stamp=()=>[lifetime,getAuthEpoch()]
const valid=([life,epoch])=>life===lifetime&&epoch===getAuthEpoch()
async function loadPreference(){
 const key=stamp();preferenceError.value='';preferenceLoaded.value=false
 try{const value=await api.learning.preferences();if(valid(key)){emailEnabled.value=!!value.email_enabled;preferenceLoaded.value=true}}
 catch(e){if(valid(key))preferenceError.value=e.message||'Email preference is unavailable.'}
}
async function updatePreference(event){
 const key=stamp(),next=event.target.checked
 preferenceBusy.value=true;preferenceError.value=''
 try{const updated=await api.learning.savePreferences(next);if(valid(key)){emailEnabled.value=!!updated.email_enabled;toast.success('Notification preference saved.')}}
 catch(e){if(valid(key)){emailEnabled.value=!next;preferenceError.value=e.message||'Could not save preference.'}}
 finally{if(valid(key))preferenceBusy.value=false}
}
async function load(){
 const version=++requestVersion,key=stamp();loading.value=true;loadingMore.value=false;error.value='';data.value=empty()
 applied.value={search:searchInbox.value.trim(),kind:kindFilter.value,unreadOnly:onlyUnread.value}
 try{const next=await api.learning.inbox(applied.value);if(version===requestVersion&&valid(key)){data.value=next;knownKinds.value=[...new Set([...knownKinds.value,...notificationKinds(next.items)])]}}
 catch(e){if(version===requestVersion&&valid(key))error.value=e.message||'Inbox unavailable.'}
 finally{if(version===requestVersion&&valid(key))loading.value=false}
}
async function loadMore(){
 if(loading.value||loadingMore.value||busy.value!==null||!data.value.has_more)return
 const version=requestVersion,key=stamp();loadingMore.value=true;error.value=''
 try{const page=await api.learning.inbox({...applied.value,beforeId:data.value.next_cursor});if(version!==requestVersion||!valid(key))return
 const seen=new Set(data.value.items.map(i=>i.notification_id));data.value={...page,items:[...data.value.items,...page.items.filter(i=>!seen.has(i.notification_id))]};knownKinds.value=[...new Set([...knownKinds.value,...notificationKinds(page.items)])]}
 catch(e){if(version===requestVersion&&valid(key))error.value=e.message||'Could not load older notifications.'}
 finally{if(version===requestVersion&&valid(key))loadingMore.value=false}
}
async function mark(item){
 if(item.is_read==='Y'||busy.value!==null)return
 const key=stamp();busy.value=item.notification_id
 try{await api.learning.read(item.notification_id);if(valid(key))await load()}
 catch(e){if(valid(key))error.value=e.message||'Could not update message.'}
 finally{if(valid(key))busy.value=null}
}
async function markAll(){
 if(busy.value!==null||!data.value.unread)return
 const key=stamp();busy.value='all'
 try{const result=await api.learning.readAll();if(valid(key)){toast.success(`${result.updated} notifications marked as read.`);await load()}}
 catch(e){if(valid(key))error.value=e.message||'Could not mark notifications as read.'}
 finally{if(valid(key))busy.value=null}
}
function safeLink(path){return typeof path==='string' && (/^\/offerings\/[1-9]\d*\?tab=path$/.test(path)||path==='/student/quiz-attempts')?path:null}
function reset(){++lifetime;++requestVersion;data.value=empty();knownKinds.value=[];busy.value=null;loadingMore.value=false;preferenceBusy.value=false;preferenceLoaded.value=false;searchInbox.value='';kindFilter.value='ALL';if(auth.state.user){load();loadPreference()}}
onMounted(()=>{load();loadPreference()})
watch(()=>auth.state.user?.user_id,reset)
watch(onlyUnread, load)
onUnmounted(()=>{++lifetime;++requestVersion})
</script>
<template><AppShell>
  <template #title>Notifications</template>
  <div class="page-heading"><div><div class="eyebrow">ACADEMIC INBOX</div><h1>Notifications</h1><p>Updates from your courses. Messages are private to your account.</p></div><button class="btn btn-secondary" :disabled="loading" @click="load">Refresh</button></div>
  <div class="card" style="padding:18px;margin-bottom:18px;display:flex;gap:16px;align-items:center;justify-content:space-between;flex-wrap:wrap"><div><strong>{{data.unread}} unread</strong><p class="help">Notifications are loaded in pages of 30; older items can be loaded below.</p></div><div style="display:flex;align-items:center;gap:12px;flex-wrap:wrap"><button class="btn btn-secondary btn-sm" type="button" :disabled="busy!==null||!data.unread" @click="markAll">Mark all as read</button><label><input type="checkbox" v-model="onlyUnread"/> Only unread</label></div></div>
  <form @submit.prevent="load" class="card" aria-label="Filter notifications" style="padding:16px;margin-bottom:18px">
    <div class="form-grid form-grid-3">
      <div class="field" style="grid-column:span 2"><label for="inbox-search">Find an update</label><input id="inbox-search" v-model="searchInbox" class="input" type="search" maxlength="160" placeholder="Search all your messages" /></div>
      <div class="field"><label for="inbox-kind">Notification type</label><select id="inbox-kind" v-model="kindFilter" class="select"><option value="ALL">All types</option><option v-for="kind in kinds" :key="kind" :value="kind">{{kind.replaceAll('_',' ')}}</option></select></div>
    </div>
    <p class="help" role="status" aria-live="polite">{{items.length}} matching messages loaded. Filters search all your private messages in Oracle.</p>
    <button class="btn btn-secondary" type="submit" :disabled="loading||busy!==null">Apply filters</button>
  </form>
  <div class="card" style="padding:16px;margin-bottom:18px"><strong>Email delivery preferences</strong><p class="help">In-app notifications remain enabled. Email is off by default, requires a configured institution SMTP service, and sends only notices created after you opt in.</p>
    <label v-if="preferenceLoaded" style="display:flex;align-items:center;gap:10px;margin-top:8px"><input type="checkbox" :checked="emailEnabled" :disabled="preferenceBusy" @change="updatePreference"/> Email me course and grade-appeal updates</label>
    <p v-if="preferenceError" class="notice notice-error" role="alert">{{preferenceError}}</p>
  </div>
  <p v-if="error" class="notice notice-error" role="alert">{{error}}</p>
  <p v-if="loading">Loading notifications…</p>
  <p v-else-if="!items.length" class="notice notice-info">{{searchInbox||kindFilter!=='ALL'?'No messages match your applied filters.':(onlyUnread?'You have no unread updates.':'Nothing here yet. New course module releases will appear here.')}}</p>
  <div v-else style="display:grid;gap:14px"><article v-for="item in items" :key="item.notification_id" class="section-card" :style="item.is_read==='N'?'border-left:4px solid #3372c6':''">
    <div style="display:flex;align-items:flex-start;justify-content:space-between;gap:16px;flex-wrap:wrap"><div><span class="eyebrow">{{item.notice_type}} · {{new Date(item.created_at).toLocaleString()}}</span><h3>{{item.title}}</h3><p>{{item.body}}</p></div><span>{{item.is_read==='Y'?'Read':'New'}}</span></div>
    <div style="display:flex;gap:10px;margin-top:12px"><RouterLink v-if="safeLink(item.resource_path)" class="btn btn-primary btn-sm" :to="safeLink(item.resource_path)" @click="mark(item)">{{item.notice_type==='APPEAL'?'View grade review':'View module'}}</RouterLink><button v-if="item.is_read==='N'" class="btn btn-secondary btn-sm" :disabled="busy!==null||loading" @click="mark(item)">Mark read</button></div>
  </article></div>
  <div v-if="!loading&&data.has_more" style="margin-top:16px;text-align:center"><button class="btn btn-secondary" type="button" :disabled="loadingMore||busy!==null" @click="loadMore">{{loadingMore?'Loading…':'Load older notifications'}}</button></div>
</AppShell></template>
