// Browser-local comparison only; server revision remains authoritative.
export function validGradingRevision(value) {
  return typeof value === 'string' && /^[0-9a-f]{64}$/.test(value)
}
export function gradingDraftSignature(form, answers) {
  const entries = Object.entries(answers || {}).sort(([a], [b]) => a.localeCompare(b))
  return JSON.stringify([String(form.final_marks ?? ''), String(form.notes ?? ''),
    entries.map(([id, row]) => [id, String(row.marks_awarded ?? ''), String(row.feedback ?? ''), row.override === true])])
}
export function gradingQueueSummary(rows) {
  const out = {total:0, notGraded:0, autoGraded:0, reviewed:0, released:0, unknown:0}
  for (const row of rows || []) {
    out.total++
    switch (row?.grading_status) {
      case 'NOT_GRADED': out.notGraded++; break
      case 'AUTO_GRADED': out.autoGraded++; break
      case 'REVIEWED': out.reviewed++; break
      case 'RELEASED': out.released++; break
      default: out.unknown++
    }
  }
  return out
}
