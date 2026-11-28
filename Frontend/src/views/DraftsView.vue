<script setup>
import { computed, ref } from 'vue'
import AppShell from '../components/AppShell.vue'
import { auth } from '../stores/auth.js'
import { listDrafts, deleteDraft } from '../utils/draftVault.js'
const entries = ref([])
const filter = ref('')
const type = ref('all')
function refresh() {
  entries.value=listDrafts({username:auth.state.user?.username,role:auth.state.user?.role})
}
refresh()
const shown = computed(() => entries.value.filter(x =>
  (type.value==='all'||x.kind===type.value) &&
  `${x.label} ${x.kind}`.toLowerCase().includes(filter.value.toLowerCase().trim())))
const destination = row => row.kind==='studio' ? '/web-studio' :
  `/offerings/${row.offeringId}?tab=assignments&assignment=${row.assignmentId}`
function removeOne(row) {
  if (!window.confirm(`Delete the saved browser copy of ${row.label}? This cannot be undone.`)) return
  deleteDraft(row.key);refresh()
}
function removeAll() {
  if (!entries.value.length || !window.confirm(`Delete all ${entries.value.length} browser drafts for this account? This does not remove submitted work from EduSphere.`)) return
  for(const item of entries.value)deleteDraft(item.key)
  refresh()
}
</script>
<template>
  <AppShell>
    <section class="drafts-page">
      <header class="drafts-heading"><div><span class="studio-section-kicker">PHASE 12 · RECOVERY</span><h1>My saved drafts</h1><p>Recover work you have not submitted. These copies live in this browser, not in Oracle.</p></div><button type="button" class="btn btn-soft" :disabled="!entries.length" @click="removeAll">Clear all browser drafts</button></header>
      <div class="drafts-help" role="note"><strong>Privacy:</strong> Session drafts normally disappear when the browser session ends. Device drafts remain on this computer for up to 30 days. Avoid device drafts on shared machines. A saved draft is <strong>not</strong> a formal assignment submission.</div>
      <div class="drafts-controls"><label>Search drafts<input v-model="filter" class="input" placeholder="Draft or assignment name"/></label><label>Type<select v-model="type" class="select"><option value="all">All drafts</option><option value="assignment">Assignments</option><option value="studio">Code Studio</option></select></label><button type="button" class="btn btn-soft" @click="refresh">Refresh</button></div>
      <div v-if="shown.length" class="drafts-grid"><article v-for="entry in shown" :key="entry.key" class="drafts-card"><div><span class="drafts-kind">{{entry.kind==='studio'?'Code Studio':'Assignment'}} · {{entry.mode==='device'?'Saved on device':'Session only'}}</span><h2>{{entry.label}}</h2><p>Last saved {{new Date(entry.savedAt).toLocaleString()}}</p><small v-if="entry.kind==='assignment'">Browser copy only · Open the assignment to continue or submit</small></div><div class="drafts-actions"><RouterLink class="btn btn-primary" :to="destination(entry)">Open and restore</RouterLink><button type="button" class="btn btn-soft" @click="removeOne(entry)">Delete copy</button></div></article></div>
      <p v-else class="drafts-empty">{{entries.length?'No saved drafts match your filters.':'No browser drafts yet. Start working in an assignment or Code Studio to create one.'}}</p>
    </section>
  </AppShell>
</template>
<style scoped>
.drafts-page{max-width:1120px;margin:0 auto;display:grid;gap:1.25rem}.drafts-heading{display:flex;justify-content:space-between;align-items:center;gap:1rem;flex-wrap:wrap}.drafts-heading h1{margin:.3rem 0;font-size:2rem}.drafts-heading p{margin:.25rem 0;color:var(--muted,#64748b)}.drafts-help{background:var(--soft,#f8fafc);border:1px solid var(--line,#cbd5e1);border-radius:.75rem;padding:1rem;line-height:1.5}.drafts-controls{display:flex;align-items:end;gap:1rem;flex-wrap:wrap}.drafts-controls label{display:grid;gap:.3rem;min-width:195px}.drafts-grid{display:grid;grid-template-columns:repeat(auto-fit,minmax(275px,1fr));gap:1rem}.drafts-card{display:grid;gap:1rem;align-content:space-between;padding:1.1rem;border:1px solid var(--line,#cbd5e1);border-radius:1rem;background:var(--panel,#fff);color:var(--ink,#1e293b)}.drafts-card h2{font-size:1.1rem;margin:.5rem 0}.drafts-card p,.drafts-card small{color:var(--muted,#64748b)}.drafts-kind{font-size:.75rem;font-weight:700;letter-spacing:.04em}.drafts-actions{display:flex;gap:.6rem;flex-wrap:wrap}.drafts-empty{padding:2rem;text-align:center;background:var(--soft,#f8fafc);border-radius:.75rem;color:var(--muted,#64748b)}
</style>
