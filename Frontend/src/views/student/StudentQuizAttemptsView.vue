<script setup>
import { computed, onMounted, ref } from 'vue'
import { useRouter } from 'vue-router'
import AppShell from '../../components/AppShell.vue'
import SectionCard from '../../components/SectionCard.vue'
import StatusBadge from '../../components/StatusBadge.vue'
import LoadingState from '../../components/LoadingState.vue'
import EmptyState from '../../components/EmptyState.vue'
import { api } from '../../services/api.js'
import { canRequestGradeReview, canCloseAppeal } from '../../utils/gradeAppealRules.js'
import { filterStudentAttempts } from '../../utils/phase28Assessment.js'
import { summarizeStudentQuizActivity } from '../../utils/phase30QuizSummary.js'
import { displayLabel, compactNumber } from '../../utils/format.js'

const router = useRouter()
const attempts = ref([])
const attemptQuery = ref('')
const attemptVisibility = ref('ALL')
const visibleAttempts = computed(() => filterStudentAttempts(attempts.value, { query: attemptQuery.value, visibility: attemptVisibility.value }))
const selectedAttempt = ref(null)
const review = ref(null)
const loading = ref(true)
const reviewLoading = ref(false)
const error = ref('')
const reviewError = ref('')
const appeals = ref([])
const appealingAttempt = ref(null)
const appealReason = ref('')
const appealBusy = ref(false)
const appealError = ref('')
const appealsError = ref('')
const quizSummary = computed(() => summarizeStudentQuizActivity(attempts.value,appeals.value))
const appealedIds = computed(() => new Set(appeals.value.map(item => Number(item.attempt_id))))
async function refreshAppeals() {
  appealsError.value=''
  try { appeals.value = await api.gradeAppeals.mine() }
  catch(e) { appealsError.value = e.message || 'Grade review is temporarily unavailable.' }
}
function startAppeal(attempt) {
  appealingAttempt.value=attempt
  appealReason.value=''
  appealError.value=''
}
async function submitAppeal() {
  if (!appealingAttempt.value || appealBusy.value) return
  appealBusy.value=true; appealError.value=''
  try {
    await api.gradeAppeals.submit(appealingAttempt.value.attempt_id, appealReason.value)
    appealingAttempt.value=null
    await refreshAppeals()
  } catch(e) { appealError.value=e.message || 'Could not submit appeal.' }
  finally { appealBusy.value=false }
}
async function withdrawAppeal(appeal) {
  if (appealBusy.value) return
  appealBusy.value=true; appealError.value=''
  try { await api.gradeAppeals.withdraw(appeal.appeal_id); await refreshAppeals() }
  catch(e) { appealError.value=e.message || 'Could not withdraw appeal.' }
  finally { appealBusy.value=false }
}

const selectedTitle = computed(() => selectedAttempt.value?.quiz_title || 'Quiz attempt')

function formatDate(value) {
  if (!value) return '—'
  try { return new Date(value).toLocaleString() } catch { return String(value) }
}
function responseText(q) {
  if (q.question_type === 'FILL_BLANK') {
    try {
      const values = JSON.parse(q.response_text || '[]')
      return Array.isArray(values) ? values.map((x, i) => `Blank ${i + 1}: ${x || '—'}`).join(' · ') : String(q.response_text || '—')
    } catch { return String(q.response_text || '—') }
  }
  if (q.question_type === 'MATCHING') {
    return q.response_matches?.length
      ? q.response_matches.map(x => `${x.left_option_text} → ${x.right_option_text}`).join(' · ')
      : 'No matching pairs submitted.'
  }
  if (q.question_type === 'ORDERING') {
    return q.response_order?.length
      ? q.response_order.map(x => `${x.position_order}. ${x.option_text}`).join(' · ')
      : 'No ordering submitted.'
  }
  if (q.options?.length) {
    const selected = q.options.filter(o => o.is_selected).map(o => o.option_text)
    if (selected.length) return selected.join(' · ')
  }
  return q.response_text || 'No response.'
}

async function openAttempt(attempt) {
  selectedAttempt.value = attempt
  review.value = null
  reviewError.value = ''
  if (!attempt.answer_review_visible) return
  reviewLoading.value = true
  try {
    review.value = await api.quizzes.review(attempt.attempt_id)
  } catch (e) { reviewError.value = e.message } finally { reviewLoading.value = false }
}

