<script setup>
import { onMounted, onBeforeUnmount, watch, computed, ref } from 'vue'
import { auth } from '../stores/auth.js'
import { loadPreferences,savePreferences } from '../utils/phase24Preferences.js'
import AppShell from '../components/AppShell.vue'
import SectionCard from '../components/SectionCard.vue'
import StatusBadge from '../components/StatusBadge.vue'
import LoadingState from '../components/LoadingState.vue'
import { api } from '../services/api.js'
import { getAuthEpoch } from '../services/http.js'
import { formatDateTime, titleCase } from '../utils/format.js'

const user = ref(null)
const error = ref('')
const loading = ref(true)
const display=ref(loadPreferences(auth.state.user?.username))
const revokeBusy=ref(false)
const revokeError=ref('')
const sessions=ref(null)
const sessionBusy=ref(false)
const securitySummary=ref(null)
const securityBusy=ref(false),hourPage=ref(0)
const hourlyRows=computed(()=>securitySummary.value?.hourly_history||[])
const visibleHourly=computed(()=>hourlyRows.value.slice(hourPage.value*25,hourPage.value*25+25))
let generation=0
function clearAccount(){generation++;user.value=null;securitySummary.value=null;sessions.value=null;revokeError.value='';securityBusy.value=false;sessionBusy.value=false;revokeBusy.value=false;hourPage.value=0}
watch(()=>auth.state.user,clearAccount,{flush:'sync'})
onBeforeUnmount(clearAccount)
async function loadSecuritySummary(){
  if(securityBusy.value)return
  const epoch=getAuthEpoch(),g=generation,current=()=>g===generation&&epoch===getAuthEpoch()
  securityBusy.value=true
  try{const value=await api.auth.securitySummary();if(current()){securitySummary.value=value;hourPage.value=0}}
  catch(e){if(current())revokeError.value=e.message||'Could not load security counters.'}
  finally{if(current())securityBusy.value=false}
}
async function loadSessions(){
  if(sessionBusy.value)return
  sessionBusy.value=true;revokeError.value=''
  const owner=getAuthEpoch(),g=generation,current=()=>g===generation&&getAuthEpoch()===owner
  try{const result=await api.auth.sessions();if(current())sessions.value=result}
  catch(e){if(current())revokeError.value=e.message||'Could not load sessions.'}
  finally{if(current())sessionBusy.value=false}
}
async function revokeDevice(item){
  if(sessionBusy.value||!window.confirm('Sign out this session?'))return
  sessionBusy.value=true;revokeError.value=''
  const owner=getAuthEpoch(),g=generation,current=()=>g===generation&&getAuthEpoch()===owner
  try{await api.auth.revokeSession(item.session_id);if(!current())return;if(item.current)auth.logout(true,false);else sessions.value=null}
  catch(e){if(current())revokeError.value=e.message||'Could not revoke session.'}
  finally{if(current())sessionBusy.value=false}
}

async function signOutEverywhere(){
  if (revokeBusy.value || !window.confirm('Sign out on all devices and browsers?')) return
  revokeBusy.value=true;revokeError.value=''
  const owner=getAuthEpoch(),g=generation,current=()=>g===generation&&owner===getAuthEpoch()
  try { await api.auth.logoutAll();if(current())auth.logout(true,false) }
  catch(e){if(current())revokeError.value=e.message || 'Could not revoke sessions. Try again.'}
  finally{if(current())revokeBusy.value=false}
}
function changeDisplay(field,value){display.value=savePreferences(auth.state.user?.username,{[field]:value});window.dispatchEvent(new Event('edusphere:display-changed'))}

onMounted(async () => {
  const epoch=getAuthEpoch(),g=generation,current=()=>g===generation&&epoch===getAuthEpoch()
  try { const value=await api.auth.me();if(current())user.value=value } catch (e) { if(current())error.value=e.message } finally { if(current())loading.value=false }
})
</script>

