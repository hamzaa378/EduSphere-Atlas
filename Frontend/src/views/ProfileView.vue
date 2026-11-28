<script setup>
import { onMounted, ref } from 'vue'
import { auth } from '../stores/auth.js'
import { loadPreferences,savePreferences } from '../utils/phase24Preferences.js'
import AppShell from '../components/AppShell.vue'
import SectionCard from '../components/SectionCard.vue'
import StatusBadge from '../components/StatusBadge.vue'
import LoadingState from '../components/LoadingState.vue'
import { api } from '../services/api.js'
import { formatDateTime, titleCase } from '../utils/format.js'

const user = ref(null)
const error = ref('')
const loading = ref(true)
const display=ref(loadPreferences(auth.state.user?.username))
const revokeBusy=ref(false)
const revokeError=ref('')
async function signOutEverywhere(){
  if (revokeBusy.value || !window.confirm('Sign out on all devices and browsers?')) return
  revokeBusy.value=true;revokeError.value=''
  try { await api.auth.logoutAll();auth.logout(true,false) }
  catch(e){revokeError.value=e.message || 'Could not revoke sessions. Try again.'}
  finally{revokeBusy.value=false}
}
function changeDisplay(field,value){display.value=savePreferences(auth.state.user?.username,{[field]:value});window.dispatchEvent(new Event('edusphere:display-changed'))}

onMounted(async () => {
  try { user.value = await api.auth.me() } catch (e) { error.value = e.message } finally { loading.value = false }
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