onMounted(async () => {
  try {
    const data = await api.quizzes.attempts()
    attempts.value = data?.attempts || []
    await refreshAppeals()
  } catch (e) { error.value = e.message } finally { loading.value = false }
})
</script>

<template>
  <AppShell>
    <template #title>My Quiz Attempts</template>
    <div class="page-heading">
      <div><div class="eyebrow">Quiz history</div><h1>My attempts & responses</h1><p>Open a submitted attempt to view your own responses when the instructor permits review. Answer keys remain private.</p></div>
      <button class="btn btn-soft" @click="router.push('/student/performance')">Back to performance</button>
    </div>

    <div v-if="error" class="notice notice-error">{{ error }}</div>
    <LoadingState v-else-if="loading" message="Loading quiz attempts…" />
    <template v-else>
      <div v-if="attempts.length" class="section-card" role="status" aria-label="My quiz summary" style="padding:16px;margin-bottom:16px"><strong>My quiz activity:</strong> {{quizSummary.submitted}} submitted · {{quizSummary.marksVisible}} marks released · {{quizSummary.reviewAvailable}} response reviews available · {{quizSummary.appealsOpen}} open review requests. <span class="help">Counts use authorized visibility flags; hidden scores are never loaded by this summary.</span></div>
      <SectionCard title="Submitted quiz attempts" subtitle="The instructor controls access to marks and submitted responses. Answer keys stay private.">
        <EmptyState v-if="!attempts.length" title="No submitted quiz attempts" message="Your submitted quiz attempts will appear here." />
        <template v-else>
          <div class="form-grid form-grid-3" style="margin-bottom:12px">
            <div class="field"><label for="p28-attempt-search">Find a submitted attempt</label><input id="p28-attempt-search" v-model="attemptQuery" class="input" maxlength="160" placeholder="Course or quiz title" /></div>
            <div class="field"><label for="p28-attempt-visibility">Result visibility</label><select id="p28-attempt-visibility" v-model="attemptVisibility" class="select"><option value="ALL">All attempts</option><option value="VISIBLE">Marks available</option><option value="HIDDEN">Marks not released</option><option value="REVIEW_AVAILABLE">Response review allowed</option></select></div>
            <div class="field"><label>Matching attempts</label><p class="help" role="status" aria-live="polite">{{visibleAttempts.length}} of {{attempts.length}} submitted attempts</p></div>
          </div>
          <div v-if="!visibleAttempts.length" class="studio-soft-empty">No attempts match these filters. Your instructor controls when marks and answer reviews become visible.</div>
          <div v-else class="table-wrap">
          <table class="data-table">
            <thead><tr><th>Course</th><th>Quiz</th><th>Attempt</th><th>Submitted</th><th>Marks</th><th>Status</th><th></th></tr></thead>
            <tbody>
              <tr v-for="attempt in visibleAttempts" :key="attempt.attempt_id">
                <td><strong>{{ attempt.course_code }}</strong><div class="course-meta">{{ attempt.course_name }}</div></td>
                <td>{{ attempt.quiz_title }}</td>
                <td>#{{ attempt.attempt_no }}</td>
                <td>{{ formatDate(attempt.submitted_at) }}</td>
                <td>{{ attempt.marks_visible ? `${compactNumber(attempt.marks_obtained)} / ${compactNumber(attempt.max_marks)}` : 'Hidden' }}</td>
                <td><StatusBadge :value="attempt.marks_visible ? 'MARKS_VISIBLE' : (attempt.grading_status || 'SUBMITTED')" /></td>
                <td style="min-width:170px"><div style="display:flex;gap:6px;flex-wrap:wrap"><button class="btn btn-primary btn-sm" @click="openAttempt(attempt)">{{ attempt.answer_review_visible ? 'View attempt' : 'View result' }}</button><RouterLink class="btn btn-soft btn-sm" :to="`/student/recovery?kind=quiz&id=${attempt.attempt_id}`">Verify submission</RouterLink><button v-if="canRequestGradeReview(attempt, appealedIds)" class="btn btn-soft btn-sm" @click="startAppeal(attempt)">Request grade review</button><span v-else-if="appealedIds.has(Number(attempt.attempt_id))" class="help">Appeal filed</span></div></td>
              </tr>
            </tbody>
          </table>
          </div>
        </template>
      </SectionCard>

      <SectionCard v-if="appealingAttempt" title="Request a grade review" subtitle="Only released and visible quiz results can be appealed. This does not change your grade automatically.">
        <form class="form-grid" @submit.prevent="submitAppeal">
          <p>Quiz: <strong>{{ appealingAttempt.quiz_title }}</strong> · Attempt #{{ appealingAttempt.attempt_no }}</p>
          <div class="field full"><label for="appeal-reason">Describe the grading concern (20–2000 characters)</label><textarea id="appeal-reason" v-model="appealReason" class="textarea" minlength="20" maxlength="2000" rows="5" required placeholder="Identify the specific grading issue and the supporting reasoning." /></div>
          <p v-if="appealError" role="alert" class="notice notice-error">{{ appealError }}</p>
          <div style="display:flex;gap:8px"><button type="submit" class="btn btn-primary" :disabled="appealBusy || appealReason.trim().length<20">{{ appealBusy?'Submitting…':'Submit appeal' }}</button><button type="button" class="btn btn-soft" @click="appealingAttempt=null">Cancel</button></div>
        </form>
      </SectionCard>
      <SectionCard title="My grade review requests" subtitle="Decisions are recorded separately from the official grade. An upheld request may require a further authorized mark correction.">
        <p v-if="appealsError" class="notice notice-error" role="alert">{{ appealsError }}</p>
        <p v-else-if="!appeals.length" class="help">You have not submitted any grade review requests.</p>
        <div v-else class="table-wrap"><table class="data-table"><thead><tr><th>Quiz</th><th>Issue</th><th>Status</th><th>Instructor response</th><th>Action</th></tr></thead><tbody>
          <tr v-for="item in appeals" :key="item.appeal_id"><td>{{item.quiz_title}}</td><td style="white-space:pre-wrap">{{item.reason}}</td><td>{{item.appeal_status}}</td><td style="white-space:pre-wrap">{{item.review_note||'Awaiting review'}}</td><td><button v-if="canCloseAppeal(item.appeal_status)" class="btn btn-soft btn-sm" :disabled="appealBusy" @click="withdrawAppeal(item)">Withdraw</button></td></tr>
        </tbody></table></div>
      </SectionCard>
      <SectionCard v-if="selectedAttempt" :title="`${selectedTitle} · Attempt #${selectedAttempt.attempt_no}`" subtitle="Your own responses are shown below when review is enabled. Correct answers and hidden test cases remain private.">
        <div class="stats-grid" style="margin-bottom:18px">
          <div class="stat-card"><div><div class="stat-label">Submitted</div><div class="stat-value" style="font-size:18px">{{ formatDate(selectedAttempt.submitted_at) }}</div></div></div>
          <div class="stat-card"><div><div class="stat-label">Marks</div><div class="stat-value">{{ selectedAttempt.marks_visible ? `${compactNumber(selectedAttempt.marks_obtained)} / ${compactNumber(selectedAttempt.max_marks)}` : 'Hidden' }}</div></div></div>
          <div class="stat-card"><div><div class="stat-label">Response review</div><div class="stat-value" style="font-size:18px">{{ selectedAttempt.answer_review_visible ? 'Enabled' : 'Hidden' }}</div></div></div>
        </div>

        <div v-if="reviewError" class="notice notice-error">{{ reviewError }}</div>
        <LoadingState v-else-if="reviewLoading" message="Loading your submitted answers…" />
        <div v-else-if="review?.questions?.length" class="quiz-review-list">
          <article v-for="q in review.questions" :key="q.question_id" class="quiz-question">
            <div class="quiz-question-head">
              <div class="question-number">{{ q.question_order }}</div>
              <div><strong>{{ q.question_text }}</strong><div class="course-meta">{{ q.question_marks }} mark(s) · {{ displayLabel(q.question_type) }}</div></div>
            </div>

            <div class="notice notice-info" style="margin-top:12px"><strong>Your answer:</strong> {{ responseText(q) }}</div>

          </article>
        </div>
        <div v-else-if="!selectedAttempt.answer_review_visible" class="notice notice-info">Response review is currently hidden by the instructor. You can still see the result above when marks are visible.</div>
        <div v-else class="notice notice-info">No submitted-response review is available for this attempt.</div>
      </SectionCard>
    </template>
  </AppShell>
</template>