<template>
  <AppShell>
    <template #title>My Profile</template>
    <div class="page-heading">
      <div><div class="eyebrow">Account</div><h1>Profile & access</h1><p>Your authenticated EduSphere identity and role information.</p></div>
    </div>
    <div v-if="error" class="notice notice-error">{{ error }}</div>
    <LoadingState v-else-if="loading" message="Loading your profile…" />
    <SectionCard v-else-if="user" title="Account details" subtitle="Your account identity and access status.">
      <div class="grid grid-2">
        <div class="field"><label>Username</label><div>{{ user.username }}</div></div>
        <div class="field"><label>Role</label><div><StatusBadge :value="user.role" /></div></div>
        <div class="field"><label>Account status</label><div><StatusBadge :value="user.account_status" /></div></div>
        <div class="field"><label>Email</label><div>{{ user.email || '—' }}</div></div>
        <div class="field"><label>Phone</label><div>{{ user.phone || '—' }}</div></div>
        <div class="field"><label>Last login</label><div>{{ formatDateTime(user.last_login) }}</div></div>
      </div>
      <div class="notice notice-info" style="margin-top:18px">Your portal permissions are determined by the <strong>{{ titleCase(user.role) }}</strong> role and are enforced again by the Django and Oracle authorization layers.</div>
    </SectionCard>
    <SectionCard title="Account security" subtitle="Sessions are revoked server-side. Other devices will need to sign in again.">
      <p class="help">Sign out everywhere if you suspect another device has access to your account.</p>
      <div v-if="revokeError" role="alert" class="notice notice-error">{{revokeError}}</div>
      <button type="button" class="btn btn-soft" :disabled="revokeBusy" @click="signOutEverywhere">{{revokeBusy ? 'Revoking sessions…' : 'Sign out on all devices'}}</button>
      <button type="button" class="btn btn-soft" :disabled="sessionBusy" @click="loadSessions">{{sessionBusy?'Working…':'Load active sessions'}}</button>
      <p v-if="sessions?.truncated" class="help">Showing the latest 100 sessions. Sign out everywhere to revoke all.</p>
      <div v-if="sessions" class="table-scroll" tabindex="0" aria-label="Active sessions">
        <table><thead><tr><th>Session</th><th>Created</th><th>Last refreshed</th><th>Expires</th><th>Action</th></tr></thead><tbody>
        <tr v-for="item in sessions.items" :key="item.session_id"><td>{{item.current?'This session':'Other session'}}</td><td>{{formatDateTime(item.created_at)}}</td><td>{{formatDateTime(item.last_rotated_at)}}</td><td>{{formatDateTime(item.expires_at)}}</td><td><button type="button" class="btn btn-soft" :disabled="sessionBusy" @click="revokeDevice(item)">Sign out</button></td></tr>
        </tbody></table>
      </div>
    </SectionCard>
    <SectionCard v-if="auth.state.user?.role==='ADMIN'" title="Security diagnostics" subtitle="Current backend process only; counts are not verified incidents.">
      <button type="button" class="btn btn-soft" @click="loadSecuritySummary" :disabled="securityBusy">Load security counters and readiness</button>
      <p v-if="securitySummary" class="help">Durable history: {{securitySummary.durable_status||'not configured'}}</p><dl v-if="securitySummary"><template v-for="(count,event) in securitySummary.counts" :key="event"><dt>{{event.replaceAll('_',' ')}}</dt><dd>{{count}}</dd></template></dl>
      <details v-if="securitySummary?.readiness"><summary>Security configuration readiness</summary><p class="help">{{securitySummary.readiness.note}}</p><ul><li v-for="check in securitySummary.readiness.checks" :key="check.key"><strong>{{check.key.replaceAll('_',' ')}}: {{check.state}}</strong> — {{check.note}}</li></ul><p>Maximum session age: {{securitySummary.readiness.session_days.staff_and_student}} days (students/instructors), {{securitySummary.readiness.session_days.administrator}} days (administrators).</p></details>
      <details v-if="hourlyRows.length"><summary>Hourly investigation timeline (UTC, aggregate only)</summary><div class="table-scroll" tabindex="0" aria-label="Hourly security event totals"><table><thead><tr><th>Hour</th><th>Event</th><th>Count</th></tr></thead><tbody><tr v-for="row in visibleHourly" :key="row.hour+row.event"><td>{{row.hour}}</td><td>{{row.event}}</td><td>{{row.count}}</td></tr></tbody></table></div><button type="button" class="btn btn-soft" :disabled="hourPage===0" @click="hourPage--">Newer</button> <button type="button" class="btn btn-soft" :disabled="(hourPage+1)*25>=hourlyRows.length" @click="hourPage++">Older</button></details>
      <details v-if="securitySummary?.daily_history?.length"><summary>Daily operational counts (UTC)</summary><div class="table-scroll" tabindex="0"><table><thead><tr><th>Day</th><th>Event</th><th>Count</th></tr></thead><tbody><tr v-for="row in securitySummary.daily_history" :key="row.date+row.event"><td>{{row.date}}</td><td>{{row.event}}</td><td>{{row.count}}</td></tr></tbody></table></div></details>
    </SectionCard>
    <SectionCard title="My display preferences" subtitle="Saved in this browser for your account only. Does not change academic records or server settings.">
      <div class="grid grid-2">
        <div class="field"><label for="p24-theme">Appearance</label><select id="p24-theme" class="select" :value="display.theme" @change="changeDisplay('theme',$event.target.value)"><option value="light">Light</option><option value="dark">Dark</option></select></div>
        <div class="field"><label for="p24-density">Spacing</label><select id="p24-density" class="select" :value="display.density" @change="changeDisplay('density',$event.target.value)"><option value="comfortable">Comfortable</option><option value="compact">Compact</option></select></div>
        <div class="field"><label for="p24-text">Text size</label><select id="p24-text" class="select" :value="display.textScale" @change="changeDisplay('textScale',$event.target.value)"><option value="normal">Normal</option><option value="large">Large</option><option value="extra">Extra large</option></select></div>
        <div class="field"><label><input type="checkbox" :checked="display.reduceMotion" @change="changeDisplay('reduceMotion',$event.target.checked)" /> Reduce interface motion</label><small class="help">Also respects your device's motion preferences.</small></div>
      </div>
    </SectionCard>
  </AppShell>
</template>
