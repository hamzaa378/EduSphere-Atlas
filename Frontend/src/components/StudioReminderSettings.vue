<script setup>
import { onMounted, ref } from 'vue'
import { api } from '../services/api.js'
const enabled=ref(false), busy=ref(true), saving=ref(false), error=ref(''), message=ref('')
async function load(){
  busy.value=true;error.value=''
  try{const result=await api.insights.reminderPreferences();enabled.value=!!result.email_opt_in}
  catch(e){error.value=e.message||'Reminder settings are unavailable.'}
  finally{busy.value=false}
}
async function save(){
  saving.value=true;error.value='';message.value=''
  try{const result=await api.insights.updateReminderPreferences(enabled.value);enabled.value=!!result.email_opt_in;message.value='Email preference saved.'}
  catch(e){error.value=e.message||'Could not save preference.'}
  finally{saving.value=false}
}
onMounted(load)
</script>
<template>
  <section class="studio-panel" aria-labelledby="reminder-title">
    <div class="studio-section-heading"><div><span class="studio-section-kicker">OPTIONAL NOTIFICATIONS</span><h2 id="reminder-title">Deadline email digest</h2></div></div>
    <p class="studio-section-desc">Opt in to a server-sent summary of course deadlines within 24 hours. Your administrator must enable the daily email service for delivery.</p>
    <p v-if="error" class="notice notice-error" role="alert">{{error}}</p>
    <label v-if="!busy"><input type="checkbox" v-model="enabled" :disabled="saving"/> Receive deadline reminders by email</label>
    <button v-if="!busy" type="button" class="btn btn-soft btn-sm" :disabled="saving" @click="save">{{saving?'Saving…':'Save preference'}}</button>
    <p v-if="message" role="status" class="studio-section-desc">{{message}}</p>
  </section>
</template>
