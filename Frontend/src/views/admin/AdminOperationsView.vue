<script setup>
import { onMounted, ref, computed } from 'vue'
import AppShell from '../../components/AppShell.vue'
import { api } from '../../services/api.js'

const loading = ref(false)
const error = ref('')
const report = ref(null)
const checks = computed(() => report.value?.checks || [])
const countRows = computed(() => Object.entries(report.value?.record_counts || {}).map(([key,value]) => ({key, value})))
async function refresh() {
  loading.value = true
  error.value = ''
  report.value = null
  try { report.value = await api.adminManagement.operations() }
  catch (e) { report.value = null; error.value = 'Operations check unavailable: ' + (e?.message || 'request failed') }
  finally { loading.value = false }
}
function saveSummary() {
  if (!report.value) return
  const data = {read_only:true, ...report.value}
  const blob = new Blob([JSON.stringify(data, null, 2)], {type:'application/json'})
  const url = URL.createObjectURL(blob)
  const a = document.createElement('a')
  a.href = url; a.download = 'edusphere-operations-snapshot.json'; a.click()
  URL.revokeObjectURL(url)
}
onMounted(refresh)
</script>
<template>
  <AppShell>
    <template #title>Operations</template>
    <div class="page-heading"><div><div class="eyebrow">ADMINISTRATION / READ ONLY</div><h1>System operations</h1><p>Review schema visibility, aggregate activity and judge configuration. No changes are made here.</p></div><div class="page-actions"><button type="button" class="btn btn-soft" :disabled="loading" @click="refresh">{{ loading ? 'Checking…' : 'Refresh checks' }}</button><button type="button" class="btn btn-primary" :disabled="!report" @click="saveSummary">Export snapshot</button></div></div>
    <p v-if="error" role="alert" class="notice notice-error">{{error}}</p>
    <div v-if="loading" role="status" class="notice notice-info">Reading authorized Oracle metadata…</div>
    <template v-if="report">
      <div class="notice" :class="report.status==='PASS' ? 'notice-info' : 'notice-error'" role="status"><strong>Visible checks: {{report.status}}</strong>. Last checked {{report.checked_at_utc}}. This is not a database backup or a deployment acceptance test.</div>
      <div class="ops-grid">
        <section class="ops-card"><h2>Schema visibility</h2><div v-for="c in checks" :key="c.name" class="ops-check"><span><strong>{{c.name}}</strong><small>{{c.detail}}</small></span><span class="ops-status" :class="{'ops-pass':c.status==='PASS'}">{{c.value}} · {{c.status}}</span></div></section>
        <section class="ops-card" v-if="report.schema_visibility"><h2>Schema availability and feature configuration</h2><p>Visible migration table family: <strong>{{report.schema_visibility.visible_stage}}</strong></p><div class="ops-check" v-for="f in report.schema_visibility.features" :key="f.name"><span><strong>{{f.name}}</strong><small>{{f.tables_visible?'Required tables visible':'Required tables not visible'}}</small></span><span class="ops-status" :class="{'ops-pass':f.status!=='REVIEW'}">{{f.status}}</span></div><p v-if="report.schema_visibility.missing_baseline_tables.length">Missing baseline tables: {{report.schema_visibility.missing_baseline_tables.join(', ')}}</p><p v-if="report.schema_visibility.unexpected_tables.length">Unexpected tables: {{report.schema_visibility.unexpected_tables.join(', ')}}</p><p class="ops-small">{{report.schema_visibility.note}} Run the owner consolidation audit for independent verification.</p></section>
        <section class="ops-card"><h2>Aggregate records</h2><div v-for="r in countRows" :key="r.key" class="ops-check"><span>{{r.key.replaceAll('_',' ')}}</span><strong>{{r.value===null?'Not available':r.value}}</strong></div><p class="ops-small">Counts only; no identities, grades, question contents or student submissions are returned.</p></section>
        <section class="ops-card"><h2>Sandbox configuration</h2><div v-for="(value,key) in {'Standard ten-language judge':report.runtime_configuration?.standard_judge_enabled,'Teaching libraries':report.runtime_configuration?.teaching_libraries_enabled,'Python data science':report.runtime_configuration?.data_science_enabled}" :key="key" class="ops-check"><span>{{key}}</span><strong>{{value?'Configured on':'Disabled'}}</strong></div><p class="ops-small">{{report.runtime_configuration?.runtime_note}}</p></section>
        <section class="ops-card"><h2>Connection diagnostics</h2><div v-for="(value,key) in report.connection_statistics" :key="key" class="ops-check"><span>{{key}}</span><strong>{{value}}</strong></div><p class="ops-small">Counters are process-local, not a cluster-wide connection audit.</p></section>
      </div>
      <div class="ops-card"><h2>Before a semester rollover or major release</h2><p>{{report.limitations}}</p><div class="ops-actions"><RouterLink class="btn btn-soft" to="/admin/readiness">College readiness checklist</RouterLink><RouterLink class="btn btn-soft" to="/admin/semester-planner">Semester planning</RouterLink><RouterLink class="btn btn-soft" to="/admin/management">Review academic setup</RouterLink><RouterLink class="btn btn-soft" to="/admin/reports">Open academic reports</RouterLink><RouterLink class="btn btn-soft" to="/admin/dashboard">Administration overview</RouterLink></div><p class="ops-small">Owner-level SQL preflight, verified backup/restore, Windows build, Docker tests and permissions testing must be performed separately.</p></div>
    </template>
  </AppShell>
</template>
<style scoped>
.ops-grid{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:1rem;margin:1rem 0}.ops-card{padding:1.1rem;border-radius:.8rem;border:1px solid var(--border,#cbd5df);background:var(--surface,#fff);min-width:0}.ops-card h2{font-size:1.07rem;margin:0 0 1rem}.ops-check{display:flex;align-items:flex-start;justify-content:space-between;gap:.8rem;padding:.6rem 0;border-bottom:1px solid var(--border,#ddd)}.ops-check span:first-child{overflow-wrap:anywhere}.ops-check small{display:block;opacity:.75;font-size:.76rem;margin-top:.25rem}.ops-check strong{white-space:nowrap}.ops-small{font-size:.82rem;color:var(--text-secondary,#64748b);line-height:1.5}.ops-status{white-space:nowrap;font-weight:700;color:#a24530}.ops-pass{color:#12754e}.ops-actions{display:flex;flex-wrap:wrap;gap:.5rem;margin:.9rem 0}@media(max-width:900px){.ops-grid{grid-template-columns:1fr}.ops-check{flex-wrap:wrap}}
</style>
