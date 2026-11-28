/** Phase 32 academic UI helpers. Pure data manipulation; never process answer keys. */
export const MAX_SECTIONS = 12
export const MAX_DRAWS = 500

function positiveInteger(value, label) {
  const raw = String(value ?? '').trim()
  if (!/^[1-9]\d*$/.test(raw) || !Number.isSafeInteger(Number(raw)) || Number(raw) > 2147483647) {
    throw Error(`${label} must be a positive whole number.`)
  }
  return Number(raw)
}

export function parseBankQuestionIds(value) {
  if (typeof value !== 'string') throw Error('Question IDs must be a comma-separated list.')
  const parts = value.split(',').map(v => v.trim()).filter(Boolean)
  if (!parts.length || parts.length > 500) throw Error('Provide between 1 and 500 question IDs in each section.')
  const ids = parts.map(v => positiveInteger(v, 'Question ID'))
  if (new Set(ids).size !== ids.length) throw Error('Duplicate question IDs in a section.')
  return ids
}

/** Validate the same subset of the Phase 31 server-side assessment contract. */
export function makeAssessmentDraft({ title, instructions = '', mode = 'PRACTICE', sections }) {
  if (typeof title !== 'string' || title.trim().length < 3 || title.trim().length > 160) throw Error('Title must contain 3–160 characters.')
  if (typeof instructions !== 'string' || instructions.length > 3000) throw Error('Instructions must contain at most 3000 characters.')
  if (!['PRACTICE','OFFICIAL'].includes(mode)) throw Error('Invalid assessment purpose.')
  if (!Array.isArray(sections) || !sections.length || sections.length > MAX_SECTIONS) throw Error('Use 1–12 sections.')
  const seen = new Set()
  let selected = 0, totalCents = 0
  const safeSections = sections.map((section, i) => {
    if (typeof section.name !== 'string' || section.name.trim().length < 2 || section.name.trim().length > 100) throw Error(`Section ${i+1} needs a name of 2–100 characters.`)
    const question_ids = parseBankQuestionIds(typeof section.question_ids === 'string' ? section.question_ids : (section.question_ids || []).join(','))
    for (const id of question_ids) {
      if (seen.has(id)) throw Error(`Question #${id} appears in multiple sections.`)
      seen.add(id)
    }
    const draw_count = positiveInteger(section.draw_count, 'Draw count')
    if (draw_count > question_ids.length) throw Error(`Section ${i+1} cannot draw more than its ${question_ids.length} questions.`)
    const marks = String(section.marks_each ?? '').trim()
    if (!/^(?:\d+)(?:\.\d{1,2})?$/.test(marks)) throw Error('Marks must have at most two decimal places.')
    const cents = Math.round(Number(marks) * 100)
    if (!Number.isSafeInteger(cents) || cents < 1 || cents > 100000) throw Error('Marks must be between 0.01 and 1000.')
    selected += draw_count
    totalCents += draw_count * cents
    return {name:section.name.trim(),question_ids,draw_count,marks_each:(cents/100).toFixed(2)}
  })
  if (selected > MAX_DRAWS) throw Error(`Draw at most ${MAX_DRAWS} questions across all sections.`)
  return {
    payload: {title:title.trim(),instructions:instructions.trim(),mode,sections:safeSections},
    selected_count:selected, planned_total_marks:(totalCents/100).toFixed(2), attached_count:seen.size
  }
}

/** Formula injection protection for private instructor exports. */
function csvCell(value) {
  const raw = value == null ? '' : String(value)
  const safe = /^[\s\uFEFF\u200B]*[=+@\-\t\r]/.test(raw) ? `'${raw}` : raw
  return `"${safe.replace(/"/g,'""')}"`
}

export function gradebookRows(gradebook, query='') {
  const rows = Array.isArray(gradebook?.students) ? gradebook.students : []
  const term = String(query).trim().toLowerCase()
  return rows.filter(r => !term || String(r.enrollment_id).includes(term) || String(r.student_id).includes(term))
}

export function gradebookCSV(gradebook, query='') {
  const rows = gradebookRows(gradebook,query)
  const header = ['Enrollment ID','Student ID','Weighted Percentage','Observed Weight','Configured Weight','Complete','Missing Policy']
  return [header,...rows.map(s => [s.enrollment_id,s.student_id,s.percentage ?? '',s.observed_weight,s.configured_weight,s.complete?'Yes':'No',gradebook.missing_policy])]
    .map(cols=>cols.map(csvCell).join(',')).join('\r\n')+'\r\n'
}

export function reuseSelectionKey(source, target, includeLearning) {
  return `${positiveInteger(source,'Source course')}:${positiveInteger(target,'Destination course')}:${Boolean(includeLearning)}`
}

export function formatRecoveryReceipt(kind, info) {
  if (kind === 'quiz') return `Quiz attempt — ${String(info.status)}; saved response records: ${Number(info.saved_response_count)||0}. Server state is authoritative.`
  const rows = Array.isArray(info?.submissions)?info.submissions:[]
  const latest = rows[0]
  return `Assignment — ${rows.length} recent recorded submissions${latest ? `; latest version ${latest.submission_version}, status ${latest.submission_status}` : ''}. Server state is authoritative.`
}
