/** Recovery presentation rules. Accept only allowlisted, server-authorized metadata. */
const validId = value => Number.isSafeInteger(Number(value)) && Number(value) > 0 && Number(value) <= 2147483647
const safeText = value => String(value ?? '').trim().slice(0, 250)

export function recoveryCatalog(data) {
  const normalize = (rows, type) => Array.isArray(rows) ? rows.slice(0, 200).filter(row => row && validId(row.id) && validId(row.offering_id) && safeText(row.title)).map(row => ({
    id: Number(row.id),
    title: safeText(row.title),
    course_code: safeText(row.course_code),
    course_name: safeText(row.course_name),
    offering_id: Number(row.offering_id),
    ...(type === 'quiz' ? {quiz_id: validId(row.quiz_id) ? Number(row.quiz_id) : null,
      attempt_no: validId(row.attempt_no) ? Number(row.attempt_no) : 1,
      submitted: row.submitted === true} : {due_date: row.due_date || null}),
  })) : []
  return { assignments: normalize(data?.assignments, 'assignment'), quizzes: normalize(data?.quizzes, 'quiz') }
}

export function recoveryChoices(catalog, kind, offering='', search='') {
  const source = kind === 'assignment' ? catalog.assignments : catalog.quizzes
  const needle = String(search).trim().toLocaleLowerCase().slice(0, 120)
  return source.filter(row => (!offering || String(row.offering_id) === String(offering)) &&
    (!needle || `${row.title} ${row.course_code} ${row.course_name}`.toLocaleLowerCase().includes(needle)))
}

export function findRecoverySelection(catalog, kind, id) {
  if (!validId(id)) return null
  const items = kind === 'assignment' ? catalog.assignments : catalog.quizzes
  return items.find(item => item.id === Number(id)) || null
}

export function recoveryChoiceLabel(kind, item) {
  if (!item) return ''
  const suffix = kind === 'quiz' ? ` · Attempt ${item.attempt_no} · ${item.submitted ? 'Submitted' : 'Started'}` : ''
  return `${item.course_code} · ${item.title}${suffix}`
}
