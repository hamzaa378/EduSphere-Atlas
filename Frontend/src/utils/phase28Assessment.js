/**
 * Phase 28: privacy-preserving presentation helpers. These functions only
 * process records already authorized and returned by the server. They do not
 * grant access to unpublished grades, response reviews, or answer keys.
 */
export function canReleaseReviewedGrade(grading) {
  if (!grading || grading.grading_status !== 'REVIEWED') return false
  const mark = grading.final_marks
  const maximum = grading.max_marks
  if (mark === null || mark === undefined || mark === '' || maximum === null || maximum === undefined || maximum === '') return false
  const score = Number(mark), max = Number(maximum)
  return Number.isFinite(score) && Number.isFinite(max) && max >= 0 && score >= 0 && score <= max &&
    Number.isInteger(Math.round(score * 100)) && Math.abs(score * 100 - Math.round(score * 100)) < 1e-6
}

export function gradeReleasePrompt(grading) {
  if (!canReleaseReviewedGrade(grading)) return 'The reviewed result is not valid for release. Reload the grading record and check the marks.'
  const id = Number(grading.attempt_id)
  return `Release ${Number(grading.final_marks).toFixed(2)} / ${Number(grading.max_marks).toFixed(2)} marks for attempt #${Number.isSafeInteger(id) && id > 0 ? id : 'unknown'}? This is an academic publication action. Student visibility still follows the quiz settings. Confirm only after checking all question-level grades.`
}

/** Student-owned attempt list filters; never infer or display unreleased marks. */
export function filterStudentAttempts(attempts, { query = '', visibility = 'ALL' } = {}) {
  const needle = String(query || '').trim().toLowerCase().slice(0, 160)
  const permitted = new Set(['ALL', 'VISIBLE', 'HIDDEN', 'REVIEW_AVAILABLE'])
  const mode = permitted.has(visibility) ? visibility : 'ALL'
  if (!Array.isArray(attempts)) return []
  return attempts.filter(a => {
    if (!a || typeof a !== 'object') return false
    const visible = a.marks_visible === true
    const available = a.answer_review_visible === true
    if ((mode === 'VISIBLE' && !visible) || (mode === 'HIDDEN' && visible) || (mode === 'REVIEW_AVAILABLE' && !available)) return false
    return `${a.course_code || ''} ${a.course_name || ''} ${a.quiz_title || ''} ${a.attempt_no ?? ''}`.toLowerCase().includes(needle)
  })
}
