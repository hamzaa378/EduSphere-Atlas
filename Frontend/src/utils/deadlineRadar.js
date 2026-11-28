// Pure presentation helpers; due dates come only from authorized backend responses.
export function futureActivities(assignments = [], quizzes = [], exams = [], now = new Date()) {
  const out = []
  const add = (kind, name, date, to, course, id) => {
    if (!date) return
    const time = new Date(date).getTime()
    if (!Number.isFinite(time) || time < now.getTime() - 86400000) return
    out.push({ id: `${kind}:${id}`, kind, name: String(name || kind), at: new Date(time).toISOString(), to, course: String(course || '') })
  }
  for (const a of assignments) add('Assignment', a.assignment_title, a.due_date, `/offerings/${a.offering_id}`, a.course_code, a.assignment_id)
  for (const q of quizzes) add('Quiz', q.quiz_title, q.close_at, `/student/quizzes/${q.quiz_id}`, q.course_code, q.quiz_id)
  for (const e of exams) add('Exam', e.exam_title, e.exam_date, '/student/performance', e.course_code, e.exam_id || e.exam_title)
  return out.sort((a, b) => new Date(a.at) - new Date(b.at))
}
export function dueLabel(value, now = new Date()) {
  const delta = new Date(value).getTime() - now.getTime()
  if (!Number.isFinite(delta)) return 'Date unavailable'
  if (delta < 0) return 'Recently due'
  if (delta < 3600000) return 'Due within an hour'
  if (delta < 86400000) return `Due in ${Math.ceil(delta / 3600000)}h`
  if (delta < 2 * 86400000) return 'Due tomorrow'
  return new Date(value).toLocaleDateString(undefined, { month: 'short', day: 'numeric' })
}
