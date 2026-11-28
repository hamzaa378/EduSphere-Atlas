<script setup>
import { onMounted, ref } from 'vue'
import { api } from '../services/api.js'
const recommendations = ref([])
const busy = ref(false)
const error = ref('')
async function refresh() {
  busy.value = true; error.value = ''
  try {
    const result = await api.insights.practiceRecommendations()
    recommendations.value = Array.isArray(result?.recommendations) ? result.recommendations : []
  } catch (e) { error.value = e.message || 'Practice suggestions could not be loaded.'; recommendations.value = [] }
  finally { busy.value = false }
}
onMounted(refresh)
</script>
<template>
  <section class="studio-panel" aria-labelledby="practice-suggestions-title">
    <div class="studio-section-heading"><div><span class="studio-section-kicker">COURSE PRACTICE</span><h2 id="practice-suggestions-title">Suggested next activities</h2></div><button type="button" class="btn btn-soft btn-sm" :disabled="busy" @click="refresh">{{busy?'Loading…':'Refresh'}}</button></div>
    <p class="studio-section-desc">Based on your enrolled courses and submitted practice work, not on unpublished grades. Practice marks do not change your GPA.</p>
    <div v-if="error" class="notice notice-error" role="alert">{{error}}</div>
    <p v-else-if="!busy&&!recommendations.length" class="muted">No open practice tasks currently need attention.</p>
    <ul v-else class="practice-recommendation-list">
      <li v-for="r in recommendations" :key="`${r.type}:${r.id}`">
        <RouterLink :to="r.type==='QUIZ'?`/student/quizzes/${r.id}`:`/offerings/${r.offering_id}`" class="practice-recommendation-link">
          <span class="practice-recommendation-course">{{r.course_code}} · {{r.type==='QUIZ'?'Practice quiz':'Practice assignment'}}</span>
          <strong>{{r.title}}</strong><span>{{r.reason}}</span>
        </RouterLink>
      </li>
    </ul>
  </section>
</template>
<style scoped>
.practice-recommendation-list{list-style:none;margin:.6rem 0 0;padding:0;display:grid;gap:.65rem}.practice-recommendation-list li{border:1px solid var(--line,#cbd5e1);border-radius:12px;overflow:hidden}.practice-recommendation-link{display:grid;gap:.25rem;padding:.85rem 1rem;text-decoration:none;color:inherit}.practice-recommendation-link:hover,.practice-recommendation-link:focus-visible{background:var(--surface-2,#eef4f9)}.practice-recommendation-course{font-size:.78rem;opacity:.75}.practice-recommendation-link strong{font-size:.95rem}.practice-recommendation-link>span:last-child{font-size:.85rem;opacity:.8}
</style>
