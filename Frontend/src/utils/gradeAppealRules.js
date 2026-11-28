// UI affordances only; the server independently enforces authorization and result visibility.
export function canRequestGradeReview(attempt, existingIds = new Set()) {
  if (!attempt || typeof attempt !== 'object') return false
  const id = Number(attempt.attempt_id)
  return Number.isSafeInteger(id) && id > 0 && !existingIds.has(id)
    && attempt.marks_visible === true && attempt.grading_status === 'RELEASED'
}
export function canCloseAppeal(status) { return status === 'OPEN' || status === 'IN_REVIEW' }
export function isReasonedReview(note, status) {
  if (!['IN_REVIEW', 'UPHELD', 'REJECTED'].includes(status)) return false
  if (typeof note !== 'string') return false
  const length = note.trim().length
  return length <= 2000 && length >= (status === 'IN_REVIEW' ? 0 : 20)
}
